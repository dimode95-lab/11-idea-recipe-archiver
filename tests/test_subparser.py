import os
from app.subparser import parse_subtitle, parse_vtt, to_transcript

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def _read(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read()

def test_manual_vtt_multiline_and_ts():
    segs = parse_vtt(_read("manual_ko.vtt"))
    assert len(segs) == 3
    assert segs[0].start == 1.2
    assert segs[0].text == "안녕하세요 오늘은 김치찌개를 끓여볼게요"  # 여러 줄 병합
    assert segs[2].start == 62.5

def test_auto_vtt_dedupe_and_tag_strip():
    segs = parse_vtt(_read("auto_ko.vtt"))
    texts = [s.text for s in segs]
    assert texts == ["안녕하세요 오늘은", "계란 4개를 풀어요"]  # 롤링 중복 제거 + 태그 제거

def test_json3_parse():
    segs = parse_subtitle(_read("sub.json3"), "json3")
    assert [s.text for s in segs] == ["안녕하세요 오늘은 요리해요", "물 500ml를 붓습니다"]
    assert segs[0].start == 1.2

def test_format_autodetect_and_transcript():
    segs = parse_subtitle(_read("sub.json3"))  # 힌트 없이 json 감지
    tr = to_transcript(segs)
    assert tr.splitlines()[0].startswith("[00:01] ")
