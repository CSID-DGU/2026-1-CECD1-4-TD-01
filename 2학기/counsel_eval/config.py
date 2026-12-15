"""설정 파일 읽기. 숫자 임계값은 config/constants/ 아래 파트별 yaml, 패턴과 사전은 rules/에 있다.

config/constants/*.yaml(common·persona·dialogue·feedback·iot)을 합쳐 한 dict로 돌려준다.
두 파일이 같은 최상위 키를 쓰면 바로 오류를 낸다(파트끼리 값을 몰래 덮어쓰지 않게).
"""
from __future__ import annotations

import csv
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
RULES_DIR = ROOT / "rules"
CONTENT_DIR = ROOT / "content"


CONSTANTS_DIR = CONFIG_DIR / "constants"


@lru_cache(maxsize=None)
def constants() -> dict:
    merged: dict = {}
    where: dict[str, str] = {}
    files = sorted(CONSTANTS_DIR.glob("*.yaml"))
    if not files:
        raise FileNotFoundError(f"설정 파일이 없습니다: {CONSTANTS_DIR}")
    for path in files:
        with open(path, encoding="utf-8") as f:
            part = yaml.safe_load(f) or {}
        for key, val in part.items():
            if key in merged:
                raise ValueError(f"설정 키 '{key}'가 {where[key]}와 {path.name}에 둘 다 있습니다. 한 곳에만 두세요.")
            merged[key] = val
            where[key] = path.name
    return merged


@lru_cache(maxsize=None)
def rules(name: str) -> dict:
    with open(RULES_DIR / f"{name}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=None)
def content(name: str) -> dict:
    with open(CONTENT_DIR / f"{name}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=None)
def emotion_lexicon() -> dict[str, dict]:
    """감정어 사전: 어간 → {category, valence, adnominal}."""
    out: dict[str, dict] = {}
    with open(RULES_DIR / "emotion_lexicon.csv", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out[row["stem"]] = row
    return out


@lru_cache(maxsize=None)
def stopwords() -> frozenset[str]:
    path = RULES_DIR / "stopwords.txt"
    words = [w.strip() for w in path.read_text(encoding="utf-8").splitlines()]
    return frozenset(w for w in words if w and not w.startswith("#"))


def reload() -> None:
    for fn in (constants, rules, content, emotion_lexicon, stopwords):
        fn.cache_clear()
