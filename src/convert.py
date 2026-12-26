"""Convert GLB files into a zip 3ds Max 2023 can build without FBX."""

import json
import os
import shutil
import zipfile

from gltf_read import GlbError, read_glb
from max_scene import write_scene
from maxscript_write import ms_float, write_maxscript
from session_log import event, start_session

SCENE_NOTE = "Unzip the folder, open 3ds Max, and run the MaxScript."


def convert_batch(glb_paths, output_dir, log, process_holder=None, options=None):
    start_session()
    event(
        "convert",
        "convert_batch",
        {"files": [os.path.basename(path) for path in glb_paths], "count": len(glb_paths)},
        "started",
        None,
    )
    if not glb_paths:
        log("Add at least one GLB file.")
        return 0, 0
    if not output_dir or not str(output_dir).strip():
        log("Choose an output folder.")
        return 0, 0
    output_dir = os.path.abspath(output_dir)
    try:
        os.makedirs(output_dir, exist_ok=True)
    except OSError as exc:
        log(f"Could not use that output folder. {exc}")
        return 0, 0

    log(SCENE_NOTE)
    stems = output_stems(glb_paths)
    succeeded = 0
    failed = 0
    for glb_path, stem in zip(glb_paths, stems):
        log(f"Converting {os.path.basename(glb_path)}")
        try:
            zip_path = convert_one(glb_path, output_dir, stem, log, options)
        except Exception as exc:
            log(f"Error: {exc}")
            failed += 1
            continue
        succeeded += 1
        log(f"Success: {zip_path}")
        log(SCENE_NOTE)
    event("convert", "convert_batch", {"count": len(glb_paths)}, {"succeeded": succeeded, "failed": failed}, None)
    return succeeded, failed


def convert_one(glb_path, output_dir, stem, log, options=None):
    if not os.path.isfile(glb_path):
        raise GlbError(f"Could not find {glb_path}")
    try:
        model = read_glb(glb_path)
    except Exception as exc:
        event("convert", "read_glb", {"file": os.path.basename(glb_path)}, "failed", exc)
        raise
    event(
        "convert",
        "read_glb",
        {"file": os.path.basename(glb_path)},
        {"materials": len(model.materials), "textures": len(model.textures), "warnings": len(model.warnings)},
        None,
    )
    for warning in model.warnings:
        log(f"  {warning}")
    applied = None
    if options and options.get("smart_names"):
        from smart_names import apply_smart_names

        applied = apply_smart_names(glb_path, model, options, log)
    for material in model.materials:
        log("  " + _material_line(material))
    if model.textures:
        log("  Maps: " + ", ".join(item.filename for item in model.textures))
    else:
        log("  No images were embedded in this GLB.")
    for material in model.materials:
        channel_files = model.material_channel_files.get(material.name) or []
        event(
            "convert",
            "channel_maps",
            {"material": material.name},
            {"files": list(channel_files)},
            None,
        )

    work = tempfile_dir()
    try:
        for texture in list(model.textures) + list(model.channel_textures):
            with open(os.path.join(work, texture.filename), "wb") as handle:
                handle.write(texture.data)
        bin_name = stem + ".bin"
        ms_name = stem + ".ms"
        bin_path = os.path.join(work, bin_name)
        ms_path = os.path.join(work, ms_name)
        try:
            object_names = applied.get("object_names") if applied else None
            info = write_scene(glb_path, bin_path, model.materials, object_names)
        except Exception as exc:
            event("convert", "build_scene", {"file": os.path.basename(glb_path), "scene": bin_name}, "failed", exc)
            raise
        event(
            "convert",
            "build_scene",
            {"file": os.path.basename(glb_path), "scene": bin_name},
            {"clips": len(info.get("clips") or []), "warnings": len(info.get("warnings") or [])},
            None,
        )
        skins = info.get("skins") or {}
        if skins.get("skins"):
            event(
                "convert",
                "skin",
                {"file": os.path.basename(glb_path)},
                {
                    "skins": skins.get("skins"),
                    "joints": skins.get("joints"),
                    "skinned_vertices": skins.get("skinned_vertices"),
                    "max_influences": skins.get("max_influences"),
                    "time": skins.get("time"),
                },
                None,
            )
        _log_animation(info, log)
        try:
            original_names = applied.get("original_names") if applied else None
            write_maxscript(ms_path, original_names)
        except Exception as exc:
            event("convert", "write_maxscript", {"script": ms_name}, "failed", exc)
            raise
        event("convert", "write_maxscript", {"script": ms_name}, "wrote", None)
        zip_path = os.path.join(output_dir, stem + "_max.zip")
        try:
            _zip_outputs(
                zip_path,
                work,
                ((bin_path, bin_name), (ms_path, ms_name)),
                list(model.textures) + list(model.channel_textures),
            )
        except Exception as exc:
            event("convert", "zip", {"zip": os.path.basename(zip_path)}, "failed", exc)
            raise
        event(
            "convert",
            "zip",
            {"zip": os.path.basename(zip_path), "maps": len(model.textures) + len(model.channel_textures)},
            "wrote",
            None,
        )
        return zip_path
    finally:
        shutil.rmtree(work, ignore_errors=True)


def output_stems(paths):
    counts = {}
    stems = []
    for path in paths:
        stem = os.path.splitext(os.path.basename(path))[0]
        key = stem.lower()
        counts[key] = counts.get(key, 0) + 1
        if counts[key] == 1:
            stems.append(stem)
        else:
            stems.append(f"{stem}_{counts[key]}")
    return stems


def load_settings():
    path = _settings_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(settings):
    path = _settings_path()
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(settings, handle, indent=2)


def _settings_path():
    root = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(root, "GLBtoMaxFBX", "settings.json")


def _log_animation(info, log):
    for warning in info["warnings"]:
        log("  " + warning)
    clips = info["clips"]
    if not clips:
        log("  No animation in this GLB.")
        return
    if len(clips) == 1:
        clip = clips[0]
        log(
            "  Animation: "
            + clip["name"]
            + ". Frames "
            + _frame_label(clip["start"])
            + " to "
            + _frame_label(clip["end"])
            + "."
        )
        return
    names = ", ".join(clip["name"] for clip in clips)
    log(f"  This GLB has {len(clips)} animations: {names}.")
    log("  They sit one after another on the 3ds Max timeline:")
    for clip in clips:
        log(
            "  "
            + clip["name"]
            + ": frames "
            + _frame_label(clip["start"])
            + " to "
            + _frame_label(clip["end"])
            + "."
        )


def _frame_label(value):
    if abs(value - round(value)) < 1e-3:
        return str(int(round(value)))
    return f"{float(value):.2f}"


def _zip_outputs(zip_path, work, files, textures):
    temp_zip = zip_path + ".part"
    if os.path.exists(temp_zip):
        os.remove(temp_zip)
    try:
        with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path, name in files:
                archive.write(path, arcname=name)
            for texture in textures:
                archive.write(os.path.join(work, texture.filename), arcname=texture.filename)
        if os.path.exists(zip_path):
            os.remove(zip_path)
        os.replace(temp_zip, zip_path)
    except Exception:
        if os.path.exists(temp_zip):
            os.remove(temp_zip)
        raise


def _material_line(material):
    if material.alpha_mode == "BLEND":
        line = (
            f"{material.name}: blend, alpha {ms_float(material.base_color[3])} "
            f"becomes transparency {ms_float(material.transparency)}"
        )
    elif material.alpha_mode == "MASK":
        line = f"{material.name}: mask, transparency 0. The cutout is in the image."
    else:
        line = f"{material.name}: opaque, transparency 0"
    note = _shader_note(material)
    if note:
        line += ". " + note
    return line


def _shader_note(material):
    shader = material.shader
    parts = []
    if shader.clearcoat_on:
        parts.append(
            "clearcoat "
            + ms_float(shader.clearcoat)
            + ", roughness "
            + ms_float(shader.clearcoat_roughness)
        )
    if shader.sheen_on:
        parts.append("sheen")
    if shader.specular_on:
        parts.append("specular")
    if shader.transmission_on:
        parts.append("transmission " + ms_float(shader.transmission))
    if shader.volume_on:
        parts.append("volume")
    if shader.ior_on:
        parts.append("ior " + ms_float(shader.ior))
    if shader.unlit:
        parts.append("unlit")
    if abs(shader.emissive_strength - 1.0) > 1e-5:
        parts.append("emissive strength " + ms_float(shader.emissive_strength))
    if not parts:
        return ""
    return "Shader: " + ", ".join(parts) + "."


def tempfile_dir():
    import tempfile
    return tempfile.mkdtemp(prefix="glb_to_max_")
