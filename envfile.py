"""Tiny .env loader (no dependency). Real environment variables win over the file.

Looked up in this folder, then its parent. Lines are KEY=VALUE; '#' starts a comment.
"""
import os

_HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    for d in (_HERE, os.path.dirname(_HERE)):
        path = os.path.join(d, ".env")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8-sig") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.split(" #")[0].strip().strip("'\""))


def get(name, default, cast=str):
    v = os.environ.get(name)
    if v is None or v == "":
        return default
    if cast is bool:
        return v.strip().lower() in ("1", "true", "yes", "on")
    try:
        return cast(v)
    except ValueError:
        return default
