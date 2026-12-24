"""afterFileEdit: scan the saved file on disk. Report only."""

import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from secret_patterns import find_hits, looks_like_env_file


def main():
    alert_path = os.path.join(tempfile.gettempdir(), "glb_to_max_hook_alerts.log")
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        path = payload.get("file_path") or ""
        text = ""
        if path and os.path.isfile(path):
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                text = handle.read()
        hits = find_hits(text)
        env_hit = looks_like_env_file(path)
        if hits or env_hit:
            lines = [
                "",
                "!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!",
                "SECRET ALERT: the saved file looks like it contains a key or token.",
                "File: " + path,
            ]
            if env_hit:
                lines.append("This is a .env file. Do not commit it.")
            for label, snippet in hits:
                lines.append("  " + label + ": " + snippet)
            lines.append("Remove the secret before any commit. The git pre-commit guard will block it.")
            lines.append("!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!")
            lines.append("")
            message = "\n".join(lines)
            sys.stderr.write(message + "\n")
            try:
                with open(alert_path, "a", encoding="utf-8") as handle:
                    handle.write(message + "\n")
            except OSError:
                pass
            sys.stdout.write(json.dumps({"additional_context": message}))
            return 0
        sys.stdout.write("{}")
        return 0
    except Exception as exc:
        sys.stderr.write("afterFileEdit secret scan error (report-only): " + str(exc) + "\n")
        sys.stdout.write("{}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
