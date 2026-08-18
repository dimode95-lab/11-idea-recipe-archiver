"""claude CLI 연동 진단: python check_claude.py"""
import sys
sys.path.insert(0, ".")
from app.config import load_config
from app.structurer import _argv, resolve_claude, structure_with_claude

cfg = load_config()
cmd = cfg.get("claude_cmd", "claude")
print(f"1) config claude_cmd : {cmd}")
exe = resolve_claude(cmd)
print(f"2) 해석된 실행 경로   : {exe or '<찾지 못함>'}")
if not exe:
    print("\n→ Claude Code를 설치했다면 새 터미널에서 `where claude` 를 실행해 나온 경로를")
    print("   config.yaml 의 claude_cmd 에 그대로 적어주세요.")
    sys.exit(1)
print(f"3) 실행 방식          : {' '.join(_argv(exe))}  (지시·자막은 stdin 전달)")
print("4) 실제 호출 테스트 중 (최대 2분)...")
try:
    r = structure_with_claude("[00:05] 물 500ml를 넣고 끓입니다\n[00:20] 소금 한 꼬집",
                              "연동 테스트", timeout=120, cmd=cmd)
    print(f"   OK — 요리명 '{r['dish']}', 단계 {len(r['steps'])}개 파싱됨")
    print("\n연동 정상입니다. python run.py 로 사용하세요.")
except Exception as e:
    print(f"   실패: {type(e).__name__}: {e}")
    import os
    if os.path.exists("debug_claude_response.txt"):
        raw = open("debug_claude_response.txt", encoding="utf-8").read()
        print("\n--- claude 원본 응답(앞 500자) " + "-" * 30)
        print(raw[:500] if raw.strip() else "(빈 응답)")
        print("-" * 60)
        print("전체 응답은 debug_claude_response.txt 에 저장했습니다.")
    print("\n→ 응답이 비어 있으면 터미널에서 `claude -p 안녕` 으로 로그인 상태를 확인하세요.")
    print("→ 응답은 있는데 JSON이 아니면 위 내용을 그대로 보내주시면 프롬프트를 조정하겠습니다.")
    sys.exit(1)
