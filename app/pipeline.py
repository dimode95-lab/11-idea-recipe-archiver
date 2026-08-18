"""잡 실행 파이프라인: 목록 확장 → 영상별 (추출→구조화→렌더→저장), 실패 격리·증분·중단·병렬."""
from __future__ import annotations
import os
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from .archive import ArchiveIndex
from .extractor import ExtractError, NoSubtitles
from .renderer import render_markdown, safe_filename
from .structurer import structure
from .subparser import to_transcript


class Job:
    def __init__(self, job_id: str, url: str):
        self.id = job_id
        self.url = url
        self.status = "pending"  # pending|running|done|error|cancelled
        self.error: str | None = None
        self.total = 0
        self.done = 0
        self.current: str | None = None
        self.results: list[dict] = []
        self._cancel = threading.Event()
        self._lock = threading.Lock()

    def cancel(self):
        self._cancel.set()

    def snapshot(self) -> dict:
        with self._lock:
            return {"id": self.id, "url": self.url, "status": self.status, "error": self.error,
                    "total": self.total, "done": self.done, "current": self.current,
                    "results": list(self.results)}


def _process_video(v: dict, extractor, index: ArchiveIndex, out_dir: str,
                   mode: str, retries: int, claude_cmd: str, claude_model: str | None) -> dict:
    """영상 1개 처리 — 예외를 삼켜 결과 entry로 변환한다(스레드에서 호출)."""
    vid = v["id"]
    entry = {"video_id": vid, "title": v.get("title") or vid}
    claimed = False
    try:
        if not index.claim(vid):
            entry.update(status="skipped", reason="이미 아카이브됨")
            return entry
        claimed = True
        meta, segs = extractor.fetch(vid)
        entry["title"] = meta.get("title") or vid
        recipe, fb = structure(to_transcript(segs), meta.get("title") or vid,
                               mode=mode, retries=retries, cmd=claude_cmd,
                               model=claude_model)
        md = render_markdown(meta, recipe, segs, fallback_reason=fb)
        ch_dir = os.path.join(out_dir, safe_filename(meta.get("channel") or "misc"))
        os.makedirs(ch_dir, exist_ok=True)
        fname = safe_filename(f"{meta.get('upload_date') or 'nodate'}_{meta.get('title') or vid}") + ".md"
        path = os.path.join(ch_dir, fname)
        with open(path, "w", encoding="utf-8") as f:
            f.write(md)
        index.add(vid, {"title": entry["title"], "path": os.path.relpath(path, out_dir)})
        entry.update(status="ok", path=os.path.relpath(path, out_dir),
                     structured=recipe is not None,
                     **({"reason": fb} if fb else {}))
        return entry
    except NoSubtitles as e:
        entry.update(status="skipped", reason=f"자막 없음 — 스킵 ({e})")
    except ExtractError as e:
        entry.update(status="failed", reason=str(e))
    except Exception as e:  # noqa: BLE001 — 영상 하나의 실패가 전체를 죽이지 않게
        entry.update(status="failed", reason=f"오류: {e}")
        traceback.print_exc()
    if claimed:
        index.release(vid)  # 실패분은 선점 해제 — 재실행 시 다시 시도
    return entry


def run_job(job: Job, extractor, config: dict):
    out_dir = config["output_dir"]
    index = ArchiveIndex(os.path.join(out_dir, ".archive_index.json"))
    mode = config.get("claude_mode", "cli")
    retries = int(config.get("claude_retries", 1))
    claude_cmd = config.get("claude_cmd", "claude")
    claude_model = config.get("claude_model")
    max_videos = config.get("max_videos_per_channel")
    workers = max(1, int(config.get("concurrency") or 1))
    job.status = "running"
    try:
        videos = extractor.expand(job.url, max_videos=max_videos)
    except ExtractError as e:
        job.status, job.error = "error", str(e)
        return
    except Exception as e:  # noqa: BLE001 — 잡 크래시 금지
        job.status, job.error = "error", f"예상치 못한 오류: {e}"
        traceback.print_exc()
        return
    with job._lock:
        job.total = len(videos)

    def work(v: dict) -> dict | None:
        if job._cancel.is_set():
            return None  # 중단 후 남은 작업은 처리하지 않는다
        with job._lock:
            job.current = v.get("title") or v["id"]
        return _process_video(v, extractor, index, out_dir, mode, retries,
                              claude_cmd, claude_model)

    skipped_by_cancel = False
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, v) for v in videos]
        try:
            for fut in as_completed(futures):
                entry = fut.result()
                if entry is None:
                    skipped_by_cancel = True
                    continue
                with job._lock:
                    job.results.append(entry)
                    job.done += 1
        finally:
            if job._cancel.is_set():
                for f in futures:
                    f.cancel()
    with job._lock:
        job.current = None
        job.status = "cancelled" if (skipped_by_cancel or job._cancel.is_set()) else "done"
