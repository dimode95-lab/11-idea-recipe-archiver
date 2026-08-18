from __future__ import annotations
import os
try:
    import yaml
except ImportError:
    yaml = None

DEFAULTS = {
    "output_dir": "recipes",
    "sub_langs": ["ko", "en"],
    "claude_mode": "cli",          # cli | mock | off
    "claude_retries": 1,
    "claude_cmd": "claude",       # 자동 탐지 실패 시 전체 경로 지정
    "claude_model": None,          # None이면 CLI 기본 모델
    "max_videos_per_channel": 50,
    "concurrency": 1,              # 동시 처리 영상 수 (1이면 순차)
    "cookies_from_browser": None,  # chrome | edge | firefox | None
    "port": 8710,
}


def load_config(path: str = "config.yaml") -> dict:
    cfg = dict(DEFAULTS)
    if yaml and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            user = yaml.safe_load(f) or {}
        if isinstance(user, dict):
            for k in DEFAULTS:
                if k in user and user[k] is not None:
                    cfg[k] = user[k]
    if os.environ.get("RECIPE_ARCHIVER_MODE"):  # 테스트·검수용 오버라이드
        cfg["claude_mode"] = os.environ["RECIPE_ARCHIVER_MODE"]
    if os.environ.get("RECIPE_ARCHIVER_OUT"):
        cfg["output_dir"] = os.environ["RECIPE_ARCHIVER_OUT"]
    return cfg
