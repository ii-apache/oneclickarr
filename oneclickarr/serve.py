"""What both web pages send: files that are packed when the image is built, and answers that are packed on the way.

A browser keeps the files and only asks whether they changed, so opening the page again costs next to nothing.
"""
import gzip
import json
import mimetypes
import os
import re

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
PACK = (".js", ".css", ".html", ".svg", ".json", ".webmanifest")  # pictures and fonts are packed already
LEAST = 1400  # anything smaller fits in one packet as it is


def takes_gzip(headers):
    return any(p.strip().split(";")[0] == "gzip" and "q=0" not in p.replace("q=0.", "") for p in headers.get("Accept-Encoding", "").lower().split(","))


def packed(body, headers):
    """(what to send, more headers) for an answer that was just made."""
    if len(body) < LEAST or not takes_gzip(headers):
        return body, []
    return gzip.compress(body, 4, mtime=0), [("Content-Encoding", "gzip"), ("Vary", "Accept-Encoding")]


def file(name, headers):
    """(status, body, kind, more headers) for one of our own files."""
    path = os.path.join(STATIC, name)
    about = os.stat(path)
    tag = f'W/"{about.st_mtime_ns:x}-{about.st_size:x}"'
    kind = "application/manifest+json" if name.endswith(".webmanifest") else mimetypes.guess_type(name)[0] or "application/octet-stream"
    more = [("ETag", tag), ("Vary", "Accept-Encoding"), ("Cache-Control", "max-age=604800" if name.endswith(".woff2") else "no-cache")]
    if tag in headers.get("If-None-Match", ""):
        return 304, b"", kind, more
    if takes_gzip(headers) and os.path.exists(f"{path}.gz"):
        path, more = f"{path}.gz", [*more, ("Content-Encoding", "gzip")]
    with open(path, "rb") as f:
        return 200, f.read(), kind + ("; charset=utf-8" if kind.startswith("text/") else ""), more


def front(name, headers, rules, spot):
    """The page itself. It tries whether this device accepts the https of this server, so it may ask the addresses in this file of the helper, and no others."""
    try:
        with open(os.path.join(spot, "safe"), encoding="ascii") as f:
            names = [f"{kind}://{n}" for n in f.read().split() if re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)+", n) for kind in ("https", "http")]
    except (OSError, ValueError):
        names = []
    status, body, kind, more = file(name, {"Accept-Encoding": headers.get("Accept-Encoding", "")})  # always whole, because the rules can change while the file stays the same
    return status, body, kind, [*((k, v) for k, v in more if k != "ETag"), ("Content-Security-Policy", rules.replace("connect-src 'self'", " ".join(["connect-src 'self'", *names])))]


def build():
    """Runs once, while the image is made."""
    from . import catalog
    with open(os.path.join(STATIC, "catalog.json"), "w", encoding="utf-8") as f:
        json.dump({"ok": True, **catalog.everything()}, f, ensure_ascii=False, separators=(",", ":"))
    for name in os.listdir(STATIC):
        if name.endswith(PACK):
            with open(os.path.join(STATIC, name), "rb") as f:
                body = gzip.compress(f.read(), 9, mtime=0)
            with open(os.path.join(STATIC, f"{name}.gz"), "wb") as f:
                f.write(body)


if __name__ == "__main__":
    build()
