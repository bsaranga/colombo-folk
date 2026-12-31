"""A small mesh builder for the kit: solids with a material per face and texture coordinates in metres.

Parts face -Y, stand on Z = 0 and use X from left to right, as seen from outside.
The wall surface is at Y = 0; openings go into the wall, towards +Y.
"""
import math

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.geometry import tessellate_polygon

TAU = math.tau


def arch(w, h, n=24, x=0.0, z=0.0):
    """Opening with a round head, h high in all, standing on (x, z). Anticlockwise."""
    r = w / 2
    top = [(x + r * math.cos(math.pi * i / n), z + h - r + r * math.sin(math.pi * i / n)) for i in range(n + 1)]
    return [(x - r, z), (x + r, z), *top]


def rect(w, h, x=0.0, z=0.0):
    return [(x - w / 2, z), (x + w / 2, z), (x + w / 2, z + h), (x - w / 2, z + h)]


def circle(r, n=40, x=0.0, z=0.0):
    return [(x + r * math.cos(TAU * i / n), z + r * math.sin(TAU * i / n)) for i in range(n)]


def area(poly):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(poly, poly[1:] + poly[:1])) / 2


class Part:
    def __init__(self, name):
        self.name, self.verts, self.faces = name, [], []
        self.matrix = Matrix()

    def at(self, x=0, y=0, z=0, turn=0, tilt=0):
        """Everything added next is moved here, tilted about X and turned about Z (degrees)."""
        self.matrix = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, "Z") @ Matrix.Rotation(math.radians(tilt), 4, "X")
        return self

    def add(self, verts, faces, material, smooth=False):
        """faces: [(corner numbers, [(u, v) in metres])]"""
        first = len(self.verts)
        self.verts += [self.matrix @ Vector(v) for v in verts]
        self.faces += [([first + i for i in f], uv, material, smooth) for f, uv in faces]

    def box(self, x0, x1, y0, y1, z0, z1, material, skip=""):
        """`skip` leaves faces out: letters from f(ront) k (back) l(eft) r(ight) t(op) b(ottom)."""
        x0, x1 = sorted((x0, x1))
        v = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        sides = [("f", (0, 1, 5, 4), 0, 2), ("k", (3, 2, 6, 7), 0, 2), ("l", (2, 0, 4, 6), 1, 2), ("r", (1, 3, 7, 5), 1, 2),
                 ("t", (4, 5, 7, 6), 0, 1), ("b", (2, 3, 1, 0), 0, 1)]
        self.add(v, [(f, [(v[i][a], v[i][b]) for i in f]) for s, f, a, b in sides if s not in skip], material)

    def prism(self, poly, y0, y1, material, holes=(), back=True, sides=True, front=True):
        """(x, z) polygon pushed from y0 (front) to y1."""
        loops = [poly if area(poly) > 0 else poly[::-1]] + [h if area(h) < 0 else h[::-1] for h in holes]
        points = [p for loop in loops for p in loop]
        n, faces = len(points), []
        for t in tessellate_polygon([[Vector((*p, 0)) for p in loop] for loop in loops]):
            corners = [points[i] for i in t]
            if abs(area(corners)) < 1e-9:
                continue
            t = t if area(corners) > 0 else t[::-1]
            if front:
                faces.append((t, [points[i] for i in t]))
            if back:
                faces.append(([i + n for i in t[::-1]], [points[i] for i in t[::-1]]))
        if sides:
            start = 0
            for loop in loops:
                run = 0
                for i in range(len(loop)):
                    j = (i + 1) % len(loop)
                    length = math.dist(loop[i], loop[j])
                    a, b = start + i, start + j
                    faces.append(((a, a + n, b + n, b), [(run, 0), (run, y1 - y0), (run + length, y1 - y0), (run + length, 0)]))
                    run += length
                start += len(loop)
        self.add([(x, y, z) for y in (y0, y1) for x, z in points], faces, material)

    def ring(self, steps, material, w, h, head="flat", n=24, foot=True):
        """Moulded frame round an opening. steps: [(grow, y)] from the opening outwards. `foot` False: no bottom rail."""
        def line(grow):
            if head == "round":
                r = w / 2 + grow
                pts = [(r, 0)] + [(r * math.cos(math.pi * i / n), h - w / 2 + r * math.sin(math.pi * i / n)) for i in range(n + 1)] + [(-r, 0)]
            else:
                pts = [(w / 2 + grow, 0), (w / 2 + grow, h + grow), (-w / 2 - grow, h + grow), (-w / 2 - grow, 0)]
            return pts
        rows = [line(g) for g, _ in steps]
        verts, faces, k = [], [], len(rows[0])
        for row, (_, y) in zip(rows, steps):
            verts += [(x, y, z) for x, z in row]
        across = 0
        for i in range(len(rows) - 1):
            step = math.dist(steps[i], steps[i + 1])
            run = 0
            for j in range(k - 1):
                length = math.dist(rows[-1][j], rows[-1][j + 1])
                faces.append(((i * k + j, (i + 1) * k + j, (i + 1) * k + j + 1, i * k + j + 1),
                              [(run, across), (run, across + step), (run + length, across + step), (run + length, across)]))
                run += length
            across += step
        self.add(verts, faces, material)

    def tube(self, path, r, material, n=10, closed=False, caps=True):
        """Round pipe along a path. `r` may be a list, one per point."""
        path = [Vector(p) for p in path]
        radii = r if isinstance(r, (list, tuple)) else [r] * len(path)
        verts, faces, count, side, run, runs = [], [], len(path), None, 0, []
        for i, p in enumerate(path):
            before = path[i - 1] if i or closed else None
            after = path[(i + 1) % count] if i < count - 1 or closed else None
            along = ((p - before).normalized() if before is not None else Vector()) + ((after - p).normalized() if after is not None else Vector())
            along.normalize()
            if side is None:
                side = Vector((0, -1, 0)) if abs(along.z) > .9 else along.orthogonal().normalized()
            side = (side - along * side.dot(along)).normalized()
            up = along.cross(side)
            verts += [p + (side * math.cos(TAU * k / n) + up * math.sin(TAU * k / n)) * radii[i] for k in range(n)]
            run += (p - path[i - 1]).length if i else 0
            runs.append(run)
        around = TAU * max(radii) / n
        for i in range(count if closed else count - 1):
            j = (i + 1) % count
            v0, v1 = runs[i], runs[j] if j else run + (path[0] - path[-1]).length
            for k in range(n):
                m = (k + 1) % n
                faces.append(((i * n + k, i * n + m, j * n + m, j * n + k),
                              [(k * around, v0), ((k + 1) * around, v0), ((k + 1) * around, v1), (k * around, v1)]))
        if caps and not closed:
            flat = [(radii[0] * math.cos(TAU * k / n), radii[0] * math.sin(TAU * k / n)) for k in range(n)]
            faces.append((list(range(n))[::-1], flat[::-1]))
            faces.append(([(count - 1) * n + k for k in range(n)], flat))
        self.add(verts, faces, material, True)

    def turned(self, profile, material, n=40, x=0, y=0, z=0, flutes=0, cut=.0, start=0.0):
        """Shape turned on a lathe: [(radius, height)], from the bottom up. `flutes` cuts grooves `cut` deep."""
        if flutes:
            n = flutes * 6
        verts, faces, run = [], [], 0
        widest = max(p[0] for p in profile)
        def radius(r, k):
            return r - cut * abs(math.sin(math.pi * k / 6)) ** .6 if flutes else r
        for r, h in profile:
            verts += [(x + max(radius(r, k), 1e-4) * math.cos(start + TAU * k / n), y + max(radius(r, k), 1e-4) * math.sin(start + TAU * k / n), z + h) for k in range(n)]
        for i, (a, b) in enumerate(zip(profile, profile[1:])):
            length = math.dist(a, b)
            for k in range(n):
                m, u0, u1 = (k + 1) % n, k * TAU * widest / n, (k + 1) * TAU * widest / n
                faces.append(((i * n + k, i * n + m, (i + 1) * n + m, (i + 1) * n + k),
                              [(u0, run), (u1, run), (u1, run + length), (u0, run + length)]))
            run += length
        self.add(verts, faces, material, True)

    def extrude(self, profile, x0, x1, material, ends=False):
        """A moulding: profile [(outward, height)] from the bottom up, straight along X."""
        verts = [(x, -o, h) for x in (x0, x1) for o, h in profile]
        k, up, faces = len(profile), 0, []
        for m in range(k - 1):
            step = math.dist(profile[m], profile[m + 1])
            faces.append(((m, k + m, k + m + 1, m + 1), [(x0, up), (x1, up), (x1, up + step), (x0, up + step)]))
            up += step
        if ends:
            for first, flip in ((0, False), (k, True)):
                ring = [first + i for i in range(k)]
                faces.append((ring if flip else ring[::-1], [(profile[i - first][0], profile[i - first][1]) for i in (ring if flip else ring[::-1])]))
        self.add(verts, faces, material)

    def mesh(self, materials, tile, bevel=0.0):
        """`tile`: size in metres of each material's texture."""
        used = sorted({f[2] for f in self.faces})
        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.verts, [], [f[0] for f in self.faces])
        for name in used:
            mesh.materials.append(materials[name])
        layer = mesh.uv_layers.new(name="UVMap")
        for polygon, (_, uv, material, _) in zip(mesh.polygons, self.faces):
            polygon.material_index, polygon.use_smooth = used.index(material), True
            size = tile.get(material, 1.0)
            for loop, c in zip(polygon.loop_indices, uv):
                layer.data[loop].uv = c[0] / size, c[1] / size
        if bevel:
            bm = bmesh.new()
            bm.from_mesh(mesh)
            edges = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > .9]
            bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", clamp_overlap=True, material=-1)      # -1: like the faces beside it
            bm.to_mesh(mesh)
            bm.free()
        mesh.set_sharp_from_angle(angle=math.radians(40))
        return mesh
