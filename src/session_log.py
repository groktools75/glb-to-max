"""Session log for GLB to Max. One file per run, kept under APPDATA."""

import datetime
import os


_session_path = None


def log_dir():
    root = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(root, "GLBtoMaxFBX", "logs")


def start_session():
    """Open a new log file for this process. Older sessions stay on disk."""
    global _session_path
    if _session_path:
        return _session_path
    folder = log_dir()
    try:
        os.makedirs(folder, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        path = os.path.join(folder, "session-" + stamp + ".log")
        suffix = 2
        while os.path.exists(path):
            path = os.path.join(folder, "session-" + stamp + "-" + str(suffix) + ".log")
            suffix += 1
        _session_path = path
        event("session_log", "start_session", {}, "started", None)
    except OSError:
        _session_path = None
    return _session_path


def event(module, step, inputs, result, error=None):
    """Write one structured line. File names only; never file contents."""
    path = _session_path or start_session()
    if not path:
        return
    record = {
        "time": datetime.datetime.now().isoformat(timespec="seconds"),
        "module": module,
        "step": step,
        "inputs": _safe(inputs),
        "result": _safe(result),
    }
    if error is not None:
        record["error"] = _safe_error(error)
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(_format(record) + "\n")
    except OSError:
        return


def _format(record):
    parts = [
        record["time"],
        "module=" + str(record["module"]),
        "step=" + str(record["step"]),
        "inputs=" + str(record["inputs"]),
        "result=" + str(record["result"]),
    ]
    if "error" in record:
        parts.append("error=" + str(record["error"]))
    return " | ".join(parts)


def _safe(value):
    if isinstance(value, dict):
        return {str(key): _safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(item) for item in value]
    if isinstance(value, str):
        return _file_name_if_path(value)
    return value


def _file_name_if_path(text):
    if not text:
        return text
    if ("\\" in text or "/" in text) and (os.path.isabs(text) or ":" in text[:3]):
        return os.path.basename(text.rstrip("\\/"))
    return text


def _safe_error(error):
    if isinstance(error, BaseException):
        text = type(error).__name__ + ": " + str(error)
        return _scrub_paths(text)
    return _scrub_paths(str(error))


def _scrub_paths(text):
    pieces = []
    for token in str(text).replace("/", "\\").split():
        if "\\" in token or (len(token) > 2 and token[1] == ":"):
            pieces.append(os.path.basename(token.rstrip("\\/")))
        else:
            pieces.append(token)
    return " ".join(pieces)

