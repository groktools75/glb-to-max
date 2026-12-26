"""Read a GLB file: materials, node names, and embedded images."""

import base64
import hashlib
import io
import json
import os
import struct
from dataclasses import dataclass, field
from urllib.parse import unquote

from PIL import Image, UnidentifiedImageError


class GlbError(Exception):
    """The file is not a usable glTF Binary."""


# Map slot ids used in texture filenames.
# base color uses "l" so a material named tower_rgb_lights_logo becomes
# tower_rgb_lights_logo_l.png. Normals use "normal".
PBR_SLOTS = (
    ("baseColorTexture", "l"),
    ("metallicRoughnessTexture", "metallicroughness"),
)
MATERIAL_SLOTS = (
    ("normalTexture", "normal"),
    ("occlusionTexture", "occlusion"),
    ("emissiveTexture", "emissive"),
)


@dataclass
class TextureFile:
    filename: str
    data: bytes
    sha256: str


# These are the shader extensions 3ds Max 2023's glTF Material can store.
# Anything else is reported and left off, rather than guessed.
_MAX_SHADER_EXTENSIONS = {
    "KHR_materials_clearcoat",
    "KHR_materials_sheen",
    "KHR_materials_specular",
    "KHR_materials_transmission",
    "KHR_materials_volume",
    "KHR_materials_ior",
    "KHR_materials_unlit",
    "KHR_materials_emissive_strength",
}


@dataclass
class ShaderDef:
    """glTF shader extensions, in the form Max's glTF Material uses."""

    normal_scale: float = 1.0
    occlusion_strength: float = 1.0
    emissive_strength: float = 1.0
    unlit: bool = False
    clearcoat_on: bool = False
    clearcoat: float = 0.0
    clearcoat_roughness: float = 0.0
    clearcoat_normal: float = 1.0
    sheen_on: bool = False
    sheen_color: tuple = (1.0, 1.0, 1.0)
    sheen_roughness: float = 0.0
    specular_on: bool = False
    specular: float = 1.0
    specular_color: tuple = (1.0, 1.0, 1.0)
    transmission_on: bool = False
    transmission: float = 0.0
    volume_on: bool = False
    thickness: float = 0.0
    attenuation_distance: float = 1000000.0
    attenuation_color: tuple = (1.0, 1.0, 1.0)
    ior_on: bool = False
    ior: float = 1.5


@dataclass
class MaterialDef:
    name: str
    base_color: tuple
    metallic: float
    roughness: float
    alpha_mode: str
    alpha_cutoff: float
    transparency: float
    maps: dict
    has_base_alpha: bool
    shader: ShaderDef = field(default_factory=ShaderDef)


@dataclass
class GlbModel:
    materials: list = field(default_factory=list)
    textures: list = field(default_factory=list)
    node_names: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    # First filename for each unique image, so Blender embeds that name.
    image_links: list = field(default_factory=list)
    channel_textures: list = field(default_factory=list)
    material_channel_files: dict = field(default_factory=dict)


def read_glb(path):
    data = _read_file(path)
    gltf, bin_chunk = _parse_glb(data)
    base_dir = os.path.dirname(os.path.abspath(path))
    model = GlbModel()
    model.node_names = [node.get("name") or "" for node in gltf.get("nodes", [])]

    images = []
    for index, image in enumerate(gltf.get("images", [])):
        try:
            blob, mime = _image_bytes(gltf, bin_chunk, image, base_dir)
        except GlbError as exc:
            raise GlbError(f"Image {index}: {exc}") from exc
        images.append((blob, mime, image.get("name") or ""))

    used = set()
    filenames = set()
    referenced = set()

    materials = gltf.get("materials", [])
    for index, material in enumerate(materials):
        definition, slots = _material_def(material, index, images, gltf, filenames, model.warnings)
        model.materials.append(definition)
        for image_index, filename in slots:
            referenced.add(image_index)
            _add_texture(model, images[image_index][0], filename, used)

    for index, (blob, mime, name) in enumerate(images):
        if index in referenced:
            continue
        ext = _extension(blob, mime)
        label = _safe_filename(name) if name else f"image_{index}"
        filename = _unique_filename(filenames, label + ext)
        _add_texture(model, blob, filename, used)
        model.warnings.append(f"Image {index} is not used by a material. It was still extracted as {filename}.")

    _split_channel_maps(model)
    return model


_CHANNEL_LETTER = "RGBA"


def channel_png_name(filename, channel):
    stem, _ext = os.path.splitext(filename)
    return stem + "_" + _CHANNEL_LETTER[channel] + ".png"


def channel_jobs_for_material(material):
    """(filename, channel) pairs that MaxScript glbChannel would read."""
    jobs = []
    maps = material.maps
    shader = material.shader
    if maps.get("metallicroughness"):
        jobs.append((maps["metallicroughness"], 1))
        jobs.append((maps["metallicroughness"], 2))
    if maps.get("occlusion"):
        jobs.append((maps["occlusion"], 0))
    if material.alpha_mode == "MASK" and material.has_base_alpha and maps.get("l"):
        jobs.append((maps["l"], 3))
    if shader.clearcoat_on:
        if maps.get("clearcoat"):
            jobs.append((maps["clearcoat"], 0))
        if maps.get("clearcoatroughness"):
            jobs.append((maps["clearcoatroughness"], 1))
    if shader.sheen_on and maps.get("sheenroughness"):
        jobs.append((maps["sheenroughness"], 3))
    if shader.specular_on and maps.get("specular"):
        jobs.append((maps["specular"], 3))
    if shader.transmission_on and maps.get("transmission"):
        jobs.append((maps["transmission"], 0))
    if shader.volume_on and maps.get("thickness"):
        jobs.append((maps["thickness"], 1))
    return jobs


def grey_png_from_channel(data, channel):
    image = Image.open(io.BytesIO(data))
    image.load()
    band = image.convert("RGBA").split()[channel]
    out = io.BytesIO()
    band.save(out, format="PNG")
    return out.getvalue()


def _split_channel_maps(model):
    by_name = {item.filename: item for item in model.textures}
    written = {}
    failed = set()
    for material in model.materials:
        names = []
        seen = set()
        for filename, channel in channel_jobs_for_material(material):
            key = (filename, channel)
            grey_name = channel_png_name(filename, channel)
            if key in written:
                if grey_name not in seen:
                    names.append(grey_name)
                    seen.add(grey_name)
                continue
            if filename in failed:
                continue
            source = by_name.get(filename)
            if source is None:
                continue
            try:
                png = grey_png_from_channel(source.data, channel)
            except (OSError, ValueError, SyntaxError, UnidentifiedImageError):
                failed.add(filename)
                note = f"{filename} could not be decoded, so its packed channels stay on the original map."
                if note not in model.warnings:
                    model.warnings.append(note)
                continue
            digest = hashlib.sha256(png).hexdigest()
            texture = TextureFile(filename=grey_name, data=png, sha256=digest)
            written[key] = texture
            model.channel_textures.append(texture)
            names.append(grey_name)
            seen.add(grey_name)
        model.material_channel_files[material.name] = names


def transparency_for(alpha_mode, alpha):
    """Max Physical Material: 0 is solid, 1 is clear. glTF alpha is opacity."""
    if alpha_mode == "BLEND":
        return 1.0 - float(alpha)
    return 0.0


def _read_file(path):
    try:
        with open(path, "rb") as handle:
            return handle.read()
    except OSError as exc:
        raise GlbError(f"Could not read {os.path.basename(path)}. {exc}") from exc


def _parse_glb(data):
    if len(data) < 20 or data[:4] != b"glTF":
        raise GlbError("This is not a glTF Binary (.glb) file.")
    _magic, version, length = struct.unpack_from("<4sII", data, 0)
    if version != 2:
        raise GlbError(f"This GLB is version {version}. Only glTF 2 is supported.")
    if length > len(data):
        raise GlbError("This GLB is cut off.")
    offset = 12
    json_chunk = None
    bin_chunk = b""
    while offset + 8 <= length:
        chunk_length, chunk_type = struct.unpack_from("<I4s", data, offset)
        offset += 8
        chunk = data[offset:offset + chunk_length]
        offset += chunk_length
        if chunk_type == b"JSON":
            if chunk.startswith(b"\xef\xbb\xbf"):
                chunk = chunk[3:]
            try:
                json_chunk = json.loads(chunk.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise GlbError("The GLB JSON could not be read.") from exc
        elif chunk_type == b"BIN\x00":
            bin_chunk = chunk
    if json_chunk is None:
        raise GlbError("The GLB has no JSON chunk.")
    buffers = json_chunk.get("buffers") or []
    if buffers and "byteLength" in buffers[0] and "uri" not in buffers[0]:
        bin_chunk = bin_chunk[:buffers[0]["byteLength"]]
    return json_chunk, bin_chunk


def _buffer_bytes(gltf, bin_chunk, buffer_index, base_dir):
    buffers = gltf.get("buffers") or []
    if buffer_index < 0 or buffer_index >= len(buffers):
        raise GlbError("An image points at a missing buffer.")
    buffer = buffers[buffer_index]
    if "uri" not in buffer:
        return bin_chunk
    return _uri_bytes(buffer["uri"], buffer.get("mimeType"), base_dir)[0]


def _image_bytes(gltf, bin_chunk, image, base_dir):
    if "bufferView" in image:
        views = gltf.get("bufferViews") or []
        view_index = image["bufferView"]
        if view_index < 0 or view_index >= len(views):
            raise GlbError("An image points at a missing buffer view.")
        view = views[view_index]
        blob = _buffer_bytes(gltf, bin_chunk, view.get("buffer", 0), base_dir)
        start = view.get("byteOffset", 0)
        end = start + view["byteLength"]
        if end > len(blob):
            raise GlbError("An embedded image runs past the end of the file.")
        data = blob[start:end]
        return data, image.get("mimeType") or _mime_from_bytes(data)
    uri = image.get("uri")
    if not uri:
        raise GlbError("An image has no data.")
    return _uri_bytes(uri, image.get("mimeType"), base_dir)


def _uri_bytes(uri, mime, base_dir):
    if uri.startswith("data:"):
        header, _, encoded = uri.partition(",")
        mime_part = header[5:].split(";")[0] if header.startswith("data:") else mime
        try:
            data = base64.b64decode(encoded)
        except ValueError as exc:
            raise GlbError("An image data URI could not be decoded.") from exc
        return data, mime_part or mime or _mime_from_bytes(data)
    if uri.startswith(("http://", "https://")):
        raise GlbError("This GLB points at an image on the web. Local images only.")
    relative = unquote(uri)
    path = os.path.normpath(os.path.join(base_dir, relative))
    if not os.path.isfile(path):
        raise GlbError(f"Missing image file: {relative}")
    try:
        with open(path, "rb") as handle:
            data = handle.read()
    except OSError as exc:
        raise GlbError(f"Could not read image {relative}. {exc}") from exc
    return data, mime or _mime_from_bytes(data)


def _material_def(material, index, images, gltf, filenames, warnings):
    name = material.get("name") or f"Material_{index}"
    pbr = material.get("pbrMetallicRoughness") or {}
    base = list(pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0]))
    while len(base) < 4:
        base.append(1.0)
    metallic = float(pbr.get("metallicFactor", 1.0))
    roughness = float(pbr.get("roughnessFactor", 1.0))
    alpha_mode = str(material.get("alphaMode") or "OPAQUE").upper()
    if alpha_mode not in {"OPAQUE", "BLEND", "MASK"}:
        warnings.append(f"{name}: unknown alpha mode {alpha_mode}. Treated as opaque.")
        alpha_mode = "OPAQUE"
    cutoff = float(material.get("alphaCutoff", 0.5))
    alpha = float(base[3])
    maps = {}
    slots = []
    has_alpha = False

    def take(block, key, slot):
        nonlocal has_alpha
        info = (block or {}).get(key)
        if not info:
            return
        if isinstance(info, dict) and "KHR_texture_transform" in (info.get("extensions") or {}):
            note = (
                f"{name}: the {slot} image is used, but its glTF offset and repeat "
                "are not copied onto the Max bitmap."
            )
            if note not in warnings:
                warnings.append(note)
        image_index = _image_index(gltf, info, name, slot, warnings)
        if image_index is None:
            return
        if image_index < 0 or image_index >= len(images):
            warnings.append(f"{name}: {slot} points at a missing image.")
            return
        blob, mime, _image_name = images[image_index]
        ext = _extension(blob, mime)
        filename = _unique_filename(filenames, _safe_filename(name) + "_" + slot + ext)
        maps[slot] = filename
        slots.append((image_index, filename))
        if slot == "l" and _has_alpha(blob, mime):
            has_alpha = True

    for key, slot in PBR_SLOTS:
        take(pbr, key, slot)
    for key, slot in MATERIAL_SLOTS:
        take(material, key, slot)
    shader = _shader_def(material, name, warnings, take)

    definition = MaterialDef(
        name=name,
        base_color=(float(base[0]), float(base[1]), float(base[2]), alpha),
        metallic=metallic,
        roughness=roughness,
        alpha_mode=alpha_mode,
        alpha_cutoff=cutoff,
        transparency=transparency_for(alpha_mode, alpha),
        maps=maps,
        has_base_alpha=has_alpha,
        shader=shader,
    )
    return definition, slots


def _shader_def(material, name, warnings, take):
    """Read the shader extensions Max's glTF Material knows how to show."""
    shader = ShaderDef()
    normal_info = material.get("normalTexture") or {}
    occlusion_info = material.get("occlusionTexture") or {}
    shader.normal_scale = _number(normal_info.get("scale"), 1.0)
    shader.occlusion_strength = _number(occlusion_info.get("strength"), 1.0)
    extensions = material.get("extensions") or {}
    if not isinstance(extensions, dict):
        return shader

    for key in extensions:
        if key not in _MAX_SHADER_EXTENSIONS:
            warnings.append(
                f"{name}: Max's glTF material has no slot for {key}, so that part of the shader was left off."
            )

    if "KHR_materials_unlit" in extensions:
        shader.unlit = True

    strength = extensions.get("KHR_materials_emissive_strength") or {}
    if isinstance(strength, dict) and "KHR_materials_emissive_strength" in extensions:
        shader.emissive_strength = _number(strength.get("emissiveStrength"), 1.0)

    coat = extensions.get("KHR_materials_clearcoat") or {}
    if isinstance(coat, dict) and "KHR_materials_clearcoat" in extensions:
        shader.clearcoat_on = True
        shader.clearcoat = _number(coat.get("clearcoatFactor"), 0.0)
        shader.clearcoat_roughness = _number(coat.get("clearcoatRoughnessFactor"), 0.0)
        coat_normal = coat.get("clearcoatNormalTexture") or {}
        shader.clearcoat_normal = _number(coat_normal.get("scale"), 1.0) if isinstance(coat_normal, dict) else 1.0
        take(coat, "clearcoatTexture", "clearcoat")
        take(coat, "clearcoatRoughnessTexture", "clearcoatroughness")
        take(coat, "clearcoatNormalTexture", "clearcoatnormal")

    sheen = extensions.get("KHR_materials_sheen") or {}
    if isinstance(sheen, dict) and "KHR_materials_sheen" in extensions:
        shader.sheen_on = True
        shader.sheen_color = _color3(sheen.get("sheenColorFactor"), (1.0, 1.0, 1.0))
        shader.sheen_roughness = _number(sheen.get("sheenRoughnessFactor"), 0.0)
        take(sheen, "sheenColorTexture", "sheencolor")
        take(sheen, "sheenRoughnessTexture", "sheenroughness")

    specular = extensions.get("KHR_materials_specular") or {}
    if isinstance(specular, dict) and "KHR_materials_specular" in extensions:
        shader.specular_on = True
        shader.specular = _number(specular.get("specularFactor"), 1.0)
        shader.specular_color = _color3(specular.get("specularColorFactor"), (1.0, 1.0, 1.0))
        take(specular, "specularTexture", "specular")
        take(specular, "specularColorTexture", "specularcolor")

    transmission = extensions.get("KHR_materials_transmission") or {}
    if isinstance(transmission, dict) and "KHR_materials_transmission" in extensions:
        shader.transmission_on = True
        shader.transmission = _number(transmission.get("transmissionFactor"), 0.0)
        take(transmission, "transmissionTexture", "transmission")

    volume = extensions.get("KHR_materials_volume") or {}
    if isinstance(volume, dict) and "KHR_materials_volume" in extensions:
        shader.volume_on = True
        shader.thickness = _number(volume.get("thicknessFactor"), 0.0)
        if "attenuationDistance" in volume:
            shader.attenuation_distance = _number(volume.get("attenuationDistance"), 1000000.0)
        shader.attenuation_color = _color3(volume.get("attenuationColor"), (1.0, 1.0, 1.0))
        take(volume, "thicknessTexture", "thickness")

    ior = extensions.get("KHR_materials_ior") or {}
    if isinstance(ior, dict) and "KHR_materials_ior" in extensions:
        shader.ior_on = True
        shader.ior = _number(ior.get("ior"), 1.5)

    return shader


def _number(value, default):
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def _color3(value, default):
    if not isinstance(value, (list, tuple)) or len(value) < 3:
        return default
    try:
        return (float(value[0]), float(value[1]), float(value[2]))
    except (TypeError, ValueError):
        return default


def _image_index(gltf, texture_info, material_name, slot, warnings):
    textures = gltf.get("textures") or []
    index = texture_info.get("index")
    if index is None or index < 0 or index >= len(textures):
        warnings.append(f"{material_name}: {slot} points at a missing texture.")
        return None
    source = textures[index].get("source")
    if source is None:
        warnings.append(f"{material_name}: {slot} has no image (it may be a special texture extension).")
        return None
    return source


def _add_texture(model, data, filename, used_hashes):
    digest = hashlib.sha256(data).hexdigest()
    model.textures.append(TextureFile(filename=filename, data=data, sha256=digest))
    if digest not in used_hashes:
        used_hashes.add(digest)
        model.image_links.append({"sha256": digest, "filename": filename})


def _safe_filename(name):
    cleaned = []
    for char in name:
        if char in '<>:"/\\|?*' or ord(char) < 32:
            cleaned.append("_")
        else:
            cleaned.append(char)
    text = "".join(cleaned).rstrip(" .")
    if len(text) > 80:
        text = text[:80].rstrip(" .")
    return text or "material"


def _unique_filename(used, filename):
    key = filename.lower()
    if key not in used:
        used.add(key)
        return filename
    stem, ext = os.path.splitext(filename)
    number = 2
    while True:
        candidate = f"{stem}_{number}{ext}"
        if candidate.lower() not in used:
            used.add(candidate.lower())
            return candidate
        number += 1


def _extension(data, mime):
    mime = (mime or "").lower()
    if "png" in mime or data.startswith(b"\x89PNG"):
        return ".png"
    if "jpeg" in mime or "jpg" in mime or data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if "webp" in mime or (data.startswith(b"RIFF") and b"WEBP" in data[:16]):
        return ".webp"
    return ".bin"


def _mime_from_bytes(data):
    if data.startswith(b"\x89PNG"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    return "application/octet-stream"


def _has_alpha(data, mime):
    if not (data.startswith(b"\x89PNG") or (mime or "").lower().find("png") >= 0):
        return False
    if len(data) >= 26 and data[12:16] == b"IHDR":
        color_type = data[25]
        if color_type in (4, 6):
            return True
    return b"tRNS" in data
