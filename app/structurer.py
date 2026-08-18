"""자막 → 레시피 구조화. claude -p(Max 구독) 우선, mock/원문 폴백."""
from __future__ import annotations
import json
import os
import re
import shutil
import subprocess
import sys
import threading

# argv로 넘어가는 유일한 문자열 — 따옴표·개행·특수문자 없음(윈도우 cmd 이중 파싱 방지)
ARGV_INSTRUCTION = "아래 입력의 지시를 그대로 따르세요. JSON 하나만 출력합니다."

SCHEMA_PROMPT = """당신은 요리 영상 자막에서 레시피를 추출하는 도구입니다.
아래 자막(각 줄 앞 [타임스탬프])을 읽고, 반드시 아래 JSON 스키마로만 응답하세요.
설명·마크다운 코드펜스 없이 순수 JSON 하나만 출력합니다.

{
  "dish": "요리명(자막에서 파악, 불명확하면 영상 제목 기반)",
  "servings": "몇 인분(없으면 null)",
  "ingredients": [{"item": "재료명", "amount": "분량(없으면 빈 문자열)"}],
  "steps": [{"time_sec": 시작초(정수, 해당 단계가 시작되는 자막 타임스탬프), "text": "조리 단계 설명"}],
  "tips": ["팁·주의점(없으면 빈 배열)"]
}

규칙: 인사말·잡담·광고는 제외. 단계는 실제 조리 순서대로. time_sec은 자막 타임스탬프를 초로 환산.
영상 제목: {title}
"""


class StructureError(Exception):
    pass


class ClaudeNotAvailable(StructureError):
    pass


def resolve_claude(cmd: str = "claude") -> str | None:
    """실행 가능한 claude 실행 파일의 전체 경로. 윈도우 확장자(.cmd/.exe/.bat)까지 해석."""
    if os.path.sep in cmd or (os.path.altsep and os.path.altsep in cmd):
        return cmd if os.path.exists(cmd) else None
    found = shutil.which(cmd)
    if found:
        return found
    if sys.platform == "win32":
        for ext in (".cmd", ".exe", ".bat", ".ps1"):
            found = shutil.which(cmd + ext)
            if found:
                return found
        # npm 전역 설치 기본 위치 보강
        for base in (os.environ.get("APPDATA", ""), os.environ.get("ProgramFiles", "")):
            for ext in (".cmd", ".exe"):
                cand = os.path.join(base, "npm", cmd + ext)
                if base and os.path.exists(cand):
                    return cand
    return None


def _argv(exe: str, model: str | None = None) -> list[str]:
    """프롬프트 본문은 stdin으로 보낸다 — argv에는 따옴표가 없어 셸 재해석 위험이 없다."""
    argv = [exe, "-p", ARGV_INSTRUCTION]
    if model:  # 미지정 시 CLI 기본 모델
        argv += ["--model", model]
    return argv


def claude_available(cmd: str = "claude") -> bool:
    return resolve_claude(cmd) is not None


def _extract_json(text: str) -> dict:
    """코드펜스·부가 텍스트가 섞여도 첫 JSON 오브젝트를 추출."""
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    start = text.find("{")
    if start == -1:
        raise StructureError("JSON 없음")
    depth = 0
    for i, ch in enumerate(text[start:], start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1])
    raise StructureError("JSON 미완결")


def _validate(d: dict) -> dict:
    if not isinstance(d, dict):
        raise StructureError("dict 아님")
    out = {
        "dish": str(d.get("dish") or "").strip(),
        "servings": (str(d["servings"]).strip() if d.get("servings") else None),
        "ingredients": [],
        "steps": [],
        "tips": [str(t).strip() for t in d.get("tips") or [] if str(t).strip()],
    }
    for ing in d.get("ingredients") or []:
        if isinstance(ing, dict) and str(ing.get("item") or "").strip():
            out["ingredients"].append({"item": str(ing["item"]).strip(),
                                       "amount": str(ing.get("amount") or "").strip()})
    for st in d.get("steps") or []:
        if isinstance(st, dict) and str(st.get("text") or "").strip():
            try:
                t = max(0, int(float(st.get("time_sec") or 0)))
            except (TypeError, ValueError):
                t = 0
            out["steps"].append({"time_sec": t, "text": str(st["text"]).strip()})
    if not out["steps"] and not out["ingredients"]:
        raise StructureError("재료·단계 모두 비어 있음")
    return out


MAX_TRANSCRIPT_BYTES = 400_000  # 장편 영상 보호 — 초과 시 앞부분만 사용


def cap_transcript(transcript: str, limit: int = MAX_TRANSCRIPT_BYTES) -> str:
    raw = transcript.encode("utf-8")
    if len(raw) <= limit:
        return transcript
    cut = raw[:limit].decode("utf-8", "ignore")
    cut = cut.rsplit("\n", 1)[0]
    return cut + "\n[... 이후 자막 생략(길이 제한) ...]"


def structure_with_claude(transcript: str, title: str, timeout: int = 240,
                          cmd: str = "claude", model: str | None = None) -> dict:
    transcript = cap_transcript(transcript)
    exe = resolve_claude(cmd)
    if not exe:
        raise ClaudeNotAvailable(
            "Claude Code CLI(claude)를 찾지 못했습니다. "
            "https://claude.com/claude-code 참조 — 설치 후 `claude` 실행으로 Max 로그인. "
            "설치했는데도 안 잡히면 config.yaml의 claude_cmd에 전체 경로를 지정하세요. "
            "구조화 없이 자막 원문만 보관합니다.")
    payload = SCHEMA_PROMPT.replace("{title}", title) + "\n\n=== 자막 시작 ===\n" + transcript
    try:
        proc = subprocess.run(
            _argv(exe, model), input=payload,
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise StructureError(f"claude 호출 시간 초과({timeout}s)") from e
    except OSError as e:
        raise ClaudeNotAvailable(
            f"claude 실행 실패({exe}): {e}. config.yaml의 claude_cmd에 전체 경로를 지정해 보세요. "
            "구조화 없이 자막 원문만 보관합니다.") from e
    if proc.returncode != 0:
        raise StructureError(f"claude 실패(code {proc.returncode}): {proc.stderr.strip()[:200]}")
    try:
        return _validate(_extract_json(proc.stdout))
    except (StructureError, json.JSONDecodeError) as e:
        _dump_response(proc.stdout)
        head = " ".join(proc.stdout.strip().split())[:160]
        raise StructureError(f"{e} | 응답 앞부분: {head or '(빈 응답)'}") from e


_DUMP_LOCK = threading.Lock()


def _dump_response(text: str, path: str = "debug_claude_response.txt") -> None:
    """진단용: 파싱 실패한 원본 응답을 남긴다(개인정보 없음 — 모델 출력만)."""
    try:
        with _DUMP_LOCK:  # 병렬 실행 시 응답이 뒤섞이지 않게
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
    except OSError:
        pass


def structure_mock(transcript: str, title: str) -> dict:
    """검수·드라이런용 결정적 목: 자막 앞부분에서 유사 구조 생성."""
    lines = [l for l in transcript.splitlines() if l.strip()]
    steps = []
    for l in lines[:5]:
        m = re.match(r"\[(?:(\d+):)?(\d+):(\d+)\]\s*(.*)", l)
        if m:
            h = int(m.group(1) or 0)
            sec = h * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            steps.append({"time_sec": sec, "text": m.group(4)[:80] or "(무음)"})
    return _validate({
        "dish": f"{title} (mock)",
        "servings": "2인분",
        "ingredients": [{"item": "재료A", "amount": "1개"}, {"item": "재료B", "amount": "2큰술"}],
        "steps": steps or [{"time_sec": 0, "text": "자막 기반 단계 없음"}],
        "tips": ["mock 구조화 결과입니다"],
    })


def structure(transcript: str, title: str, mode: str = "cli", retries: int = 1,
              cmd: str = "claude", model: str | None = None) -> tuple[dict | None, str | None]:
    """(recipe|None, fallback_reason|None). CLI 부재·실패 시 (None, 사유) — 원문 폴백."""
    if mode == "off":
        return None, "구조화 비활성화(config)"
    if mode == "mock":
        fn = structure_mock
    else:
        def fn(t, ti):
            return structure_with_claude(t, ti, cmd=cmd, model=model)
    last = "알 수 없는 오류"
    for _ in range(max(1, retries + 1)):
        try:
            return fn(transcript, title), None
        except ClaudeNotAvailable as e:
            return None, str(e)
        except (StructureError, json.JSONDecodeError) as e:
            last = str(e)
    return None, f"구조화 실패(재시도 후): {last}"
