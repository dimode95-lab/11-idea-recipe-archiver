# 레시피 아카이버 (recipe-archiver)

유튜브 요리 영상·재생목록·채널 링크를 넣으면 자막·메타데이터를 추출하고,
Claude(Max 구독, Claude Code CLI)로 재료·조리 단계를 구조화해
타임스탬프 링크·자막 원문과 함께 영상별 마크다운으로 보존하는 로컬 웹 앱.

## 설치

```bash
pip install -r requirements.txt
```

레시피 구조화를 쓰려면 Claude Code CLI가 필요합니다(선택):
1. https://claude.com/claude-code 절차로 설치
2. 터미널에서 `claude` 실행 → Max 구독 계정으로 로그인
3. CLI가 없거나 로그인되지 않았으면 자동으로 "자막 원문만 저장" 폴백으로 동작합니다.

연동이 되는지 먼저 확인하려면:

```bash
python check_claude.py
```

`claude`를 못 찾는다고 나오면 `where claude`(윈도우) 결과 경로를 `config.yaml`의 `claude_cmd`에 적어주세요.
윈도우에서는 npm 설치 시 `claude.cmd` 형태라, 확장자까지 포함된 전체 경로가 가장 확실합니다.

## 실행

```bash
python run.py
# → http://127.0.0.1:8710 접속, 링크 붙여넣기
```

- 영상 1개 / 재생목록 / 채널 URL 모두 지원. 채널은 `max_videos_per_channel`(기본 50)까지.
- 이미 저장된 영상은 자동 스킵 — 같은 채널을 주기적으로 넣으면 새 영상만 추가됩니다.
- 결과는 `recipes/<채널명>/<업로드일>_<제목>.md` 로 저장됩니다.

## 설정 (config.yaml)

| 키 | 설명 |
|---|---|
| `output_dir` | MD 저장 폴더 (기본 `recipes`) |
| `sub_langs` | 자막 언어 우선순위 (기본 `[ko, en]`, 수동 자막 > 자동 생성) |
| `claude_mode` | `cli`(Claude Code) / `mock`(드라이런) / `off`(원문만) |
| `claude_retries` | JSON 파싱 실패 시 재시도 횟수 |
| `claude_cmd` | claude 실행 파일 (자동 탐지 실패 시 전체 경로 지정) |
| `claude_model` | 구조화용 모델 (예: `claude-sonnet-5`. 비우면 CLI 기본 모델) |
| `max_videos_per_channel` | 채널·재생목록 통째 처리 상한 |
| `concurrency` | 동시 처리 영상 수 (기본 1=순차. 올리면 빨라지지만 봇 차단·사용량 한도 위험) |
| `cookies_from_browser` | 봇 차단 시 `chrome`/`edge`/`firefox` 지정 |
| `port` | 웹 UI 포트 |

## 유튜브가 요청을 차단할 때

"봇 감지로 요청을 차단했습니다" 오류가 나오면, 유튜브에 로그인된 브라우저의 쿠키를 빌려 해결합니다:

```yaml
# config.yaml
cookies_from_browser: chrome   # 사용 중인 브라우저
```

브라우저를 완전히 종료한 뒤 재시도하세요(쿠키 DB 잠금 해제).

## 산출물 MD 구성

`# 요리명` → 원본 링크·채널·업로드일·자막 종류 → `## 재료` → `## 조리 단계`
(각 단계에 `[[mm:ss]](https://youtu.be/ID?t=초)` 점프 링크) → `## 팁` → `## 자막 원문`(접힘, 전 구간 타임스탬프 링크).

## 테스트

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -q          # 단위 37개
python tests/ui_smoke.py            # UI 스모크(FAKE 데이터·스크린샷)
python run.py --fake --mock         # 브라우저에서 가짜 데이터로 UI 체험
```

## 알려진 한계

- 유튜브 비공식 접근(yt-dlp) — 대규모 요청·IP에 따라 차단될 수 있고, 쿠키 폴백으로 대부분 해소.
- 자동 생성 자막은 오탈자·분량 오류가 있어 구조화 품질이 낮을 수 있음(원문 병기로 보완).
- 자막이 아예 없는 영상은 스킵(whisper 미지원 — 후순위).
- 채널 통째 처리는 영상 수에 비례해 시간·Claude 사용량 소모.
