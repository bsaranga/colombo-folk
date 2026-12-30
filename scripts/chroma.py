"""Take a painting off its flat bright background. Requires numpy and scipy."""
import numpy as np
from scipy import ndimage


def background(rgb, colour, outside):
    """0 where the pixel is clearly building, 1 where it is clearly background. The model
    repaints the background a little, so each pixel is compared with what was painted
    outside the building nearby."""
    rgb = rgb.astype(float)
    key = [i for i in range(3) if colour[i] > 128]
    rest = [i for i in range(3) if i not in key]
    weight = ndimage.gaussian_filter(outside.astype(float), 12) + 1e-6
    local = np.dstack([ndimage.gaussian_filter(rgb[..., i] * outside, 12) / weight for i in range(3)])
    excess = lambda c: c[..., key].min(-1) - c[..., rest].max(-1)
    typical = np.median(excess(rgb)[outside])
    tint = np.clip((excess(rgb) / typical - .2) / .45, 0, 1)            # still strongly tinted
    same = np.clip(1.6 - np.linalg.norm(rgb - local, axis=-1) / 32, 0, 1)   # or like its surroundings
    return np.maximum(tint, np.where(weight > .001, same, 0)), key, rest


def untint(rgb, alpha, key, rest):
    """Takes the background's tint off the edge of what is kept."""
    out = rgb.astype(float)
    edge = ndimage.binary_dilation(alpha < .98, iterations=4)
    limit = out[..., rest].max(-1)
    for channel in key:
        out[..., channel] = np.where(edge, np.minimum(out[..., channel], limit), out[..., channel])
    return out
