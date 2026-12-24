"""Build a small original sample GLB for GLB to Max."""

import json
import math
import os
import struct
import zlib


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.join(ROOT, "samples", "sample.glb")


def main():
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    data = build_sample()
    with open(OUT_PATH, "wb") as handle:
        handle.write(data)
    size = os.path.getsize(OUT_PATH)
    if size >= 1024 * 1024:
        raise SystemExit(f"sample.glb is {size} bytes; keep it under 1 MB")
    print(OUT_PATH)
    print(f"{size} bytes")


def build_sample():
    builder = _GlbBuilder()
    paint_png = _checker_png(16, 16, (196, 92, 48, 255), (232, 214, 170, 255))
    glass_png = _solid_png(8, 8, 170, 210, 230, 90)
    paint_tex = builder.add_image(paint_png, "image/png", "crate_paint")
    glass_tex = builder.add_image(glass_png, "image/png", "window_glass")
    paint = builder.add_material(
        "CratePaint",
        [0.77, 0.36, 0.19, 1.0],
        0.05,
        0.62,
        "OPAQUE",
        textures={"base": paint_tex},
    )
    glass = builder.add_material(
        "WindowGlass",
        [0.67, 0.82, 0.90, 0.1],
        0.0,
        0.05,
        "BLEND",
        textures={"base": glass_tex},
    )
    crate_mesh = builder.add_mesh(_box(0.4, 0.3, 0.4), paint)
    lid_mesh = builder.add_mesh(_box(0.42, 0.04, 0.42), paint)
    glass_mesh = builder.add_mesh(_pane(0.22, 0.18), glass)

    crate = builder.add_node("SampleCrate", mesh=crate_mesh)
    lid = builder.add_node("SampleLid", mesh=lid_mesh, translation=(0.0, 0.34, 0.0))
    pane = builder.add_node("SampleGlass", mesh=glass_mesh, translation=(0.0, 0.12, 0.21))
    builder.nodes[crate]["children"] = [lid, pane]

    builder.add_animation(
        "LidOpen",
        lid,
        "rotation",
        (0.0, 1.0),
        (
            (0.0, 0.0, 0.0, 1.0),
            (math.sin(math.pi / 8.0), 0.0, 0.0, math.cos(math.pi / 8.0)),
        ),
        "VEC4",
    )
    return builder.pack([crate])


def _box(sx, sy, sz):
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    return (
        (-hx, -hy, hz),
        (hx, -hy, hz),
        (hx, hy, hz),
        (-hx, hy, hz),
        (-hx, -hy, -hz),
        (hx, -hy, -hz),
        (hx, hy, -hz),
        (-hx, hy, -hz),
    ), (
        (0, 1, 2),
        (0, 2, 3),
        (1, 5, 6),
        (1, 6, 2),
        (5, 4, 7),
        (5, 7, 6),
        (4, 0, 3),
        (4, 3, 7),
        (3, 2, 6),
        (3, 6, 7),
        (4, 5, 1),
        (4, 1, 0),
    )


def _pane(width, height):
    hw, hh = width * 0.5, height * 0.5
    positions = ((-hw, -hh, 0.0), (hw, -hh, 0.0), (hw, hh, 0.0), (-hw, hh, 0.0))
    faces = ((0, 1, 2), (0, 2, 3))
    return positions, faces


def _solid_png(width, height, red, green, blue, alpha):
    pixel = bytes((red, green, blue, alpha))
    return _png(width, height, pixel * (width * height))


def _checker_png(width, height, a, b):
    raw = bytearray()
    for y in range(height):
        for x in range(width):
            raw.extend(a if ((x // 4) + (y // 4)) % 2 == 0 else b)
    return _png(width, height, bytes(raw))


def _png(width, height, rgba):
    def chunk(tag, payload):
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

    rows = []
    stride = width * 4
    for y in range(height):
        rows.append(b"\x00" + rgba[y * stride:(y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b"")


class _GlbBuilder:
    def __init__(self):
        self.buf = bytearray()
        self.views = []
        self.accessors = []
        self.meshes = []
        self.nodes = []
        self.materials = []
        self.textures = []
        self.images = []
        self.animations = []

    def _view(self, data, target=None):
        while len(self.buf) % 4:
            self.buf.append(0)
        offset = len(self.buf)
        self.buf.extend(data)
        item = {"buffer": 0, "byteOffset": offset, "byteLength": len(data)}
        if target is not None:
            item["target"] = target
        self.views.append(item)
        return len(self.views) - 1

    def _accessor(self, view, component, kind, count, minimum=None, maximum=None):
        item = {"bufferView": view, "componentType": component, "count": count, "type": kind}
        if minimum is not None:
            item["min"] = minimum
            item["max"] = maximum
        self.accessors.append(item)
        return len(self.accessors) - 1

    def add_image(self, data, mime, name):
        view = self._view(data)
        self.images.append({"name": name, "mimeType": mime, "bufferView": view})
        self.textures.append({"sampler": 0, "source": len(self.images) - 1})
        return len(self.textures) - 1

    def add_material(self, name, base, metallic, roughness, alpha_mode, textures=None):
        textures = textures or {}
        pbr = {
            "baseColorFactor": base,
            "metallicFactor": metallic,
            "roughnessFactor": roughness,
        }
        if "base" in textures:
            pbr["baseColorTexture"] = {"index": textures["base"]}
        material = {"name": name, "pbrMetallicRoughness": pbr, "alphaMode": alpha_mode}
        self.materials.append(material)
        return len(self.materials) - 1

    def add_mesh(self, shape, material):
        positions, faces = shape
        flat = [value for point in positions for value in point]
        minimum = [min(point[axis] for point in positions) for axis in range(3)]
        maximum = [max(point[axis] for point in positions) for axis in range(3)]
        normals = []
        uvs = []
        for point in positions:
            length = math.sqrt(point[0] ** 2 + point[1] ** 2 + point[2] ** 2) or 1.0
            normals.extend((point[0] / length, point[1] / length, point[2] / length))
            uvs.extend((0.0 if point[0] < 0 else 1.0, 0.0 if point[1] < 0 else 1.0))
        indices = [index for face in faces for index in face]
        pos_view = self._view(struct.pack("<" + "f" * len(flat), *flat), 34962)
        nrm_view = self._view(struct.pack("<" + "f" * len(normals), *normals), 34962)
        uv_view = self._view(struct.pack("<" + "f" * len(uvs), *uvs), 34962)
        idx_view = self._view(struct.pack("<" + "H" * len(indices), *indices), 34963)
        position = self._accessor(pos_view, 5126, "VEC3", len(positions), minimum, maximum)
        normal_acc = self._accessor(nrm_view, 5126, "VEC3", len(positions))
        uv_acc = self._accessor(uv_view, 5126, "VEC2", len(positions))
        index_acc = self._accessor(idx_view, 5123, "SCALAR", len(indices))
        self.meshes.append({
            "primitives": [{
                "attributes": {"POSITION": position, "NORMAL": normal_acc, "TEXCOORD_0": uv_acc},
                "indices": index_acc,
                "material": material,
            }]
        })
        return len(self.meshes) - 1

    def add_node(self, name, mesh=None, translation=None, scale=None, rotation=None):
        node = {"name": name}
        if mesh is not None:
            node["mesh"] = mesh
        if translation is not None:
            node["translation"] = list(translation)
        if rotation is not None:
            node["rotation"] = list(rotation)
        if scale is not None:
            node["scale"] = list(scale)
        self.nodes.append(node)
        return len(self.nodes) - 1

    def add_animation(self, name, node_index, path, times, values, value_type):
        time_view = self._view(struct.pack("<" + "f" * len(times), *times))
        flat = [component for value in values for component in value]
        value_view = self._view(struct.pack("<" + "f" * len(flat), *flat))
        time_acc = self._accessor(time_view, 5126, "SCALAR", len(times), [min(times)], [max(times)])
        value_acc = self._accessor(value_view, 5126, value_type, len(values))
        sampler = {"input": time_acc, "output": value_acc, "interpolation": "LINEAR"}
        self.animations.append({
            "name": name,
            "samplers": [sampler],
            "channels": [{"sampler": 0, "target": {"node": node_index, "path": path}}],
        })

    def pack(self, roots):
        gltf = {
            "asset": {"version": "2.0", "generator": "glb-to-max-sample"},
            "scene": 0,
            "scenes": [{"name": "Sample", "nodes": roots}],
            "nodes": self.nodes,
            "meshes": self.meshes,
            "materials": self.materials,
            "textures": self.textures,
            "images": self.images,
            "samplers": [{}],
            "accessors": self.accessors,
            "bufferViews": self.views,
            "buffers": [{"byteLength": len(self.buf)}],
        }
        if self.animations:
            gltf["animations"] = self.animations
        payload = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
        while len(payload) % 4:
            payload += b" "
        blob = bytes(self.buf)
        while len(blob) % 4:
            blob += b"\x00"
        total = 12 + 8 + len(payload) + 8 + len(blob)
        out = struct.pack("<4sII", b"glTF", 2, total)
        out += struct.pack("<I4s", len(payload), b"JSON") + payload
        out += struct.pack("<I4s", len(blob), b"BIN\x00") + blob
        return out


if __name__ == "__main__":
    main()
