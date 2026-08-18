"""유튜브 URL 판별·정규화."""
from __future__ import annotations
import re
from urllib.parse import urlparse, parse_qs

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def classify_url(url: str) -> str:
    """'video' | 'playlist' | 'channel' | 'invalid'"""
    if not isinstance(url, str) or not url.strip():
        return "invalid"
    url = url.strip()
    if not re.match(r"^https?://", url):
        url = "https://" + url
    try:
        p = urlparse(url)
    except ValueError:
        return "invalid"
    host = (p.netloc or "").lower().removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        vid = p.path.strip("/").split("/")[0]
        return "video" if VIDEO_ID_RE.match(vid or "") else "invalid"
    if host not in ("youtube.com", "music.youtube.com"):
        return "invalid"
    path = p.path or "/"
    qs = parse_qs(p.query or "")
    if path == "/watch":
        if "list" in qs and "v" not in qs:
            return "playlist"
        vid = (qs.get("v") or [""])[0]
        return "video" if VIDEO_ID_RE.match(vid) else "invalid"
    if path.startswith("/shorts/") or path.startswith("/live/"):
        vid = path.split("/")[2] if len(path.split("/")) > 2 else ""
        return "video" if VIDEO_ID_RE.match(vid) else "invalid"
    if path == "/playlist":
        return "playlist" if qs.get("list") else "invalid"
    if path.startswith("/@") or path.startswith("/channel/") or path.startswith("/c/") or path.startswith("/user/"):
        return "channel"
    return "invalid"


def extract_video_id(url: str) -> str | None:
    if VIDEO_ID_RE.match(url or ""):
        return url
    u = url.strip()
    if not re.match(r"^https?://", u):
        u = "https://" + u
    p = urlparse(u)
    host = (p.netloc or "").lower().removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        vid = p.path.strip("/").split("/")[0]
        return vid if VIDEO_ID_RE.match(vid or "") else None
    qs = parse_qs(p.query or "")
    if qs.get("v") and VIDEO_ID_RE.match(qs["v"][0]):
        return qs["v"][0]
    parts = p.path.split("/")
    if len(parts) > 2 and parts[1] in ("shorts", "live") and VIDEO_ID_RE.match(parts[2]):
        return parts[2]
    return None


def video_url(video_id: str, t: int | None = None) -> str:
    base = f"https://youtu.be/{video_id}"
    return f"{base}?t={int(t)}" if t is not None else base
