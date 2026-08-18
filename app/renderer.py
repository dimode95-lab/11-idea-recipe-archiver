"""레시피 → 마크다운 렌더. 특수문자 이스케이프·링크 소독 포함."""
from __future__ import annotations
import re
from .subparser import Segment
from .urltools import video_url

_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]<>|#])")


def esc(text: str) -> str:
    """본문 텍스트의 마크다운 특수문자 이스케이프 + 개행 무력화."""
    text = str(text).replace("\r", " ").replace("\n", " ")
    return _MD_SPECIAL.sub(r"\\\1", text).strip()


def sanitize_link(url: str) -> str | None:
    """http(s)만 허용, 공백·개행·꺾쇠 포함 시 폐기."""
    if not isinstance(url, str):
        return None
    url = url.strip()
    if not re.match(r"^https?://", url):
        return None
    if re.search(r"[\s<>\"']", url):
        return None
    return url


def fmt_ts(sec: float) -> str:
    m, s = divmod(int(sec), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def safe_filename(name: str, maxlen: int = 80) -> str:
    name = re.sub(r"[\\/:*?\"<>|\x00-\x1f]", "_", str(name)).strip(" .")
    name = re.sub(r"\s+", " ", name)
    return (name[:maxlen] or "untitled").strip()


def render_markdown(meta: dict, recipe: dict | None, segs: list[Segment],
                    fallback_reason: str | None = None) -> str:
    vid = meta["id"]
    title = esc(meta.get("title") or vid)
    channel = esc(meta.get("channel") or "채널 미상")
    upload = meta.get("upload_date") or ""
    upload_fmt = f"{upload[:4]}-{upload[4:6]}-{upload[6:8]}" if len(upload) == 8 else upload
    link = sanitize_link(meta.get("webpage_url") or "") or video_url(vid)
    dur = meta.get("duration")
    dur_s = f" · {fmt_ts(dur)}" if dur else ""
    sub_kind = meta.get("sub_kind", "")

    L: list[str] = []
    dish = esc(recipe["dish"]) if recipe and recipe.get("dish") else title
    L.append(f"# {dish}")
    L.append("")
    L.append(f"> [{title}]({link}) — {channel} · {upload_fmt}{dur_s} · 자막: {esc(sub_kind)}")
    L.append("")
    if recipe:
        if recipe.get("servings"):
            L.append(f"**분량**: {esc(recipe['servings'])}")
            L.append("")
        L.append("## 재료")
        L.append("")
        if recipe["ingredients"]:
            for ing in recipe["ingredients"]:
                amount = f" — {esc(ing['amount'])}" if ing.get("amount") else ""
                L.append(f"- {esc(ing['item'])}{amount}")
        else:
            L.append("- (자막에서 재료를 특정하지 못함)")
        L.append("")
        L.append("## 조리 단계")
        L.append("")
        for i, st in enumerate(recipe["steps"], 1):
            t = st["time_sec"]
            L.append(f"{i}. [[{fmt_ts(t)}]]({video_url(vid, t)}) {esc(st['text'])}")
        L.append("")
        if recipe.get("tips"):
            L.append("## 팁")
            L.append("")
            for tip in recipe["tips"]:
                L.append(f"- {esc(tip)}")
            L.append("")
    else:
        L.append(f"> ⚠️ 레시피 구조화 생략 — {esc(fallback_reason or '사유 미상')}")
        L.append("> 아래 자막 원문을 참고하세요.")
        L.append("")
    L.append("## 자막 원문")
    L.append("")
    L.append("<details><summary>펼치기</summary>")
    L.append("")
    for s in segs:
        L.append(f"- [[{fmt_ts(s.start)}]]({video_url(vid, int(s.start))}) {esc(s.text)}")
    L.append("")
    L.append("</details>")
    L.append("")
    return "\n".join(L)
