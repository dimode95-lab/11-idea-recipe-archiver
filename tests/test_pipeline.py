import json
import os
from app.archive import ArchiveIndex
from app.fake_data import build_fake_extractor
from app.pipeline import Job, run_job


def _cfg(tmp_path):
    return {"output_dir": str(tmp_path), "claude_mode": "mock", "claude_retries": 0,
            "max_videos_per_channel": 50}

def test_channel_e2e_with_isolation(tmp_path):
    job = Job("j1", "https://www.youtube.com/@cooking")
    run_job(job, build_fake_extractor(), _cfg(tmp_path))
    s = job.snapshot()
    assert s["status"] == "done" and s["total"] == 4 and s["done"] == 4
    by = {r["video_id"]: r for r in s["results"]}
    assert by["aaaaaaaaaaa"]["status"] == "ok" and by["aaaaaaaaaaa"]["structured"] is True
    assert by["ccccccccccc"]["status"] == "skipped" and "자막 없음" in by["ccccccccccc"]["reason"]
    assert by["ddddddddddd"]["status"] == "failed"          # 한 영상 실패가 전체를 막지 않음
    md_path = os.path.join(str(tmp_path), by["aaaaaaaaaaa"]["path"])
    md = open(md_path, encoding="utf-8").read()
    assert "## 재료" in md and "?t=" in md and "<details>" in md
    assert "\\*중요\\*" in md and "\\[팁\\]" in md            # 원문 이스케이프

def test_incremental_skip_on_rerun(tmp_path):
    cfg = _cfg(tmp_path)
    run_job(Job("j1", "https://www.youtube.com/@cooking"), build_fake_extractor(), cfg)
    job2 = Job("j2", "https://www.youtube.com/@cooking")
    run_job(job2, build_fake_extractor(), cfg)
    ok2 = [r for r in job2.snapshot()["results"] if r["status"] == "ok"]
    skipped_dup = [r for r in job2.snapshot()["results"] if r.get("reason") == "이미 아카이브됨"]
    assert not ok2 and len(skipped_dup) == 2               # 성공했던 2개만 증분 스킵

def test_invalid_url_job_error(tmp_path):
    job = Job("j1", "https://vimeo.com/1")
    run_job(job, build_fake_extractor(), _cfg(tmp_path))
    s = job.snapshot()
    assert s["status"] == "error" and "유효한 유튜브 URL" in s["error"]

def test_single_video_url(tmp_path):
    job = Job("j1", "https://youtu.be/aaaaaaaaaaa")
    run_job(job, build_fake_extractor(), _cfg(tmp_path))
    s = job.snapshot()
    assert s["total"] == 1 and s["results"][0]["status"] == "ok"

def test_max_videos_limit(tmp_path):
    cfg = _cfg(tmp_path); cfg["max_videos_per_channel"] = 2
    job = Job("j1", "https://www.youtube.com/@cooking")
    run_job(job, build_fake_extractor(), cfg)
    assert job.snapshot()["total"] == 2

def test_cancel_before_start(tmp_path):
    job = Job("j1", "https://www.youtube.com/@cooking")
    job.cancel()
    run_job(job, build_fake_extractor(), _cfg(tmp_path))
    assert job.snapshot()["status"] == "cancelled"

def test_archive_index_corrupt_file(tmp_path):
    p = tmp_path / ".archive_index.json"
    p.write_text("{깨진 json", encoding="utf-8")
    idx = ArchiveIndex(str(p))                              # 크래시 없이 초기화
    assert not idx.has("x")
    idx.add("v1", {"title": "t"})
    assert json.load(open(p, encoding="utf-8"))["videos"]["v1"]["title"] == "t"

# --- 병렬 처리 ---

def test_concurrent_matches_sequential(tmp_path):
    """concurrency>1 이어도 결과 구성은 순차와 동일(순서만 완료순)."""
    seq_dir, par_dir = tmp_path / "seq", tmp_path / "par"
    cfg_seq = _cfg(seq_dir); cfg_seq["concurrency"] = 1
    cfg_par = _cfg(par_dir); cfg_par["concurrency"] = 4
    j1, j2 = Job("j1", "https://www.youtube.com/@cooking"), Job("j2", "https://www.youtube.com/@cooking")
    run_job(j1, build_fake_extractor(), cfg_seq)
    run_job(j2, build_fake_extractor(), cfg_par)
    s1, s2 = j1.snapshot(), j2.snapshot()
    assert s2["status"] == "done" and s2["done"] == s1["done"]
    norm = lambda s: sorted((r["video_id"], r["status"]) for r in s["results"])
    assert norm(s2) == norm(s1)


def test_concurrent_no_duplicate_processing(tmp_path):
    """같은 영상이 목록에 중복돼도 한 번만 아카이브된다(선점)."""
    from app.fake_data import build_fake_extractor as build
    ex = build()
    ex.listing = ex.listing + ex.listing          # 목록 중복
    cfg = _cfg(tmp_path); cfg["concurrency"] = 4
    job = Job("j1", "https://www.youtube.com/@cooking")
    run_job(job, ex, cfg)
    results = job.snapshot()["results"]
    ok = [r for r in results if r["status"] == "ok"]
    assert len(ok) == len({r["video_id"] for r in ok})   # 중복 저장 없음
    dup = [r for r in results if r.get("reason") == "이미 아카이브됨"]
    assert dup                                            # 중복분은 스킵 처리


def test_failed_video_retried_on_rerun(tmp_path):
    """실패한 영상은 인덱스에 남지 않아 재실행 시 다시 시도된다."""
    cfg = _cfg(tmp_path); cfg["concurrency"] = 4
    run_job(Job("j1", "https://www.youtube.com/@cooking"), build_fake_extractor(), cfg)
    idx = ArchiveIndex(os.path.join(str(tmp_path), ".archive_index.json"))
    assert not idx.has("ddddddddddd")      # 실패분
    assert not idx.has("ccccccccccc")      # 자막 없음
    assert idx.has("aaaaaaaaaaa")          # 성공분만 기록


def test_pending_marker_never_persisted(tmp_path):
    p = tmp_path / ".archive_index.json"
    idx = ArchiveIndex(str(p))
    assert idx.claim("v1") and not idx.claim("v1")
    idx.add("v2", {"title": "t"})          # 저장 트리거 — v1은 아직 pending
    saved = json.load(open(p, encoding="utf-8"))["videos"]
    assert "v2" in saved and "v1" not in saved


def test_claude_off_writes_plain_md(tmp_path):
    cfg = _cfg(tmp_path); cfg["claude_mode"] = "off"
    job = Job("j1", "https://youtu.be/aaaaaaaaaaa")
    run_job(job, build_fake_extractor(), cfg)
    r = job.snapshot()["results"][0]
    assert r["status"] == "ok" and r["structured"] is False
    md = open(os.path.join(str(tmp_path), r["path"]), encoding="utf-8").read()
    assert "구조화 생략" in md and "## 자막 원문" in md
