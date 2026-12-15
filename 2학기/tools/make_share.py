"""팀 공유용 압축 파일 만들기. .gitignore와 같은 것을 빼고 dist/히어설_코드_<날짜>.zip을 만든다.

실행: python tools/make_share.py [--name 1126]   → dist/히어설_코드_1126.zip

빼는 것
- 각자 PC에서 생기는 것: .venv, __pycache__, .pytest_cache, .claude, 실행 기록 DB(data/*.sqlite3, 가명 ID·대화 기록)
- 외부 API 요금 기록(data/cloud_spend.json, cloud_usage.jsonl): 요금 한도는 PC마다 센다
- 프리셋 백업(data/bak*, data/backup*), 예전 공유 파일(dist/), 학습한 모델 파일(models/*.joblib)
- 심리상담 데이터 원본(data/raw_counsel16, AI허브 재배포 금지)과 특허 초안(docs/특허, 출원 전 비공개)
API 키는 프로젝트의 어떤 파일에도 없다(환경 변수로만 받는다). 혹시 들어가면 멈춘다.

--with-key (11/26 사용자 결정: 받은 사람이 키 설정 없이 쓰도록 만든 사람의 키를 같이 보낸다)
  이 PC의 ANTHROPIC_API_KEY를 zip 안 히어설/키.txt로만 넣는다(디스크에는 쓰지 않는다). 이름은 히어설_공유_<날짜>.zip.
  zip을 받은 사람은 누구나 키를 꺼낼 수 있다. 다 쓰면 Claude Console에서 그 키를 지우고 새로 발급한다.
"""
from __future__ import annotations

import argparse
import datetime
import fnmatch
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOP = "히어설"

SKIP_DIRS = {".venv", "__pycache__", ".pytest_cache", ".claude", "dist", ".git", ".idea", ".vscode"}
SKIP_GLOBS = ["data/*.sqlite3", "data/*.sqlite3-*", "data/cloud_spend.json", "data/cloud_usage.jsonl",
              "data/bak*/*", "data/backup*/*", "models/*.joblib", "personas/generated/*",
              "data/설문응답/*",              # 전문가 설문 응답(가명 ID·의견). 받은 PC에서 새로 쌓인다
              "data/raw_counsel16/*",          # 심리상담 데이터 원본(AI허브, 재배포 금지). 각자 받아서 푼다
              "data/gold_private/*",           # 이중 코딩 시트(원문 문장 포함, 팀 안에서만)
              "data/coder_vs_counsel16_validation.json",  # 원본 데이터의 문단별 라벨. 요약은 같은 이름의 .log에 있다
              "docs/특허/*",                   # 출원 전 비공개
              "docs/제출/*",                   # 개인 제출물(학번·이름)
              "키.txt",                         # 공유 zip에 넣는 키는 --with-key로만(디스크에 있던 것은 넣지 않는다)
              "장부.json",                      # 크레딧 장부 설정(깃허브 토큰). 이것도 --with-key로만
              "data/pc_id.txt",                # PC마다 따로 만든다(같이 보내면 두 PC가 한 칸을 덮어쓴다)
              "data/.jetson-voice-key",        # 젯슨 음성 연결 키
              "*.pyc", "Thumbs.db", "desktop.ini", "~$*"]
# 키처럼 생긴 문자열(Anthropic·OpenAI 형식). 찾으면 묶지 않고 멈춘다
KEY_RE = re.compile(rb"sk-ant-[A-Za-z0-9_\-]{20,}|sk-[A-Za-z0-9]{32,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}")


def files() -> list[Path]:
    out = []
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT)
        if not p.is_file() or set(rel.parts[:-1]) & SKIP_DIRS:
            continue
        r = rel.as_posix()
        if any(fnmatch.fnmatch(r, g) or fnmatch.fnmatch(rel.name, g) for g in SKIP_GLOBS):
            continue
        out.append(p)
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default=datetime.date.today().strftime("%m%d"))
    ap.add_argument("--with-key", action="store_true", help="이 PC의 API 키를 zip 안 키.txt로 넣는다(받은 사람이 바로 씀)")
    a = ap.parse_args()
    key = ""
    if a.with_key:
        sys.path.insert(0, str(ROOT))
        from lab import cloud_llm
        key = cloud_llm.api_key()
        if not key:
            print("이 PC에 ANTHROPIC_API_KEY가 없어 키를 넣을 수 없습니다.")
            return 1
    ledger = ""
    voice_key = ""
    if key:     # 공유 크레딧 장부(lab/credit.py)와 팀 공용 젯슨 음성 연결 키. 있으면 같이 넣어 다른 팀원 PC에서도 바로 연동한다
        lp = ROOT / "장부.json"
        ledger = lp.read_text(encoding="utf-8-sig") if lp.exists() else ""
        vp = ROOT / "data/.jetson-voice-key"
        voice_key = vp.read_text(encoding="utf-8").strip() if vp.exists() else ""
    fs = files()
    leaks = [p for p in fs if p.stat().st_size < 50_000_000 and KEY_RE.search(p.read_bytes())]
    if leaks:
        print("API 키처럼 보이는 문자열이 있어 멈춥니다:", *[p.relative_to(ROOT) for p in leaks], sep="\n  ")
        return 1
    out = ROOT / "dist" / (f"히어설_공유_{a.name}.zip" if key else f"히어설_코드_{a.name}.zip")
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in fs:
            arc = f"{TOP}/{p.relative_to(ROOT).as_posix()}"
            if p.suffix.lower() == ".bat":  # LF만 있는 .bat은 cmd에서 줄이 엉킨다. 항상 CRLF로 넣는다
                b = p.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                z.writestr(zipfile.ZipInfo.from_file(p, arc), b, zipfile.ZIP_DEFLATED)
            else:
                z.write(p, arc)
        if key:
            z.writestr(f"{TOP}/키.txt", key + "\n")
            if ledger:
                z.writestr(f"{TOP}/장부.json", ledger)
            if voice_key:
                z.writestr(f"{TOP}/data/.jetson-voice-key", voice_key + "\n")
    size = out.stat().st_size / 1e6
    print(f"{out.relative_to(ROOT)}  파일 {len(fs)}개, {size:.1f}MB")
    print("받은 사람: 압축 풀기 → 히어설_시작.bat 더블클릭(처음엔 설치까지 자동). 안내는 먼저_읽기.md")
    if key:
        print("API 키가 들어 있습니다(키.txt). 믿는 사람에게만 보내고, 다 쓰면 Console에서 키를 지우세요.")
        print("크레딧 장부도 들어 있습니다(장부.json): 받은 PC가 쓴 돈도 같은 장부에 보탭니다." if ledger
              else "크레딧 장부(장부.json)가 없어 넣지 않았습니다. tools/credit_ledger.py setup 으로 만들 수 있습니다.")
        print("젯슨 음성 연결 키도 들어 있습니다(data/.jetson-voice-key): 다른 팀원 PC에서도 젯슨 마이크·스피커가 바로 연동됩니다." if voice_key
              else "젯슨 음성 연결 키(data/.jetson-voice-key)가 없어 넣지 않았습니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
