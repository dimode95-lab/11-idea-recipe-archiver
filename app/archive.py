"""아카이브 인덱스 — 처리 완료 video id 기록으로 재실행 시 스킵(증분)."""
from __future__ import annotations
import json
import os
import tempfile
import threading


class ArchiveIndex:
    """병렬 잡에서 여러 스레드가 공유한다 — has/add는 락으로 보호."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()
        self._data: dict = {"videos": {}}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    d = json.load(f)
                if isinstance(d, dict) and isinstance(d.get("videos"), dict):
                    # pending은 미완료 표시 — 이전 실행이 죽어 남았다면 다시 처리한다
                    d["videos"] = {k: v for k, v in d["videos"].items()
                                   if not (isinstance(v, dict) and v.get("pending"))}
                    self._data = d
            except (json.JSONDecodeError, OSError):
                pass  # 손상 파일은 새로 시작(크래시 금지)

    def has(self, video_id: str) -> bool:
        with self._lock:
            return video_id in self._data["videos"]

    def claim(self, video_id: str) -> bool:
        """미처리 영상을 선점한다. 이미 있으면 False — 병렬 중복 처리 방지."""
        with self._lock:
            if video_id in self._data["videos"]:
                return False
            self._data["videos"][video_id] = {"pending": True}
            return True

    def add(self, video_id: str, info: dict):
        with self._lock:
            self._data["videos"][video_id] = info
            self._save()

    def release(self, video_id: str):
        """처리 실패 시 선점 해제 — 다음 실행에서 다시 시도되도록."""
        with self._lock:
            if self._data["videos"].get(video_id, {}).get("pending"):
                del self._data["videos"][video_id]

    def _save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path) or ".", suffix=".json.tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                # 진행 중(pending) 항목은 저장하지 않는다 — 중단 시 영구 스킵 방지
                out = dict(self._data)
                out["videos"] = {k: v for k, v in self._data["videos"].items()
                                 if not (isinstance(v, dict) and v.get("pending"))}
                json.dump(out, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
