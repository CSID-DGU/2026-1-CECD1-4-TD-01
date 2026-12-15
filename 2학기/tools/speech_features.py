"""말하는 습관 특징을 '턴' 단위로 센다. 실제 상담 데이터(tools/build_counsel_data.py)와
우리 AI 내담자 대사(tools/dataset_fidelity.py)를 같은 규칙으로 세기 위해 한곳에 둔다.

규칙: Kiwi 형태소 분석 + 표면 패턴. 한 턴 안의 문장 중 하나라도 그 특징이 있으면 그 턴은 '있음'이다.
"""
from __future__ import annotations

import re

_kiwi = None


def kiwi():
    global _kiwi
    if _kiwi is None:
        from kiwipiepy import Kiwi
        _kiwi = Kiwi(num_workers=1)
    return _kiwi


# 말투 특징(앞 분석 묶음과 같은 규칙을 이어 쓴다)
STYLE_RE = {"hedge": r"(?:것|거)\s*같|같기도|아마|어쩌면", "absolute": r"항상|절대|전혀|아무것도|아무도|누구도|매번|언제나|모든",
            "intensifier": r"너무|정말|진짜|매우|굉장히|엄청"}
# 입말 습관(전사 데이터에서 새로 셀 수 있게 된 것)
FILLER_RE = r"(?:^|[\s,])(?:이제|좀|그냥|약간|막|뭐|그러니까|뭔가)(?=[\s,.?!]|$)"     # 말 채움
REPEAT_RE = r"(?<!\S)(\S+?)[.,]?\s+\1(?=[\s.,?!]|$)"                                  # '그냥 그냥', '있죠. 있죠.'
# 내용 특징(낱말 목록. 의미 검수 전 자동 탐지)
CONTENT_RE = {"intensifier": r"너무|진짜|정말|심하게|지독하게", "uncertainty": r"(?:것|거)\s*같|모르겠|모르니까|아닐까|인가|아마",
              "time_period": r"\d+\s*(?:년|달|월|일)|작년|요즘|최근|그때부터|그 뒤|그때|한동안|몇 주",
              "persistence": r"계속|자꾸|매일|하루\s*종일|늘|다시|반복|밤마다",
              "bad_outcome": r"생길|끝날|올까|그럴까|나타날|일어날|악화|잘못|앞날|미래|나중 일",
              "daily_function": r"출근|퇴근|직장|회사|수업|공부|일을|생활|학교|잠들|잠이|잠을",
              "metaphor": r"수렁|가라앉|진흙|갈기갈기|외나무다리|허공|흔들다리|갉아먹|물속|나무 토막|바닥|무겁",
              "drink_repeat": r"술.{0,15}(?:매일|다시|반복|또)|매일.{0,15}술|밤마다 술",
              "drink_control": r"멈출 수가 없|멈추기 힘들|끊지(?:는|를)? 못|한 병 더|안 마시면 안|조절이 안",
              "drink_function": r"(?:술|마시|맥주|소주).{0,20}(?:잠들|잠이|기분이 좋|아무 생각|잊|심심|허전|스트레스)",
              "help_hope": r"어떻게 하면|벗어나|나아지면|바뀌었으면|좋아졌으면|줄이고 싶|끊고 싶|고치고 싶"}
# 경조증 문헌 표지(DSM-5-TR 기준 B, YMRS). 데이터가 없어 방향만 본다
HYPO_RE = {"exclaim": r"!", "topic_shift": r"아 그리고|아 맞다|그러고 보니|근데 그거 말고|아 근데|그건 그렇고|참,",
           "grandiose": r"최고|대박|다 할 수|자신 있|완전|무조건|천재|대단한|떼돈|확실히 될",
           "sleep_dismiss": r"(?:서너|두세|세|네|몇) 시간만 자도|안 자도|잠이 아깝|잘 시간이 없|잠은 별로 필요"}
STYLE_KEYS = ["yo_ending", "hedge", "negation", "question", "self_reference", "intensifier", "absolute",
              "filler", "unfinished", "repeat", "ellipsis"]

_TAG = re.compile(r"@[A-Z_]+")


def clean(text) -> str:
    """비식별 표지(@ETC, @TIME 등)를 떼고 공백을 정리한다."""
    return re.sub(r"\s+", " ", _TAG.sub("", str(text))).strip()


def split(text: str):
    t = clean(text)
    return kiwi().split_into_sents(t, return_tokens=True) if t else []


def _finished(tokens) -> bool:
    """문장을 끝맺었는가: 마지막 형태소가 종결 어미·감탄사·해요체 '요'면 맺은 것으로 본다."""
    body = [x for x in tokens if not x.tag.startswith("S")]
    if not body:
        return True
    last = body[-1]
    return last.tag in ("EF", "IC") or (last.form == "요" and last.tag.startswith("JX"))


def turn_features(text: str) -> dict:
    """한 턴의 특징. 불리언은 '한 문장이라도 있으면 True'."""
    sents = split(text)
    t = clean(text)
    f = {k: False for k in STYLE_KEYS}
    f.update({"c_" + k: False for k in CONTENT_RE})
    f.update({"h_" + k: False for k in HYPO_RE})
    for s in sents:
        toks = s.tokens
        if any((x.form in ("안", "못") and x.tag == "MAG") or (x.form in ("않", "없", "아니") and x.tag in ("VX", "VA", "VCN"))
               for x in toks):
            f["negation"] = True
        if any(x.tag == "NP" and x.form in ("나", "저", "내", "제") for x in toks):
            f["self_reference"] = True
    if sents:
        f["yo_ending"] = bool(re.search(r"요[.!?…\s]*$", sents[-1].text))
        f["unfinished"] = not _finished(sents[-1].tokens)
    # 묻기: 물음표가 있고 의문 어미로 맺은 문장('그런 거죠?', '괜찮을까요?'). '이런 느낌?'처럼 명사로 끝나며 끝을 올린 말은
    # 묻는 게 아니라 말끝을 흐린 것이라 unfinished로 센다(전사 데이터는 끝을 올린 말에도 물음표를 붙인다)
    f["question"] = any("?" in s.text and _finished(s.tokens) for s in sents)
    f["ellipsis"] = bool(re.search(r"\.{2,}|…", t))
    f["filler"] = bool(re.search(FILLER_RE, t))
    f["repeat"] = bool(re.search(REPEAT_RE, t))
    for k, p in STYLE_RE.items():
        f[k] = bool(re.search(p, t))
    for k, p in CONTENT_RE.items():
        f["c_" + k] = bool(re.search(p, t))
    for k, p in HYPO_RE.items():
        f["h_" + k] = bool(re.search(p, t))
    f["eojeol"] = len(t.split())
    f["n_sents"] = len(sents)
    return f
