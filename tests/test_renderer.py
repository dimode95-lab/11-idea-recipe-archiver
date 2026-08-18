from app.renderer import esc, fmt_ts, render_markdown, safe_filename, sanitize_link
from app.subparser import Segment

META = {"id": "aaaaaaaaaaa", "title": "김치찌개 [최고] *레시피*", "channel": "채널/이름",
        "upload_date": "20260101", "duration": 3725,
        "webpage_url": "https://www.youtube.com/watch?v=aaaaaaaaaaa", "sub_kind": "수동(ko)"}
SEGS = [Segment(1.2, "안녕 <b>하세요</b> #제목 아님"), Segment(75.0, "물 | 500ml")]
RECIPE = {"dish": "김치*찌개", "servings": "2인분",
          "ingredients": [{"item": "김치", "amount": "1/2포기"}, {"item": "돼지고기", "amount": ""}],
          "steps": [{"time_sec": 15, "text": "고기를 [볶는다]"}, {"time_sec": 3725, "text": "끓인다"}],
          "tips": ["약불 유지"]}


def test_escape_specials_and_newlines():
    assert esc("a*b_c[d]#|e") == "a\\*b\\_c\\[d\\]\\#\\|e"
    assert "\n" not in esc("줄1\n줄2")

def test_sanitize_link():
    assert sanitize_link("https://ok.com/a?b=1") == "https://ok.com/a?b=1"
    assert sanitize_link("javascript:alert(1)") is None
    assert sanitize_link("https://bad.com/a b") is None
    assert sanitize_link("https://bad.com/<x>") is None

def test_fmt_ts_hours():
    assert fmt_ts(62) == "01:02"
    assert fmt_ts(3725) == "1:02:05"

def test_render_structured_md():
    md = render_markdown(META, RECIPE, SEGS)
    assert md.startswith("# 김치\\*찌개")
    assert "## 재료" in md and "- 김치 — 1/2포기" in md
    assert "[[00:15]](https://youtu.be/aaaaaaaaaaa?t=15)" in md      # 단계 타임스탬프 링크
    assert "[[1:02:05]](https://youtu.be/aaaaaaaaaaa?t=3725)" in md  # 1시간 이상
    assert "<details><summary>펼치기</summary>" in md                 # 원문 접기
    assert "\\#제목 아님" in md and "\\<b\\>" in md                    # 원문 이스케이프
    assert "물 \\| 500ml" in md

def test_render_fallback_md():
    md = render_markdown(META, None, SEGS, fallback_reason="claude CLI 없음")
    assert "구조화 생략" in md and "claude CLI 없음" in md
    assert "## 자막 원문" in md and "## 조리 단계" not in md

def test_bad_webpage_url_replaced():
    meta = dict(META, webpage_url="javascript:evil()")
    md = render_markdown(meta, None, SEGS, fallback_reason="x")
    assert "javascript:" not in md
    assert "https://youtu.be/aaaaaaaaaaa" in md

def test_safe_filename():
    assert "/" not in safe_filename('a/b:c*d?"<>|')
    assert safe_filename("   ") == "untitled"
    assert len(safe_filename("가" * 200)) <= 80
