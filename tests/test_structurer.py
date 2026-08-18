import pytest
from app import structurer
from app.structurer import StructureError, _extract_json, _validate, structure


def test_extract_json_with_fence_and_noise():
    d = _extract_json('설명입니다\n```json\n{"dish":"a","steps":[{"time_sec":1,"text":"b"}]}\n```끝')
    assert d["dish"] == "a"
    d2 = _extract_json('{"dish":"x","ingredients":[{"item":"y"}]} 뒤에 잡담 {"no":1}')
    assert d2["dish"] == "x"

def test_extract_json_missing():
    with pytest.raises(StructureError):
        _extract_json("JSON이 전혀 없는 응답")

def test_validate_normalizes():
    d = _validate({"dish": " 찌개 ", "servings": 2,
                   "ingredients": [{"item": "김치", "amount": None}, {"item": ""}],
                   "steps": [{"time_sec": "15.9", "text": "볶기"}, {"text": ""}],
                   "tips": None})
    assert d["dish"] == "찌개" and d["servings"] == "2"
    assert d["ingredients"] == [{"item": "김치", "amount": ""}]
    assert d["steps"] == [{"time_sec": 15, "text": "볶기"}]

def test_validate_empty_rejected():
    with pytest.raises(StructureError):
        _validate({"dish": "x", "ingredients": [], "steps": []})

def test_cli_missing_falls_back(monkeypatch):
    monkeypatch.setattr(structurer, "resolve_claude", lambda cmd="claude": None)
    recipe, reason = structure("[00:01] 안녕", "제목", mode="cli")
    assert recipe is None and "Claude Code CLI" in reason

def test_mock_mode_deterministic():
    recipe, reason = structure("[00:01] 물을 끓인다\n[00:10] 면을 넣는다", "라면", mode="mock")
    assert reason is None
    assert recipe["dish"].startswith("라면")
    assert recipe["steps"][0]["time_sec"] == 1

def test_off_mode():
    recipe, reason = structure("x", "t", mode="off")
    assert recipe is None and "비활성화" in reason

def test_retry_then_fallback(monkeypatch):
    calls = {"n": 0}
    def boom(t, ti, timeout=240, cmd="claude", model=None):
        calls["n"] += 1
        raise StructureError("JSON 깨짐")
    monkeypatch.setattr(structurer, "structure_with_claude", boom)
    recipe, reason = structure("x", "t", mode="cli", retries=1)
    assert recipe is None and calls["n"] == 2 and "재시도" in reason


def test_transcript_byte_cap():
    from app.structurer import MAX_TRANSCRIPT_BYTES, cap_transcript
    long = "\n".join(f"[00:{i%60:02d}] " + "김치찌개 아주 긴 설명 " * 10 for i in range(20000))
    capped = cap_transcript(long)
    assert len(capped.encode("utf-8")) < MAX_TRANSCRIPT_BYTES + 200
    assert capped.endswith("[... 이후 자막 생략(길이 제한) ...]")
    assert cap_transcript("[00:01] 짧음") == "[00:01] 짧음"


# --- 윈도우 실행 파일 해석 회귀 (실사용 오류: WinError 2) ---

def test_resolve_claude_windows_extension(monkeypatch):
    """PATH에 claude.cmd만 있고 확장자 없는 'claude'로는 실행 불가한 윈도우 상황."""
    monkeypatch.setattr(structurer.sys, "platform", "win32")
    monkeypatch.setattr(structurer.shutil, "which",
                        lambda n: r"C:\npm\claude.cmd" if n == "claude.cmd" else None)
    assert structurer.resolve_claude() == r"C:\npm\claude.cmd"



def test_oserror_falls_back_not_crash(monkeypatch):
    """실행 시 FileNotFoundError(WinError 2)가 나도 전체 실패가 아니라 원문 폴백."""
    monkeypatch.setattr(structurer, "resolve_claude", lambda cmd="claude": "claude")

    def boom(*a, **kw):
        raise FileNotFoundError(2, "지정된 파일을 찾을 수 없습니다")
    monkeypatch.setattr(structurer.subprocess, "run", boom)
    recipe, reason = structure("[00:01] x", "제목", mode="cli")
    assert recipe is None and "claude 실행 실패" in reason


def test_argv_model_flag():
    """claude_model 지정 시에만 --model이 붙는다(미지정 시 CLI 기본 모델)."""
    from app.structurer import _argv
    assert _argv("claude") == ["claude", "-p", structurer.ARGV_INSTRUCTION]
    assert _argv("claude", "claude-sonnet-5")[-2:] == ["--model", "claude-sonnet-5"]


def test_model_passed_through_structure(monkeypatch):
    seen = {}

    def spy(t, ti, timeout=240, cmd="claude", model=None):
        seen["model"] = model
        return _validate({"dish": "x", "ingredients": [{"item": "a"}], "steps": []})
    monkeypatch.setattr(structurer, "structure_with_claude", spy)
    structure("[00:01] x", "제목", mode="cli", model="claude-sonnet-5")
    assert seen["model"] == "claude-sonnet-5"


def test_explicit_path_used(monkeypatch):
    monkeypatch.setattr(structurer.os.path, "exists", lambda p: True)
    assert structurer.resolve_claude("/opt/tools/claude") == "/opt/tools/claude"
