"""Build a sample GLB and check the Max scene zip."""

import math
import os
import struct
import subprocess
import tempfile
import zipfile
import zlib

from app import App
from convert import convert_batch


def main():
    test_window()
    test_missing_file()
    test_duplicate_names()
    test_conversion()
    test_smart_names_off_matches_sample()
    test_smart_names_happy_path()
    test_smart_names_invalid_and_duplicate()
    test_smart_names_timeout()
    test_smart_names_bad_json()
    test_smart_names_no_key()
    test_key_placeholder_not_saved()
    test_shared_orm_channel_maps()
    test_separate_mr_and_ao_channel_maps()
    test_no_channel_maps_stay_byte_identical()
    test_channel_slot_uses_bitmap_when_grey_file_exists()
    test_skinned_two_bone_round_trip()
    test_skinned_glb_writes_skin_data()
    test_non_skinned_bin_matches_except_version()
    print("PASS")


def test_window():
    import tkinter as tk

    print("UI")
    folder = tempfile.mkdtemp(prefix="glb_ui_")
    one = os.path.join(folder, "one.glb")
    two = os.path.join(folder, "two.glb")
    other = os.path.join(folder, "notes.txt")
    open(one, "wb").write(b"glTF-one")
    open(two, "wb").write(b"glTF-two")
    open(other, "wb").write(b"nope")
    app = App()
    try:
        assert app.root.title() == "GLB to Max"
        app.root.update_idletasks()
        app.root.update()
        app.add_paths([one, other, one])
        assert app.files == [os.path.abspath(one)], app.files
        assert any("Skipped" in line for line in _log_text(app).splitlines())
        app._set_busy(True)
        assert str(app.convert_button.cget("state")) == "disabled"
        app._set_busy(False)
        assert str(app.convert_button.cget("state")) == "normal"
        assert app.drop_hwnd, f"drag and drop was not hooked: {app.drop_error}"
        assert hasattr(app, "smart_check")
        assert str(app.key_entry.cget("show")) == "*"
        texts = []

        def _collect(widget):
            try:
                texts.append(str(widget.cget("text")))
            except tk.TclError:
                pass
            for child in widget.winfo_children():
                _collect(child)

        _collect(app.root)
        assert any("Uses your own xAI API key" in text for text in texts)
        assert any("Leave empty to use xAI's default Grok model" in text for text in texts)
        convert_row = int(app.convert_button.grid_info()["row"])
        settings_row = int(app.smart_check.master.grid_info()["row"])
        assert settings_row < convert_row, (settings_row, convert_row)
        _post_drop(app.drop_hwnd, [two, other])
        _post_drop(app.listbox.winfo_id(), [one])
        app.poll()
        for _ in range(5):
            app.root.update()
        assert os.path.abspath(two) in app.files, app.files
        assert all(not path.endswith(".txt") for path in app.files)
        app.listbox.selection_set(0)
        app.remove_selected()
        assert app.files == [os.path.abspath(two)], app.files
        app.clear_files()
        assert app.files == []
        app.messages.put(("done", (1, 0)))
        app.poll()
        app.root.update()
        assert app.finished_dialog is not None
        assert app.finished_label.cget("text") == "Finished."
        app.finished_button.invoke()
        app.root.update()
        assert app.finished_dialog is None
        app.messages.put(("done", (1, 1)))
        app.poll()
        app.root.update()
        assert app.finished_label.cget("text") == "Finished. Some files had a problem. Check the log."
        app.finished_button.invoke()
        app.messages.put(("done", (0, 1)))
        app.poll()
        app.root.update()
        assert app.finished_label.cget("text") == "Finished. Nothing was converted. Check the log."
        app.finished_button.invoke()
        print("UI ok")
    finally:
        app.on_close()


def test_missing_file():
    print("Missing file")
    folder = tempfile.mkdtemp(prefix="glb_missing_")
    lines = []
    convert_batch([os.path.join(folder, "missing.glb")], folder, lines.append)
    text = "\n".join(lines)
    assert any(line.startswith("Error:") for line in lines), text
    assert "Could not find" in text
    assert os.listdir(folder) == []
    print("Missing file ok")


def test_duplicate_names():
    print("Duplicate names")
    from max_scene import _object_name

    nodes = [
        {"name": "DoorSeal", "mesh": 0},
        {"name": "DoorSeal (1)", "mesh": 1},
        {"name": "DoorSeal (2)", "mesh": 2},
        {"name": "SaberTowerBits (1)", "mesh": 3},
        {"name": "SpareDummy (A)"},
        {"name": "Glass (4)", "mesh": 4},
    ]
    meshes = [
        {"name": "DoorSeal"},
        {"name": "DoorSeal"},
        {"name": "DoorSeal"},
        {"name": ""},
        {"name": "Glass"},
    ]
    known = {node.get("name") or "" for node in nodes}
    assert _object_name(nodes[0], known, meshes) == "DoorSeal"
    assert _object_name(nodes[1], known, meshes) == "DoorSeal"
    assert _object_name(nodes[2], known, meshes) == "DoorSeal"
    assert _object_name(nodes[3], known, meshes) == "SaberTowerBits (1)"
    assert _object_name(nodes[4], known, meshes) == "SpareDummy (A)"
    assert _object_name(nodes[5], known, meshes) == "Glass"
    print("Duplicate names ok")


def test_conversion():
    print("Conversion")
    folder = tempfile.mkdtemp(prefix="glb_out_")
    source = os.path.join(folder, "src")
    os.makedirs(source)
    images = _make_images(source)
    glb_path = os.path.join(source, "tower_test.glb")
    _write_test_glb(glb_path, images)
    bad_path = os.path.join(source, "bad.glb")
    with open(bad_path, "wb") as handle:
        handle.write(b"this is not a glb")
    lines = []
    convert_batch([bad_path, glb_path], folder, lines.append)
    text = "\n".join(lines)
    print(text)
    assert any(line.startswith("Error:") for line in lines), text
    assert "becomes transparency 0.9" in text, text
    assert "Shader: clearcoat 0.6, roughness 0.5." in text, text
    assert "Unzip the folder, open 3ds Max, and run the MaxScript." in text, text
    assert "animations:" in text and "Spin" in text and "Slide" in text and "Hold" in text, text
    assert "Spin: frames 0 to 120." in text, text
    assert "Slide: frames 121 to 151." in text, text
    assert "Hold: frames 152 to 182." in text, text
    assert any(line.startswith("Success:") for line in lines), text
    assert not os.path.exists(os.path.join(folder, "bad_max.zip"))
    zip_path = os.path.join(folder, "tower_test_max.zip")
    assert os.path.isfile(zip_path), os.listdir(folder)
    _check_zip(zip_path, images)
    print("Conversion ok", zip_path)


def _log_text(app):
    return app.log_box.get("1.0", "end")


def _post_drop(hwnd, paths):
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.restype = wintypes.BOOL

    payload = ("\0".join(paths) + "\0\0").encode("utf-16le")
    header = struct.pack("<I", 20) + struct.pack("<ii", 0, 0) + struct.pack("<II", 0, 1)
    blob = header + payload
    handle = kernel32.GlobalAlloc(0x0002, len(blob))
    if not handle:
        raise RuntimeError("Could not build a drop message")
    pointer = kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, blob, len(blob))
    kernel32.GlobalUnlock(handle)
    user32.SendMessageW(wintypes.HWND(hwnd), 0x0233, handle, 0)


def _make_images(folder):
    images = {
        "aluminium_l": ("image/jpeg", _jpeg(folder, "aluminium_l.jpg", 180, 186, 192)),
        "aluminium_n": ("image/jpeg", _jpeg(folder, "aluminium_n.jpg", 128, 128, 255)),
        "aluminium_mr": ("image/png", _solid_png(8, 8, 255, 255, 255, 255)),
        "aluminium_ao": ("image/png", _solid_png(8, 8, 255, 255, 255, 255)),
        "logo": ("image/png", _solid_png(8, 8, 220, 40, 30, 255)),
        "glass": ("image/png", _solid_png(8, 8, 200, 220, 230, 255)),
        "cutout": ("image/png", _cutout_png(8, 8)),
    }
    return images


def _jpeg(folder, name, red, green, blue):
    path = os.path.join(folder, name)
    script = (
        "Add-Type -AssemblyName System.Drawing; "
        f"$bmp = New-Object System.Drawing.Bitmap 8, 8; "
        f"$color = [System.Drawing.Color]::FromArgb(255, {red}, {green}, {blue}); "
        "for ($y = 0; $y -lt 8; $y++) { for ($x = 0; $x -lt 8; $x++) { $bmp.SetPixel($x, $y, $color) } }; "
        f"$bmp.Save('{path}', [System.Drawing.Imaging.ImageFormat]::Jpeg); "
        "$bmp.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True, creationflags=0x08000000)
    with open(path, "rb") as handle:
        data = handle.read()
    assert data.startswith(b"\xff\xd8\xff"), name
    return data


def _solid_png(width, height, red, green, blue, alpha):
    pixel = bytes((red, green, blue, alpha))
    return _png(width, height, pixel * (width * height))


def _cutout_png(width, height):
    raw = bytearray()
    for y in range(height):
        for x in range(width):
            alpha = 255 if x < width // 2 else 0
            raw.extend((255, 255, 255, alpha))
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


def _write_test_glb(path, images):
    builder = _GlbBuilder()
    aluminium_l = builder.add_image(images["aluminium_l"][1], "image/jpeg", "aluminium_l")
    aluminium_n = builder.add_image(images["aluminium_n"][1], "image/jpeg", "aluminium_n")
    aluminium_mr = builder.add_image(images["aluminium_mr"][1], "image/png", "aluminium_mr")
    aluminium_ao = builder.add_image(images["aluminium_ao"][1], "image/png", "aluminium_ao")
    logo = builder.add_image(images["logo"][1], "image/png", "logo")
    glass = builder.add_image(images["glass"][1], "image/png", "glass")
    cutout = builder.add_image(images["cutout"][1], "image/png", "cutout")

    aluminium = builder.add_material(
        "coloured_aluminium_accent_tower-ppt",
        [0.72, 0.74, 0.76, 1.0],
        0.85,
        0.35,
        "OPAQUE",
        textures={"base": aluminium_l, "mr": aluminium_mr, "normal": aluminium_n, "occlusion": aluminium_ao},
        extensions={
            "KHR_materials_clearcoat": {
                "clearcoatFactor": 0.6,
                "clearcoatRoughnessFactor": 0.5,
            }
        },
    )
    logo_mat = builder.add_material(
        "tower_rgb_lights_logo",
        [1.0, 0.2, 0.1, 1.0],
        0.0,
        0.55,
        "OPAQUE",
        textures={"base": logo},
    )
    glass_mat = builder.add_material(
        "Glass",
        [0.6, 0.8, 0.9, 0.1],
        0.0,
        0.05,
        "BLEND",
        textures={"base": glass},
    )
    cutout_mat = builder.add_material(
        "CutoutPlate",
        [1.0, 1.0, 1.0, 1.0],
        0.0,
        0.8,
        "MASK",
        cutoff=0.4,
        textures={"base": cutout},
    )

    generic = ((0.0, 0.0, 0.0), (0.5, 0.0, 0.0), (0.0, 0.0, 0.5))
    up = ((0.0, 1.0, 0.0), (0.1, 1.0, 0.0), (0.0, 1.0, 0.1))
    small = ((0.25, 0.0, 0.0), (0.35, 0.0, 0.0), (0.25, 0.1, 0.0))
    mesh_tower = builder.add_mesh(generic, aluminium)
    mesh_logo = builder.add_mesh(generic, logo_mat)
    mesh_glass = builder.add_mesh(generic, glass_mat)
    mesh_cutout = builder.add_mesh(generic, cutout_mat)
    mesh_small = builder.add_mesh(small, aluminium)
    mesh_up = builder.add_mesh(up, logo_mat)
    # glTF Y is Blender Z, so this triangle has height for the mirror to flip.
    mesh_mirror = builder.add_mesh(((0.0, 0.5, 0.0), (0.2, 0.5, 0.0), (0.0, 0.5, 0.2)), aluminium)

    names = {}
    quarter = math.sin(math.pi / 4.0)

    def node(name, mesh=None, translation=None, scale=None, rotation=None):
        names[name] = builder.add_node(
            name, mesh=mesh, translation=translation, scale=scale, rotation=rotation
        )

    node("SaberTowerBits (1)", mesh_tower, translation=(1.0, 2.0, 0.5))
    node("Anim_rotation_1-BOTTOM (1)", mesh_logo, translation=(0.0, 0.0, 1.0))
    # 90 degrees on X, linked to the animated dummy. This must stay put.
    node("HungOnSpinner", rotation=(quarter, 0.0, 0.0, quarter))
    node("Dummy_Empty (1)", translation=(0.25, 0.5, 0.0))
    # Mirrored on one axis, like a door panel copied across the car.
    node("MirroredChild", scale=(2.0, -2.0, 2.0))
    node("MirroredDoor", mesh_mirror, scale=(2.0, -2.0, 2.0))
    node("GlassPane", mesh_glass, translation=(0.0, 1.0, 0.0))
    node("ScaledDummy", scale=(2.0, 2.0, 2.0))
    node("ScaledChild (1)", mesh_small)
    node("NestedDummy")
    node("ChildOfDummy", mesh_cutout)
    node("InnerDummy")
    node("DeepDummy")
    node("RigDummy_01")
    node("RigDummy_02")
    node("SpareDummy (A)")
    node("SpareDummy (B)")
    node("UpMarker", mesh_up)
    node("HoldDummy")

    builder.children(names, "SaberTowerBits (1)", [
        "Anim_rotation_1-BOTTOM (1)",
        "Dummy_Empty (1)",
        "GlassPane",
        "ScaledDummy",
    ])
    builder.children(names, "Anim_rotation_1-BOTTOM (1)", ["HungOnSpinner"])
    builder.children(names, "Dummy_Empty (1)", ["MirroredChild", "MirroredDoor"])
    builder.children(names, "ScaledDummy", ["ScaledChild (1)"])
    builder.children(names, "NestedDummy", ["ChildOfDummy", "InnerDummy", "RigDummy_01"])
    builder.children(names, "InnerDummy", ["DeepDummy"])
    builder.children(names, "RigDummy_01", ["RigDummy_02"])
    roots = [
        names["SaberTowerBits (1)"],
        names["NestedDummy"],
        names["SpareDummy (A)"],
        names["SpareDummy (B)"],
        names["UpMarker"],
        names["HoldDummy"],
    ]
    # Four seconds, 90 degrees. glTF quaternions are x, y, z, w.
    # A one-second file timeline used to cut this off around frame 50.
    half = quarter
    builder.add_animation(
        "Spin",
        names["Anim_rotation_1-BOTTOM (1)"],
        "rotation",
        (0.0, 4.0),
        (
            (0.0, 0.0, 0.0, 1.0),
            (0.0, half, 0.0, half),
        ),
        "VEC4",
    )
    builder.add_animation(
        "Slide",
        names["SpareDummy (A)"],
        "translation",
        (0.0, 1.0),
        (
            (0.0, 0.0, 0.0),
            (0.0, 1.0, 0.0),
        ),
        "VEC3",
    )
    # A held pose. Both keys match, so this used to be dropped.
    builder.add_animation(
        "Hold",
        names["HoldDummy"],
        "rotation",
        (0.0, 1.0),
        (
            (0.0, 0.0, 0.0, 1.0),
            (0.0, 0.0, 0.0, 1.0),
        ),
        "VEC4",
    )
    with open(path, "wb") as handle:
        handle.write(builder.pack(roots))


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
        self.skins = []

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

    def add_material(self, name, base, metallic, roughness, alpha_mode, cutoff=None, textures=None, extensions=None):
        textures = textures or {}
        pbr = {
            "baseColorFactor": base,
            "metallicFactor": metallic,
            "roughnessFactor": roughness,
        }
        if "base" in textures:
            pbr["baseColorTexture"] = {"index": textures["base"]}
        if "mr" in textures:
            pbr["metallicRoughnessTexture"] = {"index": textures["mr"]}
        material = {"name": name, "pbrMetallicRoughness": pbr, "alphaMode": alpha_mode}
        if alpha_mode == "MASK":
            material["alphaCutoff"] = cutoff if cutoff is not None else 0.5
        if "normal" in textures:
            material["normalTexture"] = {"index": textures["normal"]}
        if "occlusion" in textures:
            material["occlusionTexture"] = {"index": textures["occlusion"]}
        if extensions:
            material["extensions"] = extensions
        self.materials.append(material)
        return len(self.materials) - 1

    def add_mesh(self, positions, material):
        flat = [value for point in positions for value in point]
        minimum = [min(point[axis] for point in positions) for axis in range(3)]
        maximum = [max(point[axis] for point in positions) for axis in range(3)]
        ax, ay, az = positions[0]
        bx, by, bz = positions[1]
        cx, cy, cz = positions[2]
        ux, uy, uz = bx - ax, by - ay, bz - az
        vx, vy, vz = cx - ax, cy - ay, cz - az
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        normal = (nx / length, ny / length, nz / length)
        normals = list(normal) * 3
        uvs = [0.0, 0.0, 1.0, 0.0, 0.0, 1.0]
        pos_view = self._view(struct.pack("<9f", *flat), 34962)
        nrm_view = self._view(struct.pack("<9f", *normals), 34962)
        uv_view = self._view(struct.pack("<6f", *uvs), 34962)
        idx_view = self._view(struct.pack("<3H", 0, 1, 2), 34963)
        position = self._accessor(pos_view, 5126, "VEC3", 3, minimum, maximum)
        normal_acc = self._accessor(nrm_view, 5126, "VEC3", 3)
        uv_acc = self._accessor(uv_view, 5126, "VEC2", 3)
        indices = self._accessor(idx_view, 5123, "SCALAR", 3)
        self.meshes.append({
            "primitives": [{
                "attributes": {"POSITION": position, "NORMAL": normal_acc, "TEXCOORD_0": uv_acc},
                "indices": indices,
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

    def children(self, names, parent, kids):
        self.nodes[names[parent]]["children"] = [names[kid] for kid in kids]

    def pack(self, roots):
        import json
        gltf = {
            "asset": {"version": "2.0", "generator": "glb-to-max-fbx-test"},
            "scene": 0,
            "scenes": [{"name": "Test", "nodes": roots}],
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
        if self.skins:
            gltf["skins"] = self.skins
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



def _check_zip(zip_path, images):
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        expected = {
            "tower_test.bin",
            "tower_test.ms",
            "coloured_aluminium_accent_tower-ppt_l.jpg",
            "coloured_aluminium_accent_tower-ppt_normal.jpg",
            "coloured_aluminium_accent_tower-ppt_metallicroughness.png",
            "coloured_aluminium_accent_tower-ppt_occlusion.png",
            "tower_rgb_lights_logo_l.png",
            "Glass_l.png",
            "CutoutPlate_l.png",
        }
        assert expected <= names, sorted(names)
        assert not any(name.lower().endswith(".fbx") for name in names), sorted(names)
        assert archive.read("coloured_aluminium_accent_tower-ppt_l.jpg") == images["aluminium_l"][1]
        assert archive.read("coloured_aluminium_accent_tower-ppt_normal.jpg") == images["aluminium_n"][1]
        assert archive.read("tower_rgb_lights_logo_l.png") == images["logo"][1]
        assert archive.read("Glass_l.png") == images["glass"][1]
        assert archive.read("CutoutPlate_l.png") == images["cutout"][1]
        script = archive.read("tower_test.ms").decode("utf-8-sig")
        scene = archive.read("tower_test.bin")
    assert "glTFMaterial" in script
    assert "mat.delegate.transparency = transparency" in script
    assert "mat.enableClearcoat = true" in script
    assert "Do not import an FBX" in script
    assert "medit.PutMtlToMtlEditor" in script
    assert "MatEditor.mode = #basic" in script
    assert "Max2Babylon.MaxScriptManager" in script
    assert "SetAnimationGroupTimeRange" in script
    _check_scene(scene)


def _check_scene(data):
    reader = _Reader(data)
    assert reader.raw(8) == b"GLBMAX01"
    version, node_count, mesh_count, material_count, clip_count, fps = reader.unpack("<6I")
    assert version == 2
    assert fps == 30
    materials = [_read_material(reader) for _ in range(material_count)]
    meshes = [_read_mesh(reader) for _ in range(mesh_count)]
    nodes = [_read_node(reader) for _ in range(node_count)]
    clips = [_read_clip(reader) for _ in range(clip_count)]
    assert reader.offset == len(data), (reader.offset, len(data))

    expected = {
        "SaberTowerBits (1)",
        "Anim_rotation_1-BOTTOM (1)",
        "Dummy_Empty (1)",
        "GlassPane",
        "NestedDummy",
        "ChildOfDummy",
        "InnerDummy",
        "DeepDummy",
        "SpareDummy (A)",
        "SpareDummy (B)",
        "ScaledDummy",
        "ScaledChild (1)",
        "UpMarker",
        "RigDummy_01",
        "RigDummy_02",
        "HungOnSpinner",
        "MirroredChild",
        "MirroredDoor",
        "HoldDummy",
    }
    names = [node["name"] for node in nodes]
    assert set(names) == expected, sorted(set(names) ^ expected)
    assert len(names) == len(expected)
    by_name = {node["name"]: node for node in nodes}

    door = by_name["MirroredDoor"]
    assert door["parent"] == _node_index(nodes, "Dummy_Empty (1)")
    assert _one_negative(door["scale"], 2.0)
    mesh = meshes[door["mesh"]]
    # glTF (0, 0.5, 0) becomes Max (0, 0, 0.5). The mirror stays on the scale.
    assert _near(mesh["positions"][0], (0.0, 0.0, 0.5))
    assert abs(mesh["uvs"][0][1] - 1.0) < 1e-5
    assert by_name["MirroredChild"]["mesh"] == -1
    assert _one_negative(by_name["MirroredChild"]["scale"], 2.0)
    assert by_name["HungOnSpinner"]["parent"] == _node_index(nodes, "Anim_rotation_1-BOTTOM (1)")
    quarter = math.sin(math.pi / 4.0)
    assert _near(by_name["HungOnSpinner"]["rotation"], (quarter, 0.0, 0.0, quarter))
    assert _near(by_name["SaberTowerBits (1)"]["translation"], (1.0, -0.5, 2.0))
    assert by_name["ScaledChild (1)"]["parent"] == _node_index(nodes, "ScaledDummy")
    assert _near(by_name["ScaledDummy"]["scale"], (2.0, 2.0, 2.0))

    glass = next(item for item in materials if item["name"] == "Glass")
    assert glass["alpha_mode"] == 3
    assert abs(glass["color"][3] - 0.1) < 1e-5
    assert abs(glass["transparency"] - 0.9) < 1e-5
    cutout = next(item for item in materials if item["name"] == "CutoutPlate")
    assert cutout["alpha_mode"] == 2
    assert abs(cutout["transparency"]) < 1e-5
    aluminium = next(item for item in materials if item["name"] == "coloured_aluminium_accent_tower-ppt")
    assert aluminium["maps"]["normal"] == "coloured_aluminium_accent_tower-ppt_normal.jpg"
    assert aluminium["maps"]["metallicroughness"] == "coloured_aluminium_accent_tower-ppt_metallicroughness.png"
    assert aluminium["clearcoat_on"] == 1
    assert abs(aluminium["clearcoat"] - 0.6) < 1e-5
    assert abs(aluminium["clearcoat_roughness"] - 0.5) < 1e-5
    assert glass["clearcoat_on"] == 0
    logo = next(item for item in materials if item["name"] == "tower_rgb_lights_logo")
    assert logo["maps"]["l"] == "tower_rgb_lights_logo_l.png"

    assert [clip["name"] for clip in clips] == ["Spin", "Slide", "Hold"]
    assert abs(clips[0]["end"] - 120.0) < 1e-3
    assert abs(clips[1]["start"] - 121.0) < 1e-3 and abs(clips[1]["end"] - 151.0) < 1e-3
    assert abs(clips[2]["start"] - 152.0) < 1e-3 and abs(clips[2]["end"] - 182.0) < 1e-3
    spin_key = clips[0]["channels"][0]["keys"][1]
    assert abs(spin_key[0] - 120.0) < 1e-3
    assert _near(spin_key[1], (0.0, 0.0, quarter, quarter))
    slide_key = clips[1]["channels"][0]["keys"][1]
    assert _near(slide_key[1], (0.0, 0.0, 1.0))
    hold = clips[2]["channels"][0]
    assert len(hold["keys"]) == 2
    assert _near(hold["keys"][0][1], (0.0, 0.0, 0.0, 1.0))
    assert _near(hold["keys"][1][1], (0.0, 0.0, 0.0, 1.0))


def _one_negative(scale, size):
    negatives = [component < 0 for component in scale]
    return negatives == [False, False, True] and all(abs(abs(component) - size) < 1e-4 for component in scale)


def _near(values, expected):
    return all(abs(float(value) - float(want)) < 1e-4 for value, want in zip(values, expected))


def _node_index(nodes, name):
    for index, node in enumerate(nodes):
        if node["name"] == name:
            return index
    raise AssertionError(name)


def _read_material(reader):
    name = reader.string()
    color = reader.unpack("<4f")
    metallic, roughness, cutoff, transparency = reader.unpack("<4f")
    reader.unpack("<3f")
    alpha_mode, _double_sided, _has_alpha = reader.unpack("<3B")
    maps = {
        "l": reader.string(),
        "metallicroughness": reader.string(),
        "normal": reader.string(),
        "occlusion": reader.string(),
        "emissive": reader.string(),
    }
    shader = _read_shader(reader)
    return {
        "name": name,
        "color": color,
        "metallic": metallic,
        "roughness": roughness,
        "cutoff": cutoff,
        "transparency": transparency,
        "alpha_mode": alpha_mode,
        "maps": maps,
        "clearcoat_on": shader["clearcoat_on"],
        "clearcoat": shader["clearcoat"],
        "clearcoat_roughness": shader["clearcoat_roughness"],
    }


def _read_shader(reader):
    reader.unpack("<3fB")
    clearcoat_on, clearcoat, clearcoat_roughness, _clearcoat_normal = reader.unpack("<B3f")
    reader.string()
    reader.string()
    reader.string()
    reader.unpack("<B4f")
    reader.string()
    reader.string()
    reader.unpack("<B4f")
    reader.string()
    reader.string()
    reader.unpack("<Bf")
    reader.string()
    reader.unpack("<B5f")
    reader.string()
    reader.unpack("<Bf")
    return {
        "clearcoat_on": clearcoat_on,
        "clearcoat": clearcoat,
        "clearcoat_roughness": clearcoat_roughness,
    }


def _read_mesh(reader):
    vert_count, face_count = reader.unpack("<2i")
    material = reader.unpack("<i")[0]
    positions = [reader.unpack("<3f") for _ in range(vert_count)]
    reader.raw(vert_count * 12)
    uvs = [reader.unpack("<2f") for _ in range(vert_count)]
    indices = [reader.unpack("<3I") for _ in range(face_count)]
    if material < 0:
        reader.raw(face_count * 4)
    return {"positions": positions, "uvs": uvs, "indices": indices, "material": material}


def _read_node(reader):
    name = reader.string()
    parent, mesh = reader.unpack("<2i")
    translation = reader.unpack("<3f")
    rotation = reader.unpack("<4f")
    scale = reader.unpack("<3f")
    return {
        "name": name,
        "parent": parent,
        "mesh": mesh,
        "translation": translation,
        "rotation": rotation,
        "scale": scale,
    }


def _read_clip(reader):
    name = reader.string()
    start, end = reader.unpack("<2f")
    channel_count = reader.unpack("<I")[0]
    channels = []
    for _ in range(channel_count):
        node, path = reader.unpack("<iB")
        step = reader.unpack("<B")[0]
        key_count = reader.unpack("<I")[0]
        width = 4 if path == 1 else 3
        keys = []
        for _key in range(key_count):
            frame = reader.unpack("<f")[0]
            value = reader.unpack("<" + "f" * width)
            keys.append((frame, value))
        channels.append({"node": node, "path": path, "step": step, "keys": keys})
    return {"name": name, "start": start, "end": end, "channels": channels}


class _Reader:
    def __init__(self, data):
        self.data = data
        self.offset = 0

    def raw(self, size):
        chunk = self.data[self.offset:self.offset + size]
        assert len(chunk) == size
        self.offset += size
        return chunk

    def unpack(self, fmt):
        size = struct.calcsize(fmt)
        values = struct.unpack_from(fmt, self.data, self.offset)
        self.offset += size
        return values

    def string(self):
        size = self.unpack("<I")[0]
        return self.raw(size).decode("utf-8")


def test_smart_names_off_matches_sample():
    print("Smart names off")
    import hashlib

    folder = tempfile.mkdtemp(prefix="glb_smart_off_")
    source = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples", "sample.glb")
    stored = os.path.join(os.path.dirname(source), "sample-output.zip")
    lines = []
    zip_path = convert_one_sample(source, folder, lines)
    before = hashlib.sha256(open(stored, "rb").read()).hexdigest().upper()
    after_members = _zip_member_hashes(zip_path)
    stored_members = _zip_member_hashes(stored)
    print("sha256 before", before)
    print("member hashes after", after_members)
    assert before.startswith("33851C78CC41809C"), before
    assert after_members == stored_members, (after_members, stored_members)
    print("Smart names off ok")


def test_smart_names_happy_path():
    print("Smart names happy path")
    source = _sample_glb()
    folder = tempfile.mkdtemp(prefix="glb_smart_ok_")
    sent = []

    def fake_http(method, url, key, body):
        sent.append({"method": method, "url": url, "body": body})
        if method == "GET":
            return 200, json_bytes({"data": [{"id": "grok-4.7"}, {"id": "grok-mini-fast"}]})
        objects = [{"id": 0, "name": "CrateBody"}, {"id": 1, "name": "CrateLid"}, {"id": 2, "name": "CratePane"}]
        materials = [{"id": 0, "name": "CratePaintSmart"}, {"id": 1, "name": "WindowGlassSmart"}]
        return 200, _chat_bytes({"objects": objects, "materials": materials})

    lines, zip_path = _convert_with_mock(source, folder, fake_http, key_present=True)
    text = "\n".join(lines)
    assert os.path.isfile(zip_path), text
    assert "Smart names applied." in text, text
    names = _scene_names(zip_path)
    assert names["nodes"] == ["CrateBody", "CrateLid", "CratePane"], names
    assert names["materials"] == ["CratePaintSmart", "WindowGlassSmart"], names
    script = _zip_text(zip_path, "sample.ms")
    assert "glb_original_name" in script
    assert "SampleCrate" in script
    assert sent[0]["method"] == "GET"
    assert sent[1]["method"] == "POST"
    payload = json_text(sent[1]["body"])
    assert "positions" not in payload
    assert "sample.glb" not in payload
    assert "CratePaint_l.png" in payload or "crate_paint" in payload or "CratePaint" in payload
    print("Smart names happy path ok", names)


def test_smart_names_invalid_and_duplicate():
    print("Smart names invalid and duplicate")
    source = _sample_glb()
    folder = tempfile.mkdtemp(prefix="glb_smart_badname_")

    def fake_http(method, url, key, body):
        if method == "GET":
            return 200, json_bytes({"data": [{"id": "grok-mini-fast"}]})
        objects = [
            {"id": 0, "name": "Bad/Name\"Quote#;:()[]{}<>"},
            {"id": 1, "name": "Same"},
            {"id": 2, "name": "Same"},
        ]
        materials = [{"id": 0, "name": "Mat/A#1"}, {"id": 1, "name": "Mat/A#1"}]
        return 200, _chat_bytes({"objects": objects, "materials": materials})

    lines, zip_path = _convert_with_mock(source, folder, fake_http, key_present=True)
    names = _scene_names(zip_path)
    assert names["nodes"][0] == "BadNameQuote", names
    assert names["nodes"][1] == "Same", names
    assert names["nodes"][2] == "Same_2", names
    assert names["materials"] == ["MatA1", "MatA1_2"], names
    for name in names["nodes"] + names["materials"]:
        assert "/" not in name and "\\" not in name and "\"" not in name
        assert all(char not in name for char in "#;:()[]{}<>")
        assert name.isascii() and len(name) <= 64
    print("Smart names invalid and duplicate ok", names)


def test_smart_names_timeout():
    print("Smart names timeout")
    import smart_names

    def boom(method, url, key, body):
        raise smart_names.SmartNameError("timeout")

    _assert_fallback("timeout", boom)


def test_smart_names_bad_json():
    print("Smart names bad JSON")

    def fake_http(method, url, key, body):
        if method == "GET":
            return 200, json_bytes({"data": [{"id": "grok-mini-fast"}]})
        return 200, b"this is not json"

    _assert_fallback("bad_json", fake_http)


def test_smart_names_no_key():
    print("Smart names no key")
    source = _sample_glb()
    folder = tempfile.mkdtemp(prefix="glb_smart_nokey_")
    lines, zip_path = _convert_with_mock(source, folder, None, key_present=False)
    text = "\n".join(lines)
    assert os.path.isfile(zip_path), text
    assert "Smart names were not used." in text, text
    assert "no_key" in text, text
    assert _zip_member_hashes(zip_path)["sample.bin"] == _zip_member_hashes(
        os.path.join(os.path.dirname(source), "sample-output.zip")
    )["sample.bin"]
    print("Smart names no key ok")


def _assert_fallback(error_type, fake_http):
    source = _sample_glb()
    folder = tempfile.mkdtemp(prefix="glb_smart_fail_")
    lines, zip_path = _convert_with_mock(source, folder, fake_http, key_present=True)
    text = "\n".join(lines)
    assert os.path.isfile(zip_path), text
    assert "Smart names were not used." in text, text
    assert error_type in text, text
    stored = os.path.join(os.path.dirname(source), "sample-output.zip")
    assert _zip_member_hashes(zip_path)["sample.bin"] == _zip_member_hashes(stored)["sample.bin"]
    assert _zip_member_hashes(zip_path)["sample.ms"] == _zip_member_hashes(stored)["sample.ms"]
    print("Smart names", error_type, "ok")


def _convert_with_mock(source, folder, fake_http, key_present):
    import smart_names
    from convert import convert_one

    old_http = smart_names._http
    old_key = smart_names.load_api_key
    smart_names.load_api_key = (lambda: "test-key-not-real") if key_present else (lambda: "")
    if fake_http is not None:
        smart_names._http = fake_http
    lines = []
    try:
        zip_path = convert_one(source, folder, "sample", lines.append, {"smart_names": True, "grok_model": ""})
    finally:
        smart_names._http = old_http
        smart_names.load_api_key = old_key
    return lines, zip_path


def convert_one_sample(source, folder, lines):
    from convert import convert_one

    return convert_one(source, folder, "sample", lines.append)


def _sample_glb():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples", "sample.glb")


def _zip_member_hashes(zip_path):
    import hashlib

    hashes = {}
    with zipfile.ZipFile(zip_path) as archive:
        for name in archive.namelist():
            hashes[name] = hashlib.sha256(archive.read(name)).hexdigest().upper()
    return hashes


def _scene_names(zip_path):
    with zipfile.ZipFile(zip_path) as archive:
        data = archive.read("sample.bin")
    reader = _Reader(data)
    assert reader.raw(8) == b"GLBMAX01"
    version, node_count, mesh_count, material_count, clip_count, fps = reader.unpack("<6I")
    materials = [_read_material(reader)["name"] for _ in range(material_count)]
    for _ in range(mesh_count):
        _read_mesh(reader)
    nodes = [_read_node(reader)["name"] for _ in range(node_count)]
    return {"nodes": nodes, "materials": materials}


def _zip_text(zip_path, name):
    with zipfile.ZipFile(zip_path) as archive:
        return archive.read(name).decode("utf-8-sig")


def test_key_placeholder_not_saved():
    print("Key placeholder")
    import app as app_module
    import smart_names

    saved = []
    old_store = app_module.store_api_key
    old_load = smart_names.load_api_key

    def capture(value):
        saved.append(value)
        return True

    def boom_load():
        raise AssertionError("startup must not read the real key")

    app_module.store_api_key = capture
    smart_names.load_api_key = boom_load
    settings_path = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "GLBtoMaxFBX", "settings.json")
    previous = None
    if os.path.isfile(settings_path):
        with open(settings_path, "r", encoding="utf-8") as handle:
            previous = handle.read()
    app = App()
    try:
        app.settings["xai_key_present"] = True
        app.key_var.set(smart_names.KEY_PLACEHOLDER)
        app._clear_key_placeholder()
        assert app.key_var.get() == "", app.key_var.get()
        app.key_var.set(smart_names.KEY_PLACEHOLDER + "typed-key")
        app._store_typed_key()
        assert saved == [], saved
        assert smart_names.KEY_PLACEHOLDER not in "".join(saved)
        app.key_var.set(smart_names.KEY_PLACEHOLDER)
        app._store_typed_key()
        assert saved == [], saved
        print("Key placeholder ok")
    finally:
        app_module.store_api_key = old_store
        smart_names.load_api_key = old_load
        app.on_close()
        if previous is None:
            if os.path.isfile(settings_path):
                os.remove(settings_path)
        else:
            with open(settings_path, "w", encoding="utf-8") as handle:
                handle.write(previous)


def test_shared_orm_channel_maps():
    print("Shared ORM channel maps")
    folder = tempfile.mkdtemp(prefix="glb_orm_")
    source = os.path.join(folder, "src")
    os.makedirs(source)
    orm = _rgba_png(8, 8, 11, 22, 33, 44)
    base = _solid_png(8, 8, 200, 10, 10, 255)
    normal = _solid_png(8, 8, 128, 128, 255, 255)
    emissive = _solid_png(8, 8, 5, 6, 7, 255)
    glb_path = os.path.join(source, "shared_orm.glb")
    _write_channel_glb(
        glb_path,
        "SharedOrm",
        base=base,
        orm=orm,
        normal=normal,
        emissive=emissive,
        shared_orm=True,
    )
    from convert import convert_one

    lines = []
    zip_path = convert_one(glb_path, folder, "shared_orm", lines.append)
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        script = archive.read("shared_orm.ms").decode("utf-8-sig")
        originals = {
            "SharedOrm_l.png": base,
            "SharedOrm_normal.png": normal,
            "SharedOrm_emissive.png": emissive,
            "SharedOrm_metallicroughness.png": orm,
            "SharedOrm_occlusion.png": orm,
        }
        for name, blob in originals.items():
            assert name in names, names
            assert archive.read(name) == blob, name
        grey = {
            "SharedOrm_occlusion_R.png": (orm, 0),
            "SharedOrm_metallicroughness_G.png": (orm, 1),
            "SharedOrm_metallicroughness_B.png": (orm, 2),
        }
        for name, (blob, channel) in grey.items():
            assert names.count(name) == 1, names
            _assert_grey_equals_channel(archive.read(name), blob, channel)
        extra_grey = [
            name for name in names
            if name.endswith(("_R.png", "_G.png", "_B.png", "_A.png"))
        ]
        assert sorted(extra_grey) == sorted(grey), extra_grey
        _assert_script_channel_bitmaps(script)
        scene = archive.read("shared_orm.bin")
    reader = _Reader(scene)
    assert reader.raw(8) == b"GLBMAX01"
    version = reader.unpack("<I")[0]
    assert version == 2
    print("Shared ORM channel maps ok", zip_path)


def test_separate_mr_and_ao_channel_maps():
    print("Separate MR and AO channel maps")
    folder = tempfile.mkdtemp(prefix="glb_sep_")
    source = os.path.join(folder, "src")
    os.makedirs(source)
    mr = _rgba_png(8, 8, 9, 50, 60, 255)
    ao = _rgba_png(8, 8, 70, 2, 3, 255)
    base = _solid_png(8, 8, 210, 20, 20, 255)
    normal = _solid_png(8, 8, 128, 128, 255, 255)
    emissive = _solid_png(8, 8, 8, 9, 10, 255)
    glb_path = os.path.join(source, "separate_maps.glb")
    _write_channel_glb(
        glb_path,
        "SeparateMaps",
        base=base,
        mr=mr,
        ao=ao,
        normal=normal,
        emissive=emissive,
        shared_orm=False,
    )
    from convert import convert_one

    lines = []
    zip_path = convert_one(glb_path, folder, "separate_maps", lines.append)
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        script = archive.read("separate_maps.ms").decode("utf-8-sig")
        originals = {
            "SeparateMaps_l.png": base,
            "SeparateMaps_normal.png": normal,
            "SeparateMaps_emissive.png": emissive,
            "SeparateMaps_metallicroughness.png": mr,
            "SeparateMaps_occlusion.png": ao,
        }
        for name, blob in originals.items():
            assert name in names, names
            assert archive.read(name) == blob, name
        grey = {
            "SeparateMaps_occlusion_R.png": (ao, 0),
            "SeparateMaps_metallicroughness_G.png": (mr, 1),
            "SeparateMaps_metallicroughness_B.png": (mr, 2),
        }
        for name, (blob, channel) in grey.items():
            assert names.count(name) == 1, names
            _assert_grey_equals_channel(archive.read(name), blob, channel)
        extra_grey = [
            name for name in names
            if name.endswith(("_R.png", "_G.png", "_B.png", "_A.png"))
        ]
        assert sorted(extra_grey) == sorted(grey), extra_grey
        _assert_script_channel_bitmaps(script)
    print("Separate MR and AO channel maps ok", zip_path)


def test_no_channel_maps_stay_byte_identical():
    print("No channel maps")
    import hashlib

    folder = tempfile.mkdtemp(prefix="glb_nochan_")
    source = _sample_glb()
    stored = os.path.join(os.path.dirname(source), "sample-output.zip")
    lines = []
    zip_path = convert_one_sample(source, folder, lines)
    after = _zip_member_hashes(zip_path)
    stored_members = _zip_member_hashes(stored)
    assert after["sample.bin"] == "F7E4ECF8105CB2698E75DA222A2C3BBD2F747A961E497F698EEA2376AFBDE961"
    assert after["sample.ms"] == "6E88DB38D45DC268F973148734120534D6147BFB8DCE30107A8754CFE1EF53DC"
    assert after["CratePaint_l.png"] == "89F5222343C6B55BABE705636FF5CAF285FA8EC599AC828812909EBC234FBBBD"
    assert after["WindowGlass_l.png"] == "7D91BC06644F1595912FD1CF219C446DFD89BF363FBEAFC102ADEC984B3B8376"
    assert after["sample.bin"] == stored_members["sample.bin"]
    assert after["CratePaint_l.png"] == stored_members["CratePaint_l.png"]
    assert after["WindowGlass_l.png"] == stored_members["WindowGlass_l.png"]
    assert set(after) == {"sample.bin", "sample.ms", "CratePaint_l.png", "WindowGlass_l.png"}, sorted(after)
    assert not any(name.endswith(("_R.png", "_G.png", "_B.png", "_A.png")) for name in after)
    with zipfile.ZipFile(zip_path) as archive:
        script = archive.read("sample.ms").decode("utf-8-sig")
    _assert_script_channel_bitmaps(script)
    digest = hashlib.sha256(open(zip_path, "rb").read()).hexdigest().upper()
    print("No channel maps ok", digest)


def test_skinned_two_bone_round_trip():
    print("Skinned two-bone round trip")
    folder = tempfile.mkdtemp(prefix="glb_skin_")
    glb_path = os.path.join(folder, "two_bone.glb")
    _write_two_bone_glb(glb_path)
    lines = []
    from convert import convert_one

    zip_path = convert_one(glb_path, folder, "two_bone", lines.append)
    text = "\n".join(lines)
    assert os.path.isfile(zip_path), text
    assert "Bones are not built" not in text, text
    with zipfile.ZipFile(zip_path) as archive:
        scene = archive.read("two_bone.bin")
        script = archive.read("two_bone.ms").decode("utf-8-sig")
    skins, nodes, meshes = _read_scene_skins(scene)
    assert len(skins) == 1, skins
    skin = skins[0]
    assert len(skin["joints"]) == 2, skin["joints"]
    names = [node["name"] for node in nodes]
    assert names[skin["joints"][0]["node"]] == "BoneA", names
    assert names[skin["joints"][1]["node"]] == "BoneB", names
    # Bind comes from inverseBindMatrices, not the rest translation on BoneB.
    bind_b = skin["joints"][1]["bind"]
    assert abs(bind_b[12] - 0.0) < 1e-5, bind_b
    assert abs(bind_b[13] - 0.0) < 1e-5, bind_b
    assert abs(bind_b[14] - 1.0) < 1e-5, bind_b
    mesh_node = skin["meshes"][0]
    assert names[mesh_node["node"]] == "SkinMesh", names
    weights = mesh_node["weights"]
    assert len(weights) == 3, weights
    assert weights[0] == [(0, 1.0)], weights[0]
    assert len(weights[1]) == 2, weights[1]
    assert weights[1][0][0] == 0 and abs(weights[1][0][1] - 0.5) < 1e-5, weights[1]
    assert weights[1][1][0] == 1 and abs(weights[1][1][1] - 0.5) < 1e-5, weights[1]
    assert weights[2] == [(1, 1.0)], weights[2]
    assert "skinOps.ReplaceVertexWeights" in script
    assert "Skin()" in script
    assert "local skin =" not in script
    assert "local skinItem =" in script
    frames = (0.0, 15.0, 30.0)
    expected = {
        0.0: [(0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 0.0, 2.0)],
        15.0: [(0.0, 0.0, 0.0), (0.17677669, 0.0, 1.0732233), (0.0, 0.0, 2.0)],
        30.0: [(0.0, 0.0, 0.0), (0.25, 0.0, 1.25), (0.0, 0.0, 2.0)],
    }
    for frame in frames:
        posed = _reference_skin(glb_path, frame)
        for got, want in zip(posed, expected[frame]):
            assert _near(got, want), (frame, got, want)
    print("Skinned two-bone round trip ok")


def test_skinned_glb_writes_skin_data():
    print("Skinning guard")
    folder = tempfile.mkdtemp(prefix="glb_skin_guard_")
    glb_path = os.path.join(folder, "two_bone.glb")
    _write_two_bone_glb(glb_path)
    lines = []
    from convert import convert_one

    zip_path = convert_one(glb_path, folder, "two_bone", lines.append)
    with zipfile.ZipFile(zip_path) as archive:
        scene = archive.read("two_bone.bin")
        script = archive.read("two_bone.ms").decode("utf-8-sig")
    skins, _nodes, _meshes = _read_scene_skins(scene)
    assert skins, "skinned GLB wrote no Skin modifier data"
    assert skins[0]["meshes"][0]["weights"], "skinned GLB wrote no vertex weights"
    assert "skinOps.ReplaceVertexWeights" in script
    assert "glbApplySkins" in script
    fox = r"D:\Dungeon\Phoenix\Tools\ToolTest\Fox.glb"
    if os.path.isfile(fox):
        fox_zip = convert_one(fox, folder, "Fox", [].append)
        with zipfile.ZipFile(fox_zip) as archive:
            fox_skins, _fox_nodes, fox_meshes = _read_scene_skins(archive.read("Fox.bin"))
        assert fox_skins, "Fox.glb wrote no Skin modifier data"
        assert len(fox_skins[0]["joints"]) == 24
        assert len(fox_skins[0]["meshes"][0]["weights"]) == 1728
        assert len(fox_meshes[0]["positions"]) == 1728
    print("Skinning guard ok")


def test_non_skinned_bin_matches_except_version():
    print("Non-skinned bin version bump")
    import hashlib

    folder = tempfile.mkdtemp(prefix="glb_noskin_ver_")
    source = _sample_glb()
    zip_path = convert_one_sample(source, folder, [])
    with zipfile.ZipFile(zip_path) as archive:
        blob = archive.read("sample.bin")
    assert blob[:8] == b"GLBMAX01"
    version = struct.unpack_from("<I", blob, 8)[0]
    assert version == 2, version
    digest = hashlib.sha256(blob[12:]).hexdigest().upper()
    assert digest == "F579BD6BAD3BB4A26375FD389E66F584A31028DB086B7E37B7DCC4822B820186", digest
    print("Non-skinned bin version bump ok", digest)


def _write_two_bone_glb(path):
    builder = _GlbBuilder()
    material = builder.add_material("SkinMat", [0.8, 0.4, 0.2, 1.0], 0.0, 0.5, "OPAQUE")
    positions = ((0.0, 0.0, 0.0), (0.0, 0.5, 0.0), (0.0, 1.0, 0.0))
    mesh = builder.add_mesh(positions, material)
    # Un-normalised JOINTS_0/WEIGHTS_0 plus JOINTS_1/WEIGHTS_1 on the middle vertex.
    joints0 = (0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0)
    weights0 = (2.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    joints1 = (0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0)
    weights1 = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 2.0, 0.0, 0.0, 0.0)
    prim = builder.meshes[mesh]["primitives"][0]
    j0 = builder._view(struct.pack("<12H", *joints0), 34962)
    w0 = builder._view(struct.pack("<12f", *weights0), 34962)
    j1 = builder._view(struct.pack("<12H", *joints1), 34962)
    w1 = builder._view(struct.pack("<12f", *weights1), 34962)
    prim["attributes"]["JOINTS_0"] = builder._accessor(j0, 5123, "VEC4", 3)
    prim["attributes"]["WEIGHTS_0"] = builder._accessor(w0, 5126, "VEC4", 3)
    prim["attributes"]["JOINTS_1"] = builder._accessor(j1, 5123, "VEC4", 3)
    prim["attributes"]["WEIGHTS_1"] = builder._accessor(w1, 5126, "VEC4", 3)
    # Bind: BoneA at origin, BoneB at y=1. Rest: BoneB at y=2, so IBM is the source of bind.
    ibm = [
        1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1,
        1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, -1, 0, 1,
    ]
    ibm_view = builder._view(struct.pack("<32f", *ibm))
    ibm_acc = builder._accessor(ibm_view, 5126, "MAT4", 2)
    root = builder.add_node("MoveRoot")
    bone_a = builder.add_node("BoneA")
    bone_b = builder.add_node("BoneB", translation=(0.0, 2.0, 0.0))
    mesh_node = builder.add_node("SkinMesh", mesh=mesh, translation=(3.0, 0.0, 0.0))
    builder.nodes[mesh_node]["skin"] = 0
    builder.nodes[root]["children"] = [bone_a, mesh_node]
    builder.nodes[bone_a]["children"] = [bone_b]
    builder.skins.append({
        "joints": [bone_a, bone_b],
        "inverseBindMatrices": ibm_acc,
        "skeleton": bone_a,
    })
    builder.add_animation(
        "Bend",
        bone_b,
        "rotation",
        (0.0, 1.0),
        ((0.0, 0.0, 0.0, 1.0), (0.0, 0.0, 0.70710677, 0.70710677)),
        "VEC4",
    )
    with open(path, "wb") as handle:
        handle.write(builder.pack([root]))


def _read_scene_skins(data):
    reader = _Reader(data)
    assert reader.raw(8) == b"GLBMAX01"
    version, node_count, mesh_count, material_count, clip_count, fps = reader.unpack("<6I")
    assert version == 2, version
    assert fps == 30
    for _ in range(material_count):
        _read_material(reader)
    meshes = [_read_mesh(reader) for _ in range(mesh_count)]
    nodes = [_read_node(reader) for _ in range(node_count)]
    for _ in range(clip_count):
        _read_clip(reader)
    skin_count = reader.unpack("<I")[0]
    skins = []
    for _ in range(skin_count):
        joint_count = reader.unpack("<I")[0]
        joints = []
        for _joint in range(joint_count):
            node = reader.unpack("<i")[0]
            bind = reader.unpack("<16f")
            joints.append({"node": node, "bind": bind})
        mesh_count_skin = reader.unpack("<I")[0]
        skinned = []
        for _mesh in range(mesh_count_skin):
            node, mesh_index, vert_count = reader.unpack("<iiI")
            weights = []
            for _vert in range(vert_count):
                influence_count = reader.unpack("<B")[0]
                row = []
                for _inf in range(influence_count):
                    joint_slot, weight = reader.unpack("<Hf")
                    row.append((joint_slot, weight))
                weights.append(row)
            skinned.append({"node": node, "mesh": mesh_index, "weights": weights})
        skins.append({"joints": joints, "meshes": skinned})
    assert reader.offset == len(data), (reader.offset, len(data))
    return skins, nodes, meshes


def _reference_skin(glb_path, frame):
    """glTF linear blend skinning, then the same Y-up to Z-up swap as Max."""
    from gltf_read import _parse_glb, _read_file
    from max_scene import _accessor, gltf_to_max_vec

    gltf, blob = _parse_glb(_read_file(glb_path))
    nodes = gltf["nodes"]
    skin = gltf["skins"][0]
    ibm_rows = _accessor(gltf, blob, skin["inverseBindMatrices"])
    ibms = [_mat4_from_gltf(row) for row in ibm_rows]
    worlds = _joint_worlds_at_frame(gltf, blob, frame)
    mesh_index = None
    for node in nodes:
        if node.get("skin") == 0:
            mesh_index = node["mesh"]
            break
    primitive = gltf["meshes"][mesh_index]["primitives"][0]
    attrs = primitive["attributes"]
    positions = _accessor(gltf, blob, attrs["POSITION"])
    joints0 = _accessor(gltf, blob, attrs["JOINTS_0"])
    weights0 = _accessor(gltf, blob, attrs["WEIGHTS_0"])
    joints1 = _accessor(gltf, blob, attrs["JOINTS_1"]) if "JOINTS_1" in attrs else None
    weights1 = _accessor(gltf, blob, attrs["WEIGHTS_1"]) if "WEIGHTS_1" in attrs else None
    posed = []
    for index, point in enumerate(positions):
        influences = []
        for joint, weight in zip(joints0[index], weights0[index]):
            if weight > 0.0:
                influences.append((int(joint), float(weight)))
        if joints1 is not None:
            for joint, weight in zip(joints1[index], weights1[index]):
                if weight > 0.0:
                    influences.append((int(joint), float(weight)))
        total = sum(weight for _joint, weight in influences)
        if total > 0.0:
            influences = [(joint, weight / total) for joint, weight in influences]
        out = [0.0, 0.0, 0.0]
        src = [float(point[0]), float(point[1]), float(point[2]), 1.0]
        for joint, weight in influences:
            node = skin["joints"][joint]
            matrix = _mat4_mul(worlds[node], ibms[joint])
            moved = _mat4_vec(matrix, src)
            out[0] += weight * moved[0]
            out[1] += weight * moved[1]
            out[2] += weight * moved[2]
        posed.append(gltf_to_max_vec(*out))
    return posed


def _joint_worlds_at_frame(gltf, blob, frame):
    from max_scene import FPS, _accessor

    nodes = gltf["nodes"]
    parents = {}
    for index, node in enumerate(nodes):
        for child in node.get("children") or []:
            parents[child] = index
    local = [_node_matrix_at_frame(gltf, blob, index, frame) for index in range(len(nodes))]
    worlds = [None] * len(nodes)

    def world(index):
        if worlds[index] is None:
            if index in parents:
                worlds[index] = _mat4_mul(world(parents[index]), local[index])
            else:
                worlds[index] = local[index]
        return worlds[index]

    for index in range(len(nodes)):
        world(index)
    return worlds


def _node_matrix_at_frame(gltf, blob, index, frame):
    from max_scene import FPS, _accessor

    node = gltf["nodes"][index]
    translation = list(node.get("translation") or [0.0, 0.0, 0.0])
    rotation = list(node.get("rotation") or [0.0, 0.0, 0.0, 1.0])
    scale = list(node.get("scale") or [1.0, 1.0, 1.0])
    time = float(frame) / float(FPS)
    for animation in gltf.get("animations") or []:
        for channel in animation.get("channels") or []:
            target = channel.get("target") or {}
            if target.get("node") != index:
                continue
            sampler = animation["samplers"][channel.get("sampler", 0)]
            times = [item[0] for item in _accessor(gltf, blob, sampler["input"])]
            values = _accessor(gltf, blob, sampler["output"])
            sampled = _sample_channel(times, values, time, target.get("path"))
            if sampled is None:
                continue
            if target.get("path") == "translation":
                translation = sampled
            elif target.get("path") == "rotation":
                rotation = sampled
            elif target.get("path") == "scale":
                scale = sampled
    return _trs_matrix(translation, rotation, scale)


def _sample_channel(times, values, time, path):
    if not times:
        return None
    if time <= times[0]:
        value = values[0]
    elif time >= times[-1]:
        value = values[-1]
    else:
        value = values[-1]
        for index in range(len(times) - 1):
            if times[index] <= time <= times[index + 1]:
                span = times[index + 1] - times[index]
                u = 0.0 if span <= 1e-8 else (time - times[index]) / span
                a = values[index]
                b = values[index + 1]
                if path == "rotation":
                    value = _slerp(a, b, u)
                else:
                    value = tuple(a[i] + (b[i] - a[i]) * u for i in range(len(a)))
                break
    return [float(item) for item in value]


def _slerp(a, b, u):
    ax, ay, az, aw = [float(v) for v in a]
    bx, by, bz, bw = [float(v) for v in b]
    dot = ax * bx + ay * by + az * bz + aw * bw
    if dot < 0.0:
        bx, by, bz, bw, dot = -bx, -by, -bz, -bw, -dot
    if dot > 0.9995:
        out = (ax + (bx - ax) * u, ay + (by - ay) * u, az + (bz - az) * u, aw + (bw - aw) * u)
    else:
        theta = math.acos(max(-1.0, min(1.0, dot)))
        sine = math.sin(theta)
        wa = math.sin((1.0 - u) * theta) / sine
        wb = math.sin(u * theta) / sine
        out = (ax * wa + bx * wb, ay * wa + by * wb, az * wa + bz * wb, aw * wa + bw * wb)
    length = math.sqrt(sum(item * item for item in out)) or 1.0
    return tuple(item / length for item in out)


def _trs_matrix(translation, rotation, scale):
    x, y, z, w = rotation
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    sx, sy, sz = scale
    return [
        [(1 - 2 * (yy + zz)) * sx, (2 * (xy - wz)) * sy, (2 * (xz + wy)) * sz, translation[0]],
        [(2 * (xy + wz)) * sx, (1 - 2 * (xx + zz)) * sy, (2 * (yz - wx)) * sz, translation[1]],
        [(2 * (xz - wy)) * sx, (2 * (yz + wx)) * sy, (1 - 2 * (xx + yy)) * sz, translation[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _mat4_from_gltf(values):
    flat = [float(item) for item in values]
    return [[flat[c * 4 + r] for c in range(4)] for r in range(4)]


def _mat4_mul(a, b):
    out = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        for j in range(4):
            out[i][j] = sum(a[i][k] * b[k][j] for k in range(4))
    return out


def _mat4_vec(matrix, vector):
    return [sum(matrix[i][k] * vector[k] for k in range(4)) for i in range(4)]


def test_channel_slot_uses_bitmap_when_grey_file_exists():
    print("Channel slot Bitmap guard")
    from maxscript_write import SCRIPT

    start = SCRIPT.find("fn glbChannel fileName channel linear")
    end = SCRIPT.find("fn glbNewMaterial")
    body = SCRIPT[start:end]
    assert start >= 0 and end > start
    assert "doesFileExist" in body, body
    assert "glbBitmap greyName linear" in body or "glbBitmap" in body, body
    grey_at = body.find("doesFileExist")
    correction_at = body.find("Color_Correction")
    assert grey_at >= 0 and correction_at > grey_at, body
    assert "return" in body[grey_at:correction_at], body
    print("Channel slot Bitmap guard ok")


def _write_channel_glb(path, material_name, base, normal, emissive, shared_orm, orm=None, mr=None, ao=None):
    builder = _GlbBuilder()
    base_i = builder.add_image(base, "image/png", "base")
    normal_i = builder.add_image(normal, "image/png", "normal")
    emissive_i = builder.add_image(emissive, "image/png", "emissive")
    textures = {"base": base_i, "normal": normal_i}
    if shared_orm:
        orm_i = builder.add_image(orm, "image/png", "orm")
        textures["mr"] = orm_i
        textures["occlusion"] = orm_i
    else:
        textures["mr"] = builder.add_image(mr, "image/png", "mr")
        textures["occlusion"] = builder.add_image(ao, "image/png", "ao")
    material = builder.add_material(
        material_name,
        [1.0, 1.0, 1.0, 1.0],
        1.0,
        1.0,
        "OPAQUE",
        textures=textures,
    )
    builder.materials[material]["emissiveTexture"] = {"index": emissive_i}
    mesh = builder.add_mesh(((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)), material)
    node = builder.add_node(material_name, mesh=mesh)
    with open(path, "wb") as handle:
        handle.write(builder.pack([node]))


def _rgba_png(width, height, red, green, blue, alpha):
    return _solid_png(width, height, red, green, blue, alpha)


def _assert_grey_equals_channel(grey_png, source_bytes, channel):
    from PIL import Image
    import io

    source = Image.open(io.BytesIO(source_bytes))
    source.load()
    rgba = source.convert("RGBA")
    band = rgba.split()[channel]
    grey = Image.open(io.BytesIO(grey_png))
    grey.load()
    assert grey.mode == "L", grey.mode
    assert grey.size == band.size, (grey.size, band.size)
    assert grey.tobytes() == band.tobytes()


def _assert_script_channel_bitmaps(script):
    start = script.find("fn glbChannel fileName channel linear")
    end = script.find("fn glbNewMaterial")
    body = script[start:end]
    assert "doesFileExist" in body, body
    assert "Color_Correction" in body, body
    assert body.find("doesFileExist") < body.find("Color_Correction")
    for call in (
        "glbChannel mrMap 1 true",
        "glbChannel mrMap 2 true",
        "glbChannel occMap 0 true",
    ):
        assert call in script, call


def json_bytes(data):
    import json

    return json.dumps(data).encode("utf-8")


def json_text(data):
    import json

    return json.dumps(data)


def _chat_bytes(payload):
    import json

    return json.dumps({
        "choices": [{"message": {"content": json.dumps(payload)}}]
    }).encode("utf-8")


if __name__ == "__main__":
    main()
