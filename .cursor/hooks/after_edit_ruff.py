"""afterFileEdit: ruff lint/format check. Report only; never rewrite files."""

import json
import os
import subprocess
import sys


def main():
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        path = payload.get("file_path") or ""
        if not path.endswith(".py") or not os.path.isfile(path):
            sys.stdout.write("{}")
            return 0
        reports = []
        for args in (
            [sys.executable, "-m", "ruff", "check", path],
            [sys.executable, "-m", "ruff", "format", "--check", path],
        ):
            result = subprocess.run(args, capture_output=True, text=True)
            output = (result.stdout or "") + (result.stderr or "")
            if output.strip():
                reports.append(output.strip())
        if reports:
            message = "ruff report-only for " + path + ":\n" + "\n".join(reports)
            sys.stderr.write(message + "\n")
            sys.stdout.write(json.dumps({"additional_context": message}))
            return 0
        sys.stdout.write("{}")
        return 0
    except Exception as exc:
        sys.stderr.write("ruff report-only hook error: " + str(exc) + "\n")
        sys.stdout.write("{}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
