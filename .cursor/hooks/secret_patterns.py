"""Shared patterns for keys, tokens, and secret files."""

import re

PATTERNS = (
    ("xai key", re.compile(r"xai-[A-Za-z0-9_-]{8,}")),
    ("openai-style key", re.compile(r"sk-[A-Za-z0-9]{16,}")),
    ("github token", re.compile(r"ghp_[A-Za-z0-9]{20,}")),
    ("github oauth", re.compile(r"gho_[A-Za-z0-9]{20,}")),
    ("aws access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY")),
    ("bearer token", re.compile(r"(?i)bearer\s+[A-Za-z0-9\-._~+/]{16,}=*")),
    ("assigned secret", re.compile(r"(?i)(?:api[_-]?key|secret[_-]?key|access[_-]?token|auth[_-]?token)\s*[:=]\s*['\"][^'\"]{8,}['\"]")),
)


def find_hits(text):
    hits = []
    if not text:
        return hits
    for label, pattern in PATTERNS:
        for match in pattern.finditer(text):
            snippet = match.group(0)
            if len(snippet) > 48:
                snippet = snippet[:48] + "..."
            hits.append((label, snippet))
    return hits


def looks_like_env_file(path):
    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return name == ".env" or name.startswith(".env.")
