"""Optional Grok names for objects and materials. Off unless the artist opts in."""

import json
import re
import urllib.error
import urllib.request

from gltf_read import _parse_glb, _read_file
from max_scene import _object_name, _ordered_nodes
from session_log import event

MODELS_URL = "https://api.x.ai/v1/models"
CHAT_URL = "https://api.x.ai/v1/chat/completions"
TIMEOUT_SEC = 30
KEYRING_SERVICE = "GLBtoMaxFBX"
KEYRING_USER = "xai_api_key"
KEY_PLACEHOLDER = "********"
NOTE = (
    "Uses your own xAI API key; xAI charges per request; "
    "object names and sizes are sent to xAI."
)
FALLBACK_LINE = "Smart names were not used. Original names were kept."
MAX_NAME = 64

_SKIP_MODEL = re.compile(
    r"(image|video|imagine|voice|tts|audio|embed|whisper)",
    re.IGNORECASE,
)


class SmartNameError(Exception):
    """Smart names could not be applied. Conversion still uses the original names."""

    def __init__(self, error_type, message=""):
        super().__init__(message or error_type)
        self.error_type = error_type


def load_api_key():
    try:
        import keyring
    except ImportError:
        return ""
    try:
        value = keyring.get_password(KEYRING_SERVICE, KEYRING_USER)
    except Exception:
        return ""
    return value or ""


def store_api_key(value):
    text = (value or "").strip()
    if not text or KEY_PLACEHOLDER in text:
        return False
    import keyring

    keyring.set_password(KEYRING_SERVICE, KEYRING_USER, text)
    return True


def key_is_stored(settings=None):
    """True when settings say a key was stored. Does not read the secret."""
    if settings is None:
        return False
    return bool(settings.get("xai_key_present"))


def apply_smart_names(glb_path, model, options, log):
    """Rename objects and materials when Smart names is on. Never raises to convert."""
    options = options or {}
    if not options.get("smart_names"):
        return None
    request_size = 0
    object_count = 0
    try:
        key = load_api_key()
        if not key:
            raise SmartNameError("no_key")
        summary = build_summary(glb_path, model)
        object_count = len(summary["objects"])
        payload = json.dumps(summary, separators=(",", ":"), ensure_ascii=True)
        request_size = len(payload.encode("utf-8"))
        _assert_compact(summary)
        model_name = _choose_model(key, options.get("grok_model") or "")
        raw = _chat(key, model_name, payload)
        parsed = _parse_reply(raw)
        names = _apply_reply(glb_path, model, summary, parsed)
        event(
            "smart_names",
            "rename",
            {
                "request_size": request_size,
                "object_count": object_count,
                "material_count": len(summary["materials"]),
            },
            "applied",
            None,
        )
        log("Smart names applied.")
        return names
    except Exception as exc:
        error_type = getattr(exc, "error_type", None) or type(exc).__name__
        event(
            "smart_names",
            "rename",
            {"request_size": request_size, "object_count": object_count},
            "fallback",
            error_type,
        )
        log(FALLBACK_LINE + " (" + str(error_type) + ")")
        return None


def build_summary(glb_path, model):
    gltf, blob = _parse_glb(_read_file(glb_path))
    nodes = gltf.get("nodes") or []
    meshes = gltf.get("meshes") or []
    order, parents = _ordered_nodes(gltf)
    node_names = {node.get("name") or "" for node in nodes}
    children = {
        index: list(node.get("children") or []) for index, node in enumerate(nodes)
    }
    objects = []
    for gltf_index in order:
        node = nodes[gltf_index]
        current = _object_name(node, node_names, meshes)
        objects.append(
            {
                "id": gltf_index,
                "name": current,
                "path": _node_path(gltf_index, nodes, parents, node_names, meshes),
                "children": [
                    _object_name(nodes[child], node_names, meshes)
                    for child in children.get(gltf_index, [])
                    if 0 <= child < len(nodes)
                ],
                "bbox_size": _round3(_bbox_for_node(gltf, blob, gltf_index)[0]),
                "bbox_centre": _round3(_bbox_for_node(gltf, blob, gltf_index)[1]),
                "vertex_count": _vertex_count(gltf, node),
                "material": _node_material_summary(model, gltf, node),
            }
        )
    materials = []
    for index, material in enumerate(model.materials):
        materials.append(
            {
                "id": index,
                "name": material.name,
                "base_colour": [round(float(c), 4) for c in material.base_color],
                "metallic": round(float(material.metallic), 4),
                "roughness": round(float(material.roughness), 4),
                "alpha_mode": material.alpha_mode,
                "textures": [material.maps[slot] for slot in sorted(material.maps)],
            }
        )
    return {"objects": objects, "materials": materials}


def sanitize_name(text, fallback):
    raw = "" if text is None else str(text)
    cleaned = []
    for char in raw:
        code = ord(char)
        if code < 32 or code > 126:
            continue
        if char in "\\/\"'`#;:()[]{}<>":
            continue
        cleaned.append(char)
    name = "".join(cleaned).strip()
    name = re.sub(r"\s+", " ", name)
    if len(name) > MAX_NAME:
        name = name[:MAX_NAME].rstrip()
    if not name:
        name = sanitize_name(fallback, "Object") if fallback != "Object" else "Object"
        if not name:
            name = "Object"
    return name


def unique_names(names):
    used = set()
    result = []
    for name in names:
        candidate = name
        if candidate.lower() in used:
            stem = name[: max(1, MAX_NAME - 3)].rstrip()
            number = 2
            while True:
                suffix = "_" + str(number)
                candidate = stem[: MAX_NAME - len(suffix)] + suffix
                if candidate.lower() not in used:
                    break
                number += 1
        used.add(candidate.lower())
        result.append(candidate)
    return result


def choose_default_model(model_ids):
    text_ids = [item for item in model_ids if item and not _SKIP_MODEL.search(item)]
    grok = [item for item in text_ids if "grok" in item.lower()]
    pool = grok or text_ids
    ranked = []
    for item in pool:
        lower = item.lower()
        score = 50
        if "mini" in lower and "fast" in lower:
            score = 0
        elif "mini" in lower:
            score = 1
        elif "fast" in lower and "non-reasoning" in lower:
            score = 2
        elif "fast" in lower:
            score = 3
        elif "non-reasoning" in lower:
            score = 4
        elif lower.startswith("grok-4.3"):
            score = 5
        ranked.append((score, item))
    ranked.sort()
    return ranked[0][1] if ranked else ""


def _apply_reply(glb_path, model, summary, parsed):
    gltf, _blob = _parse_glb(_read_file(glb_path))
    nodes = gltf.get("nodes") or []
    meshes = gltf.get("meshes") or []
    order, _parents = _ordered_nodes(gltf)
    node_names = {node.get("name") or "" for node in nodes}

    object_guess = {}
    for item in parsed.get("objects") or []:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        object_guess[index] = item.get("name")

    material_guess = {}
    for item in parsed.get("materials") or []:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("id"))
        except (TypeError, ValueError):
            continue
        material_guess[index] = item.get("name")

    original_by_index = {}
    proposed_objects = []
    for gltf_index in order:
        original = _object_name(nodes[gltf_index], node_names, meshes)
        original_by_index[gltf_index] = original
        guess = object_guess.get(gltf_index, original)
        proposed_objects.append(sanitize_name(guess, original or "Object"))
    unique_objects = unique_names(proposed_objects)
    object_names = {
        gltf_index: unique_objects[offset] for offset, gltf_index in enumerate(order)
    }

    proposed_materials = []
    original_materials = []
    for index, material in enumerate(model.materials):
        original_materials.append(material.name)
        guess = material_guess.get(index, material.name)
        proposed_materials.append(sanitize_name(guess, material.name or "Material"))
    unique_materials = unique_names(proposed_materials)
    for index, material in enumerate(model.materials):
        material.name = unique_materials[index]

    originals_written = [original_by_index[gltf_index] for gltf_index in order]
    return {
        "object_names": object_names,
        "original_names": originals_written,
        "original_materials": original_materials,
    }


def _choose_model(key, configured):
    status, body = _http("GET", MODELS_URL, key, None)
    if status < 200 or status >= 300:
        raise SmartNameError("http_" + str(status))
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SmartNameError("bad_json") from exc
    ids = []
    for item in data.get("data") or []:
        if isinstance(item, dict) and item.get("id"):
            ids.append(str(item["id"]))
        elif isinstance(item, str):
            ids.append(item)
    configured = (configured or "").strip()
    if configured:
        return configured
    chosen = choose_default_model(ids)
    if not chosen:
        raise SmartNameError("no_model")
    return chosen


def _chat(key, model_name, summary_json):
    schema = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "objects": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                    },
                    "required": ["id", "name"],
                },
            },
            "materials": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "id": {"type": "integer"},
                        "name": {"type": "string"},
                    },
                    "required": ["id", "name"],
                },
            },
        },
        "required": ["objects", "materials"],
    }
    body = {
        "model": model_name,
        "temperature": 0,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You name 3ds Max objects and materials. Reply with JSON only. "
                    "Use short ASCII names. No slashes or quotes. At most 64 characters. "
                    "Keep ids unchanged."
                ),
            },
            {
                "role": "user",
                "content": summary_json,
            },
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "smart_names",
                "schema": schema,
                "strict": True,
            },
        },
    }
    status, raw = _http("POST", CHAT_URL, key, body)
    if status < 200 or status >= 300:
        raise SmartNameError("http_" + str(status))
    return raw


def _parse_reply(raw):
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, AttributeError) as exc:
        raise SmartNameError("bad_json") from exc
    content = data
    if isinstance(data, dict) and "choices" in data:
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise SmartNameError("bad_json") from exc
        if isinstance(content, str):
            try:
                content = json.loads(content)
            except json.JSONDecodeError as exc:
                raise SmartNameError("bad_json") from exc
    if not isinstance(content, dict):
        raise SmartNameError("bad_json")
    if "objects" not in content or "materials" not in content:
        raise SmartNameError("bad_json")
    return content


def _http(method, url, key, body):
    payload = None if body is None else json.dumps(body).encode("utf-8")
    last_error = None
    for attempt in range(2):
        request = urllib.request.Request(url, data=payload, method=method)
        request.add_header("Authorization", "Bearer " + key)
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SEC) as response:
                return response.getcode(), response.read()
        except urllib.error.HTTPError as exc:
            last_error = SmartNameError("http_" + str(exc.code))
        except TimeoutError as exc:
            last_error = SmartNameError("timeout")
            last_error.__cause__ = exc
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", None)
            if isinstance(reason, TimeoutError) or "timed out" in str(exc).lower():
                last_error = SmartNameError("timeout")
            else:
                last_error = SmartNameError("offline")
        except Exception as exc:
            last_error = SmartNameError(type(exc).__name__)
        if attempt == 0:
            continue
        raise last_error
    raise last_error or SmartNameError("offline")


def _assert_compact(summary):
    blob = json.dumps(summary)
    for banned in (
        "positions",
        "vertices",
        "indices",
        "image_data",
        "file_path",
        "glb_path",
    ):
        if banned in blob:
            raise SmartNameError("summary")


def _node_path(index, nodes, parents, node_names, meshes):
    parts = []
    seen = set()
    current = index
    while current is not None and current not in seen and 0 <= current < len(nodes):
        seen.add(current)
        parts.append(
            _object_name(nodes[current], node_names, meshes) or ("node_" + str(current))
        )
        current = parents.get(current)
    parts.reverse()
    return "/".join(parts)


def _vertex_count(gltf, node):
    mesh_index = node.get("mesh")
    meshes = gltf.get("meshes") or []
    if not isinstance(mesh_index, int) or mesh_index < 0 or mesh_index >= len(meshes):
        return 0
    total = 0
    accessors = gltf.get("accessors") or []
    for primitive in meshes[mesh_index].get("primitives") or []:
        attrs = primitive.get("attributes") or {}
        pos = attrs.get("POSITION")
        if isinstance(pos, int) and 0 <= pos < len(accessors):
            total += int(accessors[pos].get("count") or 0)
    return total


def _node_material_summary(model, gltf, node):
    mesh_index = node.get("mesh")
    meshes = gltf.get("meshes") or []
    if not isinstance(mesh_index, int) or mesh_index < 0 or mesh_index >= len(meshes):
        return None
    material_index = None
    for primitive in meshes[mesh_index].get("primitives") or []:
        if primitive.get("material") is not None:
            material_index = primitive.get("material")
            break
    if (
        not isinstance(material_index, int)
        or material_index < 0
        or material_index >= len(model.materials)
    ):
        return None
    material = model.materials[material_index]
    return {
        "name": material.name,
        "base_colour": [round(float(c), 4) for c in material.base_color],
        "metallic": round(float(material.metallic), 4),
        "roughness": round(float(material.roughness), 4),
        "alpha_mode": material.alpha_mode,
        "textures": [material.maps[slot] for slot in sorted(material.maps)],
    }


def _bbox_for_node(gltf, blob, gltf_index):
    nodes = gltf.get("nodes") or []
    node = nodes[gltf_index]
    mesh_index = node.get("mesh")
    meshes = gltf.get("meshes") or []
    points = []
    if isinstance(mesh_index, int) and 0 <= mesh_index < len(meshes):
        accessors = gltf.get("accessors") or []
        for primitive in meshes[mesh_index].get("primitives") or []:
            attrs = primitive.get("attributes") or {}
            pos = attrs.get("POSITION")
            if not isinstance(pos, int) or pos < 0 or pos >= len(accessors):
                continue
            accessor = accessors[pos]
            minimum = accessor.get("min")
            maximum = accessor.get("max")
            if (
                isinstance(minimum, list)
                and isinstance(maximum, list)
                and len(minimum) >= 3
                and len(maximum) >= 3
            ):
                for x in (minimum[0], maximum[0]):
                    for y in (minimum[1], maximum[1]):
                        for z in (minimum[2], maximum[2]):
                            points.append((float(x), float(y), float(z)))
            else:
                points.extend(_read_positions(gltf, blob, pos))
    if not points:
        origin = _world_point(gltf, gltf_index, (0.0, 0.0, 0.0))
        return (0.0, 0.0, 0.0), origin
    world = [_world_point(gltf, gltf_index, point) for point in points]
    xs = [p[0] for p in world]
    ys = [p[1] for p in world]
    zs = [p[2] for p in world]
    size = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    centre = (
        (min(xs) + max(xs)) * 0.5,
        (min(ys) + max(ys)) * 0.5,
        (min(zs) + max(zs)) * 0.5,
    )
    return size, centre


def _read_positions(gltf, blob, accessor_index):
    from max_scene import _accessor

    try:
        return [tuple(item[:3]) for item in _accessor(gltf, blob, accessor_index)]
    except Exception:
        return []


def _world_point(gltf, gltf_index, point):
    matrix = _world_matrix(gltf, gltf_index)
    x, y, z = point
    return (
        matrix[0] * x + matrix[4] * y + matrix[8] * z + matrix[12],
        matrix[1] * x + matrix[5] * y + matrix[9] * z + matrix[13],
        matrix[2] * x + matrix[6] * y + matrix[10] * z + matrix[14],
    )


def _world_matrix(gltf, gltf_index):
    nodes = gltf.get("nodes") or []
    _order, parents = _ordered_nodes(gltf)
    chain = []
    current = gltf_index
    seen = set()
    while current is not None and current not in seen and 0 <= current < len(nodes):
        seen.add(current)
        chain.append(current)
        current = parents.get(current)
    chain.reverse()
    matrix = _identity()
    for index in chain:
        matrix = _mul(matrix, _local_matrix(nodes[index]))
    return matrix


def _local_matrix(node):
    if node.get("matrix"):
        values = [float(v) for v in node["matrix"]]
        while len(values) < 16:
            values.append(0.0)
        return values[:16]
    tx, ty, tz = (node.get("translation") or [0.0, 0.0, 0.0])[:3]
    qx, qy, qz, qw = (node.get("rotation") or [0.0, 0.0, 0.0, 1.0])[:4]
    sx, sy, sz = (node.get("scale") or [1.0, 1.0, 1.0])[:3]
    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz
    rot = [
        1 - 2 * (yy + zz),
        2 * (xy + wz),
        2 * (xz - wy),
        0.0,
        2 * (xy - wz),
        1 - 2 * (xx + zz),
        2 * (yz + wx),
        0.0,
        2 * (xz + wy),
        2 * (yz - wx),
        1 - 2 * (xx + yy),
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
    ]
    scale = _identity()
    scale[0], scale[5], scale[10] = float(sx), float(sy), float(sz)
    trans = _identity()
    trans[12], trans[13], trans[14] = float(tx), float(ty), float(tz)
    return _mul(trans, _mul(rot, scale))


def _identity():
    return [
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0,
    ]


def _mul(a, b):
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = (
                a[0 * 4 + row] * b[col * 4 + 0]
                + a[1 * 4 + row] * b[col * 4 + 1]
                + a[2 * 4 + row] * b[col * 4 + 2]
                + a[3 * 4 + row] * b[col * 4 + 3]
            )
    return out


def _round3(values):
    return [round(float(v), 4) for v in values]
