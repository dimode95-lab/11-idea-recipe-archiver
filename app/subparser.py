"""yt-dlp 자막 포맷(VTT / json3) → (초, 텍스트) 세그먼트 파싱."""
from __future__ import annotations
import json
import re
from dataclasses import dataclass


@dataclass
class Segment:
    start: float  # 초
    text: str


_TS = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[.,](\d{3})")
_INLINE_TAG = re.compile(r"<[^>]+>")  # <c>, <00:00:01.319>, <i> 등


def _ts_to_sec(m: re.Match) -> float:
    h, mi, s, ms = (int(g) for g in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000.0


def parse_vtt(content: str) -> list[Segment]:
    segs: list[Segment] = []
    cur_start: float | None = None
    cur_lines: list[str] = []

    def flush():
        nonlocal cur_start, cur_lines
        if cur_start is not None:
            text = " ".join(l for l in (x.strip() for x in cur_lines) if l)
            text = _INLINE_TAG.sub("", text).strip()
            if text:
                segs.append(Segment(cur_start, text))
        cur_start, cur_lines = None, []

    for raw in content.splitlines():
        line = raw.strip("\ufeff")
        if "-->" in line:
            flush()
            m = _TS.search(line)
            cur_start = _ts_to_sec(m) if m else None
            cur_lines = []
        elif line.strip() == "" :
            flush()
        elif line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE", "STYLE")):
            continue
        elif line.strip().isdigit() and cur_start is None:
            continue  # cue 번호
        elif cur_start is not None:
            cur_lines.append(line)
    flush()
    return dedupe(segs)


def parse_json3(content: str) -> list[Segment]:
    data = json.loads(content)
    segs: list[Segment] = []
    for ev in data.get("events", []):
        if "segs" not in ev:
            continue
        text = "".join(s.get("utf8", "") for s in ev["segs"]).replace("\n", " ").strip()
        if text:
            segs.append(Segment(ev.get("tStartMs", 0) / 1000.0, text))
    return dedupe(segs)


def dedupe(segs: list[Segment]) -> list[Segment]:
    """자동 자막 롤링 반복 제거: 직전 텍스트와 동일하거나 직전이 현재로 끝나는 중복 제거."""
    out: list[Segment] = []
    for s in segs:
        if out:
            prev = out[-1].text
            if s.text == prev:
                continue
            if prev.endswith(s.text) and len(prev) > len(s.text):
                continue
            if s.text.startswith(prev) and s.start - out[-1].start < 8:
                out[-1] = Segment(out[-1].start, s.text)
                continue
        out.append(s)
    return out


def parse_subtitle(content: str, ext_hint: str = "") -> list[Segment]:
    stripped = content.lstrip("\ufeff \n\r\t")
    if ext_hint == "json3" or stripped.startswith("{"):
        return parse_json3(content)
    return parse_vtt(content)


def to_transcript(segs: list[Segment]) -> str:
    """구조화 입력용 [mm:ss] 텍스트."""
    lines = []
    for s in segs:
        m, sec = divmod(int(s.start), 60)
        h, m = divmod(m, 60)
        ts = f"{h}:{m:02d}:{sec:02d}" if h else f"{m:02d}:{sec:02d}"
        lines.append(f"[{ts}] {s.text}")
    return "\n".join(lines)
