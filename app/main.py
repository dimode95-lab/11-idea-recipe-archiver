"""FastAPI 앱: 잡 생성·진행 조회·중단 API + 정적 UI."""
from __future__ import annotations
import os
import threading
import uuid
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from .config import load_config
from .pipeline import Job, run_job
from .structurer import claude_available, resolve_claude
from .urltools import classify_url

app = FastAPI(title="recipe-archiver")
CONFIG = load_config()
JOBS: dict[str, Job] = {}
_STATIC = os.path.join(os.path.dirname(__file__), "..", "static")


def _make_extractor():
    if os.environ.get("RECIPE_ARCHIVER_FAKE") == "1":
        from .fake_data import build_fake_extractor
        return build_fake_extractor()
    from .extractor import YtDlpExtractor
    return YtDlpExtractor(CONFIG["sub_langs"], CONFIG.get("cookies_from_browser"))


class JobRequest(BaseModel):
    url: str


@app.get("/")
def root():
    return FileResponse(os.path.join(_STATIC, "index.html"))


@app.get("/api/status")
def status():
    exe = resolve_claude(CONFIG.get("claude_cmd", "claude"))
    return {"claude_cli": exe is not None, "claude_path": exe,
            "claude_mode": CONFIG["claude_mode"],
            "claude_model": CONFIG.get("claude_model") or "(CLI 기본값)",
            "output_dir": os.path.abspath(CONFIG["output_dir"]),
            "fake": os.environ.get("RECIPE_ARCHIVER_FAKE") == "1"}


@app.post("/api/jobs")
def create_job(req: JobRequest):
    url = (req.url or "").strip()
    kind = classify_url(url)
    if kind == "invalid":
        raise HTTPException(400, "유효한 유튜브 URL이 아닙니다 (영상/재생목록/채널 링크)")
    job = Job(uuid.uuid4().hex[:12], url)
    JOBS[job.id] = job
    t = threading.Thread(target=run_job, args=(job, _make_extractor(), CONFIG), daemon=True)
    t.start()
    return {"job_id": job.id, "kind": kind}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "잡 없음")
    return job.snapshot()


@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "잡 없음")
    job.cancel()
    return {"ok": True}
