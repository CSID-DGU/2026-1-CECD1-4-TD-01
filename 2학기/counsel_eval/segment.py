"""턴 텍스트를 문장으로 나누고 형태소·내용어·감정어를 뽑는다(Kiwi, 오프라인)."""
from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from functools import lru_cache

from . import config

CONTENT_TAGS = {"NNG", "NNP", "VV", "VA", "XR", "MAG"}
NOUN_TAGS = {"NNG", "NNP"}
# 감정어로 셀 때 부정으로 보는 형태
NEG_FORMS = {"않", "안", "못", "없"}


@dataclass
class Token:
    form: str
    tag: str
    start: int
    length: int


@dataclass
class Sentence:
    text: str
    tokens: list[Token] = field(default_factory=list)
    lemmas: list[str] = field(default_factory=list)      # 내용어 기본형(불용어 제외)
    nouns: list[str] = field(default_factory=list)
    emotions: list[str] = field(default_factory=list)    # 부정되지 않은 감정어 어간
    neg_emotions: list[str] = field(default_factory=list)

    @property
    def content_set(self) -> set[str]:
        return set(self.lemmas)


# 서버는 회기 처리를 작업 스레드에서 돌리므로 Kiwi 호출을 한 번에 하나로 묶는다(예방. 한 번 호출은 수 ms).
# 참고: 11/21 서버가 0xC0000409로 죽은 것은 스레드가 아니라 메모리 부족이었다(로컬 예비 모델 2.2GB가 올라가 Kiwi 초기화 실패)
_KIWI_LOCK = threading.Lock()


_INIT_LOCK = threading.Lock()


def _kiwi():
    with _INIT_LOCK:          # 미리 읽기와 첫 턴이 겹쳐도 한 번만 만든다(메모리)
        return _kiwi_once()


@lru_cache(maxsize=1)
def _kiwi_once():
    try:
        from kiwipiepy import Kiwi
    except ImportError:  # pragma: no cover - 설치 안내용
        return None
    # 오타 사전·여러 단어 사전·여러 스레드를 끈다: 메모리 최고 669 → 386MB, 실제 상담사 말 3,000개의 판정은 하나도 달라지지 않았다(11/26)
    return Kiwi(num_workers=1, load_typo_dict=False, load_multi_dict=False)


_FALLBACK_SPLIT = re.compile(r"(?<=[.?!…])\s+|(?<=[요다죠까네])\s+(?=[가-힣])")


def _split_raw(text: str) -> list[str]:
    text = text.strip()
    if not text:
        return []
    kiwi = _kiwi()
    if kiwi is None:
        return [s for s in _FALLBACK_SPLIT.split(text) if s.strip()]
    with _KIWI_LOCK:
        sents = kiwi.split_into_sents(text)
    return [s.text.strip() for s in sents if s.text.strip()]


def _lemmatize(tokens: list[Token]) -> tuple[list[str], list[str]]:
    """내용어 기본형과 명사 목록. '불안해요'는 어근 '불안'으로 남긴다(XR/NNG + 하·되·스럽)."""
    stop = config.stopwords()
    lemmas, nouns = [], []
    for t in tokens:
        if t.tag not in CONTENT_TAGS:
            continue
        form = t.form
        if t.tag in NOUN_TAGS and form not in stop:
            nouns.append(t.form)
        if form in stop or t.form in stop:
            continue
        if t.tag == "MAG":   # 부사는 감정어 사전에 있을 때만 내용어로 본다
            continue
        lemmas.append(form)
    return lemmas, nouns


def _emotions(tokens: list[Token], lemmas_all: list[tuple[int, str]]) -> tuple[list[str], list[str]]:
    lex = config.emotion_lexicon()
    pos, neg = [], []
    for idx, lemma in lemmas_all:
        if lemma not in lex and lemma + "하" not in lex:   # 어근 '서운' ↔ 사전 '서운하'
            continue
        before = tokens[max(0, idx - 2):idx]
        after = tokens[idx + 1:idx + 5]
        negated = any(t.form in {"안", "못"} and t.tag == "MAG" for t in before) or any(
            t.form in NEG_FORMS and t.tag in {"VX", "VA", "MAG"} for t in after
        )
        (neg if negated else pos).append(lemma)
    return pos, neg


def analyze(text: str) -> Sentence:
    kiwi = _kiwi()
    if kiwi is None:
        words = re.findall(r"[가-힣A-Za-z0-9]+", text)
        return Sentence(text=text, lemmas=words, nouns=words)
    with _KIWI_LOCK:
        raw = kiwi.tokenize(text)
    toks = [Token(t.form, t.tag.split("-")[0], t.start, t.len) for t in raw]
    lemmas, nouns = _lemmatize(toks)
    # 감정어 판정은 불용어와 무관하게 전체 내용어에서
    lex = config.emotion_lexicon()
    all_lemmas: list[tuple[int, str]] = []
    for i, t in enumerate(toks):
        if t.tag not in CONTENT_TAGS:
            continue
        form = t.form
        all_lemmas.append((i, form))
        if t.tag == "MAG" and form in lex:
            lemmas.append(form)
    pos, neg = _emotions(toks, all_lemmas)
    return Sentence(text=text, tokens=toks, lemmas=lemmas, nouns=nouns, emotions=pos, neg_emotions=neg)


def split(text: str) -> list[Sentence]:
    """턴 텍스트 → 문장 목록(형태소 포함)."""
    return [analyze(s) for s in _split_raw(text)]


def content_words(text: str) -> set[str]:
    out: set[str] = set()
    for s in split(text):
        out |= s.content_set
    return out


def emotion_words(text: str) -> list[str]:
    out: list[str] = []
    for s in split(text):
        out += s.emotions
    return out
