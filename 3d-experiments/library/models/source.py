"""Fetches free models from https://horrd.com and brings them into Blender, ready for baking."""
import hashlib
import json
import ssl
import sys
import urllib.request
import zipfile
from pathlib import Path

import bpy
import certifi
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from baking import join, switchable

SOURCE = HERE / "source"
GLASS = (.62, .55, .38)                   # light versions have no see-through glass: it looks lit from within


def get(url):
    request = urllib.request.Request(url, headers={"User-Agent": "texture-library-script/1.0"})
    return urllib.request.urlopen(request, timeout=120, context=ssl.create_default_context(cafile=certifi.where())).read()


def fetch(id):
    """The model's file: a .glb, or an .fbx with its pictures. Horrd allows 100 downloads a day."""
    folder = SOURCE / id
    if not folder.exists():
        about = json.loads(get(f"https://horrd.com/v1/assets/{id}"))
        if about["license"] != "CC0-1.0":
            sys.exit(f"{id} is not CC0 but {about['license']}")
        file = about["files"].get("GLB") or about["files"]["1K ZIP"]
        data = get(file["url"])
        if file.get("sha256") and hashlib.sha256(data).hexdigest() != file["sha256"]:
            sys.exit(f"{id}: the file is not the one that Horrd describes")
        folder.mkdir(parents=True)
        path = folder / ("model.glb" if "GLB" in about["files"] else "model.zip")
        path.write_bytes(data)
        if path.suffix == ".zip":
            with zipfile.ZipFile(path) as z:
                if any(n.startswith("/") or ".." in n for n in z.namelist()):
                    sys.exit(f"{id}: the archive wants to write outside its folder")
                z.extractall(folder)
        print(f"FETCHED {id}: {about['title']}, by {about.get('author')}")
    return next(folder.rglob("*.fbx"), None) or folder / "model.glb"


def dress(m, folder):
    """Pictures that an .fbx only has next to it, by their names; then a switch for baking."""
    m.use_nodes = True
    tree = m.node_tree
    shader = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    link, new, put = tree.links.new, tree.nodes.new, shader.inputs

    def picture(kind, colour=False):
        path = next((p for p in sorted(folder.rglob("*")) if f"_{kind}_" in p.name), None)
        if path:
            node = new("ShaderNodeTexImage")
            node.image = bpy.data.images.load(str(path), check_existing=True)
            node.image.colorspace_settings.name = "sRGB" if colour else "Non-Color"
            return node.outputs["Color"]

    clear = put["Transmission Weight"].default_value > .4 or (not put["Alpha"].is_linked and put["Alpha"].default_value < .6) or "glass" in m.name.lower()
    if next(folder.rglob("*.fbx"), None) and not clear:
        for kind, name in (("diff", "Base Color"), ("rough", "Roughness"), ("metal", "Metallic")):
            if (found := picture(kind, kind == "diff")):
                link(found, put[name])
        if (found := picture("nor_gl")):
            bend = new("ShaderNodeNormalMap")
            link(found, bend.inputs["Color"])
            link(bend.outputs["Normal"], put["Normal"])
    if clear:
        for name, value in (("Transmission Weight", 0), ("Alpha", 1), ("Metallic", 0), ("Roughness", .15), ("Base Color", (*GLASS, 1))):
            for old in list(put[name].links):
                tree.links.remove(old)
            put[name].default_value = value
    three = new("ShaderNodeCombineColor")
    three.inputs[0].default_value = 1
    for i, name in ((1, "Roughness"), (2, "Metallic")):
        if put[name].is_linked:
            link(put[name].links[0].from_socket, three.inputs[i])
        else:
            three.inputs[i].default_value = put[name].default_value
    base = put["Base Color"].links[0].from_socket if put["Base Color"].is_linked else tuple(put["Base Color"].default_value)[:3]
    switchable(m, shader.outputs[0], base, three.outputs[0])


def bring(name, id, turn=0):
    """One object: standing on z = 0, in the middle, front towards -y."""
    file, before = fetch(id), set(bpy.data.objects)
    known = set(bpy.data.materials)
    (bpy.ops.import_scene.fbx if file.suffix == ".fbx" else bpy.ops.import_scene.gltf)(filepath=str(file))
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    bpy.context.view_layer.update()
    for o in meshes:
        world = o.matrix_world.copy()
        o.parent = None
        o.matrix_world = world
        o.data = o.data.copy()
    for m in set(bpy.data.materials) - known:
        if any(m.name in o.data.materials for o in meshes):
            dress(m, file.parent)
    for o in new:
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    out = join(meshes, name)
    out.rotation_euler.z = turn * 3.14159265 / 180
    join([out], name)
    at = [Vector(c) for c in out.bound_box]
    low, high = (Vector(f(p[i] for p in at) for i in range(3)) for f in (min, max))
    out.data.transform(Matrix.Translation((-(low.x + high.x) / 2, -(low.y + high.y) / 2, -low.z)))
    return out, high - low
