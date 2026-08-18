"""자막 다운로드 재시도 — 병렬 실행 시 유튜브 429 대응 회귀."""
import urllib.error
import pytest
from app import extractor
from app.extractor import ExtractError, YtDlpExtractor


class _Resp:
    def __init__(self, body): self.body = body
    def read(self): return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _http_error(code):
    return urllib.error.HTTPError("http://x", code, "err", {}, None)


@pytest.fixture
def no_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(extractor.time, "sleep", lambda s: slept.append(s))
    return slept


def test_429_retries_then_succeeds(monkeypatch, no_sleep):
    calls = {"n": 0}

    def urlopen(req, timeout=30):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise _http_error(429)
        return _Resp(b"WEBVTT\n\n")
    monkeypatch.setattr(extractor.urllib.request, "urlopen", urlopen)
    ex = YtDlpExtractor(["ko"])
    content, ext = ex._download_track([{"url": "http://x", "ext": "vtt"}])
    assert content.startswith("WEBVTT") and calls["n"] == 3
    assert no_sleep == [2.0, 4.0]           # 지수 백오프


def test_429_exhausted_gives_actionable_hint(monkeypatch, no_sleep):
    monkeypatch.setattr(extractor.urllib.request, "urlopen",
                        lambda req, timeout=30: (_ for _ in ()).throw(_http_error(429)))
    ex = YtDlpExtractor(["ko"])
    with pytest.raises(ExtractError) as e:
        ex._download_track([{"url": "http://x", "ext": "vtt"}])
    assert "concurrency" in str(e.value)


def test_404_not_retried(monkeypatch, no_sleep):
    calls = {"n": 0}

    def urlopen(req, timeout=30):
        calls["n"] += 1
        raise _http_error(404)
    monkeypatch.setattr(extractor.urllib.request, "urlopen", urlopen)
    ex = YtDlpExtractor(["ko"])
    with pytest.raises(ExtractError):
        ex._download_track([{"url": "http://x", "ext": "vtt"}])
    assert calls["n"] == 1 and not no_sleep   # 재시도 없음
