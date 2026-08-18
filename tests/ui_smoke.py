"""UI 스모크: FAKE+mock 서버 기동 → 핵심 시나리오 재현 + 스크린샷.
실행: python tests/ui_smoke.py [--port 8632]
검사: 로드·콘솔에러0·채널 E2E(저장2/스킵1/실패1)·증분 재실행·빈입력/잘못된URL·모바일390px.
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "screenshots"
OUT = ROOT / "recipes-smoke"


def wait_http(url, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError("server not up")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8632)
    a = ap.parse_args()
    base = f"http://127.0.0.1:{a.port}"
    SHOTS.mkdir(exist_ok=True)
    shutil.rmtree(OUT, ignore_errors=True)

    env = dict(os.environ, RECIPE_ARCHIVER_FAKE="1", RECIPE_ARCHIVER_MODE="mock",
               RECIPE_ARCHIVER_OUT=str(OUT), RECIPE_ARCHIVER_PORT=str(a.port))
    srv = subprocess.Popen([sys.executable, "run.py"], cwd=ROOT, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    errors = []
    try:
        wait_http(base + "/api/status")
        with sync_playwright() as pw:
            b = pw.chromium.launch()
            page = b.new_page(viewport={"width": 1280, "height": 900})
            # 의도된 4xx 검증 응답의 네트워크 로그(Failed to load resource)는 JS 에러가 아니므로 제외
            page.on("console", lambda m: errors.append(m.text)
                    if m.type == "error" and "Failed to load resource" not in m.text else None)
            page.on("pageerror", lambda e: errors.append(str(e)))

            # 1) 로드 + 환경 칩
            page.goto(base)
            page.wait_for_selector("#envline:not(:empty)")
            assert "FAKE" in page.inner_text("#envline")
            page.screenshot(path=str(SHOTS / "01_load.png"))

            # 2) 빈 입력
            page.click("#go")
            page.wait_for_selector("#err", state="visible")
            assert "입력" in page.inner_text("#err")

            # 3) 잘못된 URL(서버 검증)
            page.fill("#url", "https://vimeo.com/123")
            page.click("#go")
            page.wait_for_function("document.querySelector('#err').textContent.includes('유튜브')")
            page.screenshot(path=str(SHOTS / "02_invalid_url.png"))

            # 4) 채널 E2E — 저장2·스킵1·실패1
            page.fill("#url", "https://www.youtube.com/@cooking")
            page.click("#go")
            page.wait_for_selector("#results", state="visible", timeout=20000)
            page.wait_for_function("document.querySelectorAll('#rlist li').length === 4", timeout=20000)
            page.wait_for_function("document.querySelector('#go').disabled === false", timeout=20000)
            summary = page.inner_text("#summary")
            assert "저장 2" in summary and "스킵 1" in summary and "실패 1" in summary, summary
            stamps = page.eval_on_selector_all("#rlist .stamp", "els=>els.map(e=>e.textContent)")
            assert set(stamps) == {"저장", "스킵", "실패"}, stamps
            page.screenshot(path=str(SHOTS / "03_results.png"), full_page=True)

            # 5) 증분 재실행 — 저장 0, 스킵 3(기존2+자막없음1)
            page.click("#go")
            page.wait_for_function(
                "document.querySelector('#summary').textContent.includes('저장 0')", timeout=20000)
            assert "스킵 3" in page.inner_text("#summary")
            page.wait_for_function("document.querySelector('#go').disabled === false")
            page.screenshot(path=str(SHOTS / "04_incremental.png"), full_page=True)

            # 6) 모바일 390px
            page.set_viewport_size({"width": 390, "height": 800})
            page.goto(base)
            page.wait_for_selector("#envline:not(:empty)")
            overflow = page.evaluate(
                "document.documentElement.scrollWidth > document.documentElement.clientWidth")
            assert not overflow, "모바일 가로 오버플로"
            page.fill("#url", "https://youtu.be/bbbbbbbbbbb")
            page.click("#go")
            page.wait_for_function(
                "document.querySelector('#summary') && document.querySelector('#summary').textContent.length>0",
                timeout=20000)
            page.screenshot(path=str(SHOTS / "05_mobile.png"), full_page=True)
            b.close()

        # MD 산출물 내용 확인
        mds = list(OUT.rglob("*.md"))
        assert len(mds) == 2, mds
        md = next(p for p in mds if "김치찌개" in p.name).read_text(encoding="utf-8")
        assert "## 재료" in md and "?t=" in md and "<details>" in md and "\\*중요\\*" in md

        if errors:
            print("CONSOLE ERRORS:", errors)
            sys.exit(1)
        print("UI SMOKE OK —", sorted(p.name for p in SHOTS.iterdir()))
    finally:
        srv.terminate()


if __name__ == "__main__":
    main()
