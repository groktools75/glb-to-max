"""Fail-closed git pre-commit guard: block keys, tokens, and .env files."""

import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from secret_patterns import find_hits, looks_like_env_file


def main():
    try:
        listed = subprocess.check_output(
            ["git", "diff", "--cached", "--name-only", "-z"],
            stderr=subprocess.STDOUT,
        )
    except Exception as exc:
        sys.stderr.write("PRE-COMMIT GUARD failed closed: could not list staged files. " + str(exc) + "\n")
        return 1
    names = [item.decode("utf-8", "replace") for item in listed.split(b"\0") if item]
    blocked = []
    for name in names:
        if looks_like_env_file(name):
            blocked.append(name + ": .env files must not be committed")
            continue
        try:
            blob = subprocess.check_output(["git", "show", ":" + name], stderr=subprocess.STDOUT)
        except Exception as exc:
            blocked.append(name + ": could not read staged content (" + str(exc) + ")")
            continue
        if b"\0" in blob[:1024]:
            continue
        text = blob.decode("utf-8", "replace")
        hits = find_hits(text)
        for label, snippet in hits:
            blocked.append(name + ": " + label + " (" + snippet + ")")
    if blocked:
        sys.stderr.write("PRE-COMMIT BLOCKED. Keys, tokens, or .env files are not allowed:\n")
        for line in blocked:
            sys.stderr.write("  " + line + "\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
