"""preToolUse secret guard. Fail-open: scan errors allow the tool."""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from secret_patterns import find_hits, looks_like_env_file


def main():
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        blob = json.dumps(payload.get("tool_input") or {}, ensure_ascii=False)
        tool = str(payload.get("tool_name") or "")
        hits = find_hits(blob)
        env_hit = False
        if isinstance(payload.get("tool_input"), dict):
            path = str(
                payload["tool_input"].get("path")
                or payload["tool_input"].get("file_path")
                or payload["tool_input"].get("target_file")
                or ""
            )
            env_hit = looks_like_env_file(path)
        if hits or env_hit:
            sys.stderr.write(
                "SECRET GUARD (fail-open): possible key, token, or .env in "
                + tool
                + " input. The edit is still allowed; afterFileEdit will scan the saved file.\n"
            )
            for label, snippet in hits:
                sys.stderr.write("  " + label + ": " + snippet + "\n")
        sys.stdout.write(json.dumps({"permission": "allow"}))
        return 0
    except Exception as exc:
        sys.stderr.write("SECRET GUARD fail-open: " + str(exc) + "\n")
        sys.stdout.write(json.dumps({"permission": "allow"}))
        return 0


if __name__ == "__main__":
    sys.exit(main())
