"""yt-dlp 기반 목록 확장·자막/메타 추출. 검수용 FakeExtractor 포함."""
from __future__ import annotations
import time
import urllib.error
import urllib.request
from .subparser import Segment, parse_subtitle
from .urltools import classify_url, extract_video_id

SUB_RETRIES = 3        # 429/일시적 오류 재시도 횟수
SUB_BACKOFF = 2.0      # 초 — 재시도마다 2배(2, 4, 8)


class ExtractError(Exception):
    pass


class NoSubtitles(ExtractError):
    pass


def _looks_blocked(msg: str) -> bool:
    m = msg.lower()
    return "sign in to confirm" in m or "not a bot" in m or "429" in m


BLOCK_HINT = ("유튜브가 봇 감지로 요청을 차단했습니다. config.yaml의 "
              "cookies_from_browser에 사용 중인 브라우저(chrome/edge/firefox)를 지정하고 재시도하세요.")


class YtDlpExtractor:
    def __init__(self, sub_langs: list[str], cookies_from_browser: str | None = None):
        self.sub_langs = sub_langs
        self.cookies = cookies_from_browser

    def _opts(self, **extra):
        opts = {"quiet": True, "no_warnings": True, "skip_download": True,
                "extract_flat": False, "socket_timeout": 30}
        if self.cookies:
            opts["cookiesfrombrowser"] = (self.cookies,)
        opts.update(extra)
        return opts

    def expand(self, url: str, max_videos: int | None = None) -> list[dict]:
        """URL → [{'id','title'}] 목록. 영상이면 1개."""
        import yt_dlp
        kind = classify_url(url)
        if kind == "invalid":
            raise ExtractError("유효한 유튜브 URL이 아닙니다 (영상/재생목록/채널 링크를 입력하세요)")
        if kind == "video":
            vid = extract_video_id(url)
            return [{"id": vid, "title": None}]
        try:
            with yt_dlp.YoutubeDL(self._opts(extract_flat="in_playlist")) as ydl:
                info = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError as e:
            msg = str(e)
            raise ExtractError(BLOCK_HINT if _looks_blocked(msg) else f"목록 확장 실패: {msg[:200]}") from e
        entries = []
        for e in (info or {}).get("entries") or []:
            if not e:
                continue
            if e.get("entries"):  # 채널 탭 하위 목록
                entries.extend(x for x in e["entries"] if x)
            else:
                entries.append(e)
        out = [{"id": e.get("id"), "title": e.get("title")} for e in entries if e.get("id")]
        if max_videos:
            out = out[:max_videos]
        if not out:
            raise ExtractError("목록에서 영상을 찾지 못했습니다")
        return out

    def fetch(self, video_id: str) -> tuple[dict, list[Segment]]:
        """메타 + 자막 세그먼트. 수동 자막 > 자동 자막, 언어 우선순위 적용."""
        import yt_dlp
        url = f"https://www.youtube.com/watch?v={video_id}"
        try:
            with yt_dlp.YoutubeDL(self._opts(writesubtitles=True, writeautomaticsub=True)) as ydl:
                info = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError as e:
            msg = str(e)
            raise ExtractError(BLOCK_HINT if _looks_blocked(msg) else f"영상 정보 실패: {msg[:200]}") from e
        meta = {"id": video_id, "title": info.get("title"), "channel": info.get("channel") or info.get("uploader"),
                "upload_date": info.get("upload_date"), "duration": info.get("duration"),
                "webpage_url": info.get("webpage_url") or url}
        track, kind = self._pick_track(info.get("subtitles") or {}, info.get("automatic_captions") or {})
        if not track:
            raise NoSubtitles("자막 없음")
        content, ext = self._download_track(track)
        meta["sub_kind"] = kind
        segs = parse_subtitle(content, ext)
        if not segs:
            raise NoSubtitles("자막 파싱 결과 비어 있음")
        return meta, segs

    def _pick_track(self, manual: dict, auto: dict):
        for source, kind in ((manual, "수동"), (auto, "자동 생성")):
            for lang in self.sub_langs:
                for key, tracks in source.items():
                    if key == lang or key.startswith(lang + "-"):
                        if tracks:
                            return tracks, f"{kind}({key})"
        return None, None

    def _download_track(self, tracks: list[dict]) -> tuple[str, str]:
        pref = {"json3": 0, "vtt": 1}
        tracks = sorted(tracks, key=lambda t: pref.get(t.get("ext"), 9))
        last_err = None
        throttled = False
        for t in tracks[:2]:
            for attempt in range(SUB_RETRIES):
                try:
                    req = urllib.request.Request(t["url"], headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=30) as r:
                        return r.read().decode("utf-8", "replace"), t.get("ext", "")
                except urllib.error.HTTPError as e:
                    last_err = e
                    # 429는 동시 요청 과다 — 물러섰다 재시도. 그 외 4xx는 재시도 무의미.
                    if e.code not in (429, 503) or attempt == SUB_RETRIES - 1:
                        throttled = throttled or e.code == 429
                        break
                    throttled = True
                    time.sleep(SUB_BACKOFF * (2 ** attempt))
                except OSError as e:
                    last_err = e
                    break
        hint = " — concurrency를 낮추거나 cookies_from_browser를 지정하세요" if throttled else ""
        raise ExtractError(f"자막 다운로드 실패: {last_err}{hint}")


class FakeExtractor:
    """샌드박스 검수·드라이런용: 픽스처 기반, 실 네트워크 없음."""
    def __init__(self, fixtures: dict[str, tuple[dict, list[Segment]]], listing: list[dict]):
        self.fixtures = fixtures
        self.listing = listing

    def expand(self, url: str, max_videos: int | None = None) -> list[dict]:
        kind = classify_url(url)
        if kind == "invalid":
            raise ExtractError("유효한 유튜브 URL이 아닙니다 (영상/재생목록/채널 링크를 입력하세요)")
        if kind == "video":
            return [{"id": extract_video_id(url), "title": None}]
        out = self.listing[:max_videos] if max_videos else list(self.listing)
        return out

    def fetch(self, video_id: str):
        if video_id not in self.fixtures:
            raise ExtractError("픽스처 없음(가짜 네트워크 오류)")
        meta, segs = self.fixtures[video_id]
        if segs is None:
            raise NoSubtitles("자막 없음")
        return meta, segs
