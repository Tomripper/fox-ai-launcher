"""Anhänge, die als Pfad kommen: gewählte Dateien und Ordner, ins Fenster gezogene Dateien."""
import base64
import mimetypes
import os
from pathlib import Path

PREVIEW_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp", "image/svg+xml"}
MAX_PREVIEW = 8_000_000


def attach_items(paths) -> list[dict]:
    """Einträge für die Oberfläche; nur der Pfad wandert mit, kopiert wird nichts."""
    out, seen = [], set()
    for p in paths:
        p = os.path.abspath(str(p or "")) if p else ""
        if not p or p in seen or not os.path.exists(p):
            continue
        seen.add(p)
        name = os.path.basename(p) or p
        if os.path.isdir(p):
            out.append({"name": name, "path": p, "dir": True, "mime": "inode/directory", "size": 0})
            continue
        mime = mimetypes.guess_type(p)[0] or "application/octet-stream"
        it = {"name": name, "path": p, "dir": False, "mime": mime, "size": os.path.getsize(p)}
        if mime in PREVIEW_TYPES and it["size"] <= MAX_PREVIEW:
            try:
                it["preview"] = f"data:{mime};base64," + base64.b64encode(Path(p).read_bytes()).decode()
            except OSError:
                pass
        out.append(it)
    return out
