"""Write the scene file that 3ds Max builds directly.

glTF is Y-up. Max is Z-up. A point (x, y, z) in the GLB becomes (x, -z, y)
in Max. Scale follows the same axis swap, so a mirror stays a mirror on the
node. The mesh itself is not flipped. Max can store that negative scale.
FBX import cannot, which is why the doors were spinning.
"""

import math
import re
import struct

from gltf_read import GlbError, _parse_glb, _read_file

MAGIC = b"GLBMAX01"
VERSION = 1
FPS = 30

_COMPONENTS = {
    5120: (1, "b"),
    5121: (1, "B"),
    5122: (2, "h"),
    5123: (2, "H"),
    5125: (4, "I"),
    5126: (4, "f"),
}
_WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def write_scene(glb_path, bin_path, materials, object_names=None):
    """Write scene.bin next to the MaxScript. Returns clip ranges and warnings."""
    gltf, blob = _parse_glb(_read_file(glb_path))
    warnings = []
    if gltf.get("skins"):
        warnings.append("This GLB has a skin. Bones are not built.")
    order, parents = _ordered_nodes(gltf)
    index_of = {gltf_index: written for written, gltf_index in enumerate(order)}
    meshes = _meshes(gltf, blob, warnings)
    clips = _clips(gltf, blob, index_of, warnings)

    with open(bin_path, "wb") as handle:
        handle.write(MAGIC)
        handle.write(struct.pack(
            "<6I",
            VERSION,
            len(order),
            len(meshes),
            len(materials),
            len(clips),
            FPS,
        ))
        for index, material in enumerate(materials):
            _write_material(handle, material, _raw_material(gltf, index))
        for mesh in meshes:
            _write_mesh(handle, mesh)
        nodes = gltf.get("nodes") or []
        meshes_json = gltf.get("meshes") or []
        node_names = {node.get("name") or "" for node in nodes}
        for gltf_index in order:
            node = nodes[gltf_index]
            parent = parents.get(gltf_index)
            parent_written = index_of[parent] if parent in index_of else -1
            written_name = _object_name(node, node_names, meshes_json)
            if object_names is not None and gltf_index in object_names:
                written_name = object_names[gltf_index]
            _write_node(handle, node, parent_written, written_name)
        for clip in clips:
            _write_clip(handle, clip)
    return {"clips": clips, "warnings": warnings, "nodes": len(order)}


def gltf_to_max_vec(x, y, z):
    return (float(x), float(-z), float(y))


def gltf_to_max_scale(x, y, z):
    return (float(x), float(z), float(y))


def gltf_to_max_quat(x, y, z, w):
    return (float(x), float(-z), float(y), float(w))


def _ordered_nodes(gltf):
    nodes = gltf.get("nodes") or []
    children = {index: list(node.get("children") or []) for index, node in enumerate(nodes)}
    parents = {}
    for index, kids in children.items():
        for child in kids:
            parents[child] = index
    scenes = gltf.get("scenes") or []
    roots = []
    if scenes:
        scene_index = gltf.get("scene") or 0
        if scene_index < 0 or scene_index >= len(scenes):
            scene_index = 0
        roots = list(scenes[scene_index].get("nodes") or [])
    if not roots:
        roots = [index for index in range(len(nodes)) if index not in parents]
    order = []
    seen = set()

    def walk(index):
        if index in seen or index < 0 or index >= len(nodes):
            return
        seen.add(index)
        order.append(index)
        for child in children.get(index, []):
            walk(child)

    for root in roots:
        walk(root)
    return order, parents


def _raw_material(gltf, index):
    materials = gltf.get("materials") or []
    if index < 0 or index >= len(materials):
        return {}
    return materials[index]


def _write_material(handle, material, raw):
    emissive = list(raw.get("emissiveFactor") or [0.0, 0.0, 0.0])
    while len(emissive) < 3:
        emissive.append(0.0)
    alpha = {"OPAQUE": 1, "MASK": 2, "BLEND": 3}.get(material.alpha_mode, 1)
    _write_string(handle, material.name)
    color = material.base_color
    handle.write(struct.pack(
        "<8f",
        float(color[0]), float(color[1]), float(color[2]), float(color[3]),
        float(material.metallic), float(material.roughness), float(material.alpha_cutoff),
        float(material.transparency),
    ))
    handle.write(struct.pack("<3f", float(emissive[0]), float(emissive[1]), float(emissive[2])))
    handle.write(struct.pack(
        "<3B",
        alpha,
        1 if raw.get("doubleSided") else 0,
        1 if material.has_base_alpha else 0,
    ))
    maps = material.maps
    for slot in ("l", "metallicroughness", "normal", "occlusion", "emissive"):
        _write_string(handle, maps.get(slot, ""))
    _write_shader(handle, material.shader, maps)


def _write_shader(handle, shader, maps):
    """Shader extensions after the base material. Same order the MaxScript reads."""
    handle.write(struct.pack(
        "<3fB",
        float(shader.normal_scale),
        float(shader.occlusion_strength),
        float(shader.emissive_strength),
        1 if shader.unlit else 0,
    ))
    handle.write(struct.pack(
        "<B3f",
        1 if shader.clearcoat_on else 0,
        float(shader.clearcoat),
        float(shader.clearcoat_roughness),
        float(shader.clearcoat_normal),
    ))
    for slot in ("clearcoat", "clearcoatroughness", "clearcoatnormal"):
        _write_string(handle, maps.get(slot, ""))
    color = shader.sheen_color
    handle.write(struct.pack(
        "<B4f",
        1 if shader.sheen_on else 0,
        float(color[0]), float(color[1]), float(color[2]),
        float(shader.sheen_roughness),
    ))
    for slot in ("sheencolor", "sheenroughness"):
        _write_string(handle, maps.get(slot, ""))
    color = shader.specular_color
    handle.write(struct.pack(
        "<B4f",
        1 if shader.specular_on else 0,
        float(shader.specular),
        float(color[0]), float(color[1]), float(color[2]),
    ))
    for slot in ("specular", "specularcolor"):
        _write_string(handle, maps.get(slot, ""))
    handle.write(struct.pack(
        "<Bf",
        1 if shader.transmission_on else 0,
        float(shader.transmission),
    ))
    _write_string(handle, maps.get("transmission", ""))
    color = shader.attenuation_color
    handle.write(struct.pack(
        "<B5f",
        1 if shader.volume_on else 0,
        float(shader.thickness),
        float(shader.attenuation_distance),
        float(color[0]), float(color[1]), float(color[2]),
    ))
    _write_string(handle, maps.get("thickness", ""))
    handle.write(struct.pack(
        "<Bf",
        1 if shader.ior_on else 0,
        float(shader.ior),
    ))


def _meshes(gltf, blob, warnings):
    built = []
    morphs = False
    for mesh in gltf.get("meshes") or []:
        positions = []
        normals = []
        uvs = []
        indices = []
        face_materials = []
        materials = set()
        for primitive in mesh.get("primitives") or []:
            if primitive.get("mode", 4) not in (4, None):
                note = "A mesh uses a draw mode other than triangles. That part was skipped."
                if note not in warnings:
                    warnings.append(note)
                continue
            if primitive.get("targets"):
                morphs = True
            attrs = primitive.get("attributes") or {}
            if "POSITION" not in attrs:
                continue
            pos = _accessor(gltf, blob, attrs["POSITION"])
            start = len(positions)
            positions.extend(gltf_to_max_vec(*item) for item in pos)
            if "NORMAL" in attrs:
                norms = [_pad3(item) for item in _accessor(gltf, blob, attrs["NORMAL"])]
                if len(norms) != len(pos):
                    norms = [(0.0, 0.0, 1.0)] * len(pos)
                normals.extend(gltf_to_max_vec(*item) for item in norms)
            else:
                normals.extend((0.0, 0.0, 1.0) for _ in pos)
            if "TEXCOORD_0" in attrs:
                tex = _accessor(gltf, blob, attrs["TEXCOORD_0"])
                if len(tex) != len(pos):
                    tex = [(0.0, 0.0)] * len(pos)
                for item in tex:
                    u = float(item[0])
                    v = float(item[1]) if len(item) > 1 else 0.0
                    uvs.append((u, 1.0 - v))
            else:
                uvs.extend((0.0, 0.0) for _ in pos)
            material = primitive.get("material")
            if material is None:
                material = -1
            materials.add(material)
            raw_indices = _indices(gltf, blob, primitive, len(pos))
            for corner in range(0, len(raw_indices), 3):
                indices.append((
                    start + raw_indices[corner],
                    start + raw_indices[corner + 1],
                    start + raw_indices[corner + 2],
                ))
                face_materials.append(material)
        single = -1
        if len(materials) == 1:
            single = next(iter(materials))
        built.append({
            "positions": positions,
            "normals": normals,
            "uvs": uvs,
            "indices": indices,
            "face_materials": face_materials,
            "material": single,
        })
    if morphs:
        warnings.append("Shape keys were not built.")
    return built


def _write_mesh(handle, mesh):
    positions = mesh["positions"]
    handle.write(struct.pack("<2i", len(positions), len(mesh["indices"])))
    handle.write(struct.pack("<i", int(mesh["material"])))
    for point in positions:
        handle.write(struct.pack("<3f", *point))
    for point in mesh["normals"]:
        handle.write(struct.pack("<3f", *point))
    for u, v in mesh["uvs"]:
        handle.write(struct.pack("<2f", u, v))
    for triangle in mesh["indices"]:
        handle.write(struct.pack("<3I", *triangle))
    if mesh["material"] < 0:
        for material in mesh["face_materials"]:
            handle.write(struct.pack("<i", int(material)))


def _write_node(handle, node, parent, name):
    _write_string(handle, name)
    translation, rotation, scale = _node_trs(node)
    handle.write(struct.pack("<2i", parent, int(node.get("mesh", -1))))
    handle.write(struct.pack("<3f", *translation))
    handle.write(struct.pack("<4f", *rotation))
    handle.write(struct.pack("<3f", *scale))


_NUMBERED_COPY = re.compile(r"^(.*) \((\d+)\)$")


def _object_name(node, node_names, meshes):
    """Drop the (2) suffix the exporter adds when two objects share a name.

    A name that really is 'SaberTowerBits (1)', with no plain
    'SaberTowerBits' next to it, is left alone.
    """
    name = node.get("name") or ""
    match = _NUMBERED_COPY.match(name)
    if not match or not match.group(1):
        return name
    base = match.group(1)
    if base in node_names:
        return base
    mesh_index = node.get("mesh")
    if isinstance(mesh_index, int) and 0 <= mesh_index < len(meshes):
        if (meshes[mesh_index].get("name") or "") == base:
            return base
    return name


def _node_trs(node):
    if node.get("matrix"):
        return _matrix_trs(node["matrix"])
    translation = node.get("translation") or [0.0, 0.0, 0.0]
    rotation = node.get("rotation") or [0.0, 0.0, 0.0, 1.0]
    scale = node.get("scale") or [1.0, 1.0, 1.0]
    return (
        gltf_to_max_vec(*translation),
        gltf_to_max_quat(*rotation),
        gltf_to_max_scale(*scale),
    )


def _matrix_trs(values):
    """Column-major glTF matrix. Change of basis, then split into translate, rotate, scale."""
    linear = (
        (values[0], values[4], values[8]),
        (values[1], values[5], values[9]),
        (values[2], values[6], values[10]),
    )
    origin = gltf_to_max_vec(values[12], values[13], values[14])
    # C maps glTF (x, y, z) to Max (x, -z, y). The linear part becomes C * R * C inverse.
    change = (
        (1.0, 0.0, 0.0),
        (0.0, 0.0, -1.0),
        (0.0, 1.0, 0.0),
    )
    inverse = (
        (1.0, 0.0, 0.0),
        (0.0, 0.0, 1.0),
        (0.0, -1.0, 0.0),
    )
    axes = []
    for basis in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
        swung = _mat_vec(change, _mat_vec(linear, _mat_vec(inverse, basis)))
        axes.append(swung)
    scales = []
    unit = []
    for column in axes:
        length = math.sqrt(column[0] ** 2 + column[1] ** 2 + column[2] ** 2)
        scales.append(length if length > 1e-8 else 1.0)
        if length > 1e-8:
            unit.append(tuple(value / length for value in column))
        else:
            unit.append((1.0, 0.0, 0.0))
    det = _dot(unit[0], _cross(unit[1], unit[2]))
    if det < 0.0:
        scales[2] = -scales[2]
        unit[2] = tuple(-value for value in unit[2])
    return origin, _quat_from_axes(unit), tuple(scales)


def _clips(gltf, blob, index_of, warnings):
    cursor = 0.0
    clips = []
    for animation in gltf.get("animations") or []:
        channels = []
        end = cursor
        for channel in animation.get("channels") or []:
            target = channel.get("target") or {}
            gltf_node = target.get("node")
            if gltf_node not in index_of:
                continue
            path = target.get("path")
            if path not in {"translation", "rotation", "scale"}:
                continue
            sampler = (animation.get("samplers") or [])[channel.get("sampler", 0)]
            times = [item[0] for item in _accessor(gltf, blob, sampler["input"])]
            values = _accessor(gltf, blob, sampler["output"])
            interpolation = sampler.get("interpolation") or "LINEAR"
            if interpolation == "CUBICSPLINE":
                values = values[1::3]
                note = (
                    f"{animation.get('name') or 'Animation'}: "
                    "smooth tangents were sampled as straight keys."
                )
                if note not in warnings:
                    warnings.append(note)
            keys = []
            for time, value in zip(times, values):
                frame = cursor + float(time) * FPS
                end = max(end, frame)
                if path == "translation":
                    keys.append((frame, gltf_to_max_vec(*value)))
                elif path == "rotation":
                    keys.append((frame, gltf_to_max_quat(*value)))
                else:
                    keys.append((frame, gltf_to_max_scale(*value)))
            if path == "rotation":
                keys = _same_hemisphere(keys)
            if not keys:
                continue
            channels.append({
                "node": index_of[gltf_node],
                "path": {"translation": 0, "rotation": 1, "scale": 2}[path],
                "step": interpolation == "STEP",
                "keys": keys,
            })
        name = animation.get("name") or f"Animation_{len(clips) + 1}"
        clips.append({
            "name": name,
            "start": cursor,
            "end": end,
            "channels": channels,
        })
        cursor = math.floor(end + 1e-4) + 1.0
    return clips


def _same_hemisphere(keys):
    """Keep each quaternion on the same side as the previous one.

    q and -q are the same pose. Mixing them makes Max take the long way
    around, so a door swings inward.
    """
    aligned = []
    previous = None
    for frame, quat in keys:
        if previous is not None and sum(a * b for a, b in zip(previous, quat)) < 0.0:
            quat = tuple(-component for component in quat)
        aligned.append((frame, quat))
        previous = quat
    return aligned


def _write_clip(handle, clip):
    _write_string(handle, clip["name"])
    handle.write(struct.pack("<2f", float(clip["start"]), float(clip["end"])))
    handle.write(struct.pack("<I", len(clip["channels"])))
    for channel in clip["channels"]:
        handle.write(struct.pack("<iB", channel["node"], channel["path"]))
        handle.write(struct.pack("<B", 1 if channel["step"] else 0))
        handle.write(struct.pack("<I", len(channel["keys"])))
        width = 4 if channel["path"] == 1 else 3
        for frame, value in channel["keys"]:
            handle.write(struct.pack("<f", float(frame)))
            handle.write(struct.pack("<" + "f" * width, *value[:width]))


def _indices(gltf, blob, primitive, count):
    if "indices" not in primitive:
        return list(range(count))
    raw = _accessor(gltf, blob, primitive["indices"])
    values = [int(item[0]) for item in raw]
    usable = len(values) - (len(values) % 3)
    return values[:usable]


def _accessor(gltf, blob, index):
    accessors = gltf.get("accessors") or []
    if index < 0 or index >= len(accessors):
        raise GlbError("The GLB points at a missing accessor.")
    accessor = accessors[index]
    width = _WIDTH.get(accessor.get("type") or "SCALAR")
    if width is None:
        raise GlbError("The GLB has an unsupported accessor.")
    count = int(accessor.get("count") or 0)
    if "bufferView" not in accessor:
        return [(0.0,) * width for _ in range(count)]
    if accessor.get("sparse"):
        raise GlbError("This GLB uses sparse accessors, which this builder does not read.")
    view = (gltf.get("bufferViews") or [])[accessor["bufferView"]]
    component = _COMPONENTS.get(accessor.get("componentType"))
    if component is None:
        raise GlbError("The GLB has an unsupported number type.")
    size, code = component
    view_start = int(view.get("byteOffset") or 0) + int(accessor.get("byteOffset") or 0)
    stride = int(view.get("byteStride") or (size * width))
    normalized = bool(accessor.get("normalized"))
    rows = []
    for item in range(count):
        start = view_start + item * stride
        values = []
        for column in range(width):
            offset = start + column * size
            number = struct.unpack_from("<" + code, blob, offset)[0]
            if normalized and code != "f":
                number = _normalize(number, code)
            values.append(float(number))
        rows.append(tuple(values))
    return rows


def _normalize(number, code):
    limits = {"b": 127, "B": 255, "h": 32767, "H": 65535, "I": 4294967295}
    return float(number) / float(limits[code])


def _write_string(handle, text):
    raw = str(text).encode("utf-8")
    handle.write(struct.pack("<I", len(raw)))
    handle.write(raw)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _quat_from_axes(axes):
    # axes are columns. m is row, column.
    m = (
        (axes[0][0], axes[1][0], axes[2][0]),
        (axes[0][1], axes[1][1], axes[2][1]),
        (axes[0][2], axes[1][2], axes[2][2]),
    )
    trace = m[0][0] + m[1][1] + m[2][2]
    if trace > 0.0:
        scale = math.sqrt(trace + 1.0) * 2.0
        w = 0.25 * scale
        x = (m[2][1] - m[1][2]) / scale
        y = (m[0][2] - m[2][0]) / scale
        z = (m[1][0] - m[0][1]) / scale
    elif m[0][0] > m[1][1] and m[0][0] > m[2][2]:
        scale = math.sqrt(1.0 + m[0][0] - m[1][1] - m[2][2]) * 2.0
        w = (m[2][1] - m[1][2]) / scale
        x = 0.25 * scale
        y = (m[0][1] + m[1][0]) / scale
        z = (m[0][2] + m[2][0]) / scale
    elif m[1][1] > m[2][2]:
        scale = math.sqrt(1.0 + m[1][1] - m[0][0] - m[2][2]) * 2.0
        w = (m[0][2] - m[2][0]) / scale
        x = (m[0][1] + m[1][0]) / scale
        y = 0.25 * scale
        z = (m[1][2] + m[2][1]) / scale
    else:
        scale = math.sqrt(1.0 + m[2][2] - m[0][0] - m[1][1]) * 2.0
        w = (m[1][0] - m[0][1]) / scale
        x = (m[0][2] + m[2][0]) / scale
        y = (m[1][2] + m[2][1]) / scale
        z = 0.25 * scale
    length = math.sqrt(x * x + y * y + z * z + w * w) or 1.0
    return (x / length, y / length, z / length, w / length)


def _mat_vec(matrix, vector):
    return (
        matrix[0][0] * vector[0] + matrix[0][1] * vector[1] + matrix[0][2] * vector[2],
        matrix[1][0] * vector[0] + matrix[1][1] * vector[1] + matrix[1][2] * vector[2],
        matrix[2][0] * vector[0] + matrix[2][1] * vector[1] + matrix[2][2] * vector[2],
    )


def _pad3(item):
    values = list(item) + [0.0, 0.0, 0.0]
    return (values[0], values[1], values[2])
