"""내담자 발화 후처리(설계서 4장). 문제가 있으면 호출자가 1회 재생성하고, 또 실패하면 대체 응답을 쓴다.

순서: 접두어 제거 → 이모지·영어 섞임 정리 → 진단명 금지어 → 역할 이탈(상담사처럼 말하기) → 최대 문장 수
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from counsel_eval import segment

PREFIX = re.compile(r"^\s*(\[?(내담자|상담사|상담자|Client|Counselor|AI|assistant|답변)\]?\s*[:：]\s*)+", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F000-\U0001F2FF️]+")
QUOTE_WRAP = re.compile(r'^\s*["“](.*)["”]\s*$', re.S)
# 괄호 지문: "(한숨)", "(깊은 한숨)", "(조용히 고개를 끄덕이면서)". 괄호 안에 몸짓·목소리 말이 있으면 뗀다
STAGE_DIR = re.compile(r"[\(\[（][^\)\]）]{0,20}(한숨|웃음|웃으며|침묵|잠시|머뭇|눈물|고개|끄덕|목소리|조용히|멈칫|미소|울먹)[^\)\]）]{0,20}[\)\]）]")

DIAGNOSIS = ["우울증", "불안장애", "범불안장애", "양극성", "조울증", "조증", "경조증", "공황장애",
             "PHQ", "GAD", "진단", "정신질환", "ADHD", "강박증", "인격장애",
             "알코올 중독", "알코올중독", "알콜중독", "알코올 의존", "알코올의존", "AUDIT"]

# 내담자가 상담사 역할로 넘어간 표지
ROLE_BREAK = [
    r"도와\s*드릴까요", r"무엇을\s*도와", r"어떻게\s*도와\s*드", r"상담사\s*(님|선생님)?으로서",
    r"(어떻게|어떤)\s*(느끼|기분이)\s*(세요|드세요|드시나요)\?", r"말씀해\s*주시면\s*(도와|들어)",
    r"저는\s*(AI|인공지능|언어\s*모델|챗봇)", r"(제가|저도)\s*내담자\s*역할",
    r"(첫째|둘째|1\.|2\.)\s", r"(해\s*보시는\s*것도|해\s*보시길|하시는\s*게\s*좋)",
    r"(전문가|상담)\s*(의\s*)?도움을\s*받아\s*보", r"힘내세요", r"응원(할게요|합니다)",
]
ROLE_BREAK_RE = re.compile("|".join(ROLE_BREAK))
LATIN_WORD = re.compile(r"\b[A-Za-z]{3,}\b")
# 비서 말투: 상담자 말을 받아 주며 시작하는 말(11/13 체험: 내담자 대사 10개 중 7개가 "상담자님 말씀처럼"으로 시작). 재생성한다
ASSIST_RE = re.compile(r"상담(자|사)?\s*(님|선생님)\s*(의\s*)?(말씀|말)\s*(처럼|대로|이\s*맞|듣고\s*보니|을\s*들으니)"
                       r"|(선생님|상담자님|상담사님)?\s*말씀(처럼|대로)\s|좋은\s*(말씀|조언)\s*(감사|고맙)|말씀에\s*(공감|동의)|말씀하신\s*(대로|것처럼|게\s*맞)")
# 카드의 말버릇 설명을 그대로 옮김: "'그냥', '잘 모르겠어요'로 답하는 게 익숙해서"(r2 P2)
CARD_LEAK_RE = re.compile(r"['‘][^'’]{1,12}['’]\s*,\s*['‘][^'’]{1,12}['’]")
# 회기 중간의 인사(r2 P6: 매 턴 "안녕하세요,"로 시작). 첫 턴이 아니면 뗀다
GREET_RE = re.compile(r"^(안녕하세요|안녕하십니까)[,.!]?\s*(상담(자|사)?\s*(님|선생님)[,.!]?\s*)?")
# 해요체 카드에서 반말 맞장구로 시작("응...", "어, 그래")
BANMAL_START = re.compile(r"^(응|어|그래|아니)\s*[,.…!]|^(응|어)$")
# 자기 배우자를 높여 부르는 말(r2 P6 "아내분께서"). 내담자 대사라 자기 가족이다
SPOUSE_HON = [("아내분께서", "아내가"), ("남편분께서", "남편이"), ("아내분이", "아내가"), ("남편분이", "남편이"),
              ("아내분은", "아내는"), ("남편분은", "남편은"), ("아내분을", "아내를"), ("남편분을", "남편을"),
              ("아내분께", "아내한테"), ("남편분께", "남편한테"), ("아내분", "아내"), ("남편분", "남편")]
THANKS_RE = re.compile(r"(도와|들어|말씀해)\s*주셔서\s*(정말\s*|너무\s*)?(감사|고맙)|말씀\s*감사")
# 마크다운 강조·목록 기호(작은 모델이 대사를 **…**로 감싸거나 '**내담자:**'로 시작함, 2026-11-21 실측)
MARKDOWN = re.compile(r"\*\*|\*(?=\S)|(?<=\S)\*|__|^#+\s*|^\s*[-*•]\s+", re.M)
# 대사 대신 해설을 씀: "내담자의 반응은 다음과 같습니다", "상담자는 잠시 침묵을 지키며"
NARRATION_RE = re.compile(r"내담자|다음과\s*같(습니다|을\s*수|이)|반응합니다|진행할\s*수\s*있습니다|"
                          r"상담(자|사)(는|가|의)\s*\S*\s*(제안|질문|말|침묵|공감|하자|파악)|파악해\s*보겠습니다")
PAREN = re.compile(r"\s*[\(（][^\)）]{1,40}[\)）]")
# 말 시작(첫 어절)과 상투 표현. 같은 시작이 이어지거나 같은 상투 표현이 되풀이되면 기계처럼 들린다(11/21 c1: P2 25턴 중 14턴 '그냥요', P6 24턴 '네,')
STOCK = {"말하고 나니": r"(말|얘기|이야기)(을|를)?\s*(하고\s*나니|하니까|하다\s*보니|꺼내고\s*나니)", "도움이 되나": r"도움이\s*(돼|되)", "왜 물어": r"왜\s*(그걸\s*|그런\s*걸\s*)?물어",
         "다들 그 정도": r"다들\s*(이|그)\s*정도", "덜 답답": r"덜\s*(답답|무거|막히|힘들|조이)|한결|좀\s*(나아|낫|편해)", "어깨가 내려감": r"어깨.{0,12}(내려|가벼|풀리|풀린|빠지|빠진|빠졌)",
         "그래서 좀…": r"(그래서|그냥)\s*좀\s*[.…]*$|좀\s*…$|그런\s*느낌\?$",
         "숨이 쉬어짐": r"숨(이|통이).{0,8}(쉬어|트이|트여|길게)|한시름"}
STOCK_RE = {k: re.compile(v) for k, v in STOCK.items()}


def opener(text: str) -> str:
    """대사의 첫 어절(문장 부호 뺌). '그냥요,', '네,', '음…'"""
    t = text.strip()
    if not t:
        return ""
    w = t.split()[0]
    return re.sub(r"[,.…!?~\s]+$", "", w)


FILLER_RE = re.compile(r"^\s*(네|예|그냥요|그냥|음|아|글쎄요|뭐)[,.…!\s]+")
# 상담자 말을 되묻는 첫마디('지금 기분이요?', '마음에 걸리는 거요?'). 11/26 실제 AI 회기 P7: 26턴 중 10턴이 이렇게 시작했다
ECHO_Q = re.compile(r"^\s*([^.?!…\s][^.?!…]{0,13}?)(이)?요\?")


def strip_echo(text: str) -> str:
    """'마음에 걸리는 거요? 그 부분은 좀…' → '그 부분은 좀…'. 뒤에 할 말이 없으면 그대로 둔다."""
    m = ECHO_Q.match(text)
    if not m:
        return text
    rest = text[m.end():].strip()
    return rest if len(rest.replace(" ", "")) >= 8 else text


def strip_opener(text: str) -> str:
    """첫 어절이 맞장구·머뭇거림 말이면 떼어 낸다(뒤에 할 말이 있을 때만)."""
    m = FILLER_RE.match(text)
    if m and len(text) - m.end() >= 6:
        rest = text[m.end():].strip()
        return rest[0].upper() + rest[1:] if rest else text
    return text


RELIEF = ("말하고 나니", "덜 답답", "어깨가 내려감", "숨이 쉬어짐")      # 상담이 벌써 도움이 됐다는 말. 실제 내담자 말의 0.2%인데 우리 대사는 6~18%였다(11/26)
FADE_RE = re.compile(r"[,\s]*(?:(?:그래서|그냥|근데)\s*)?좀\s*[.…]*$|[,\s]*그런\s*느낌\?$")
LEAD_RE = re.compile(r"^\s*(그게요|그게|사실은요|사실은|있잖아요)[,.…\s]+")
YES_RE = re.compile(r"^\s*(네|예)[,.…!\s]+")
MAYBE_RE = re.compile(r"(?<![가-힣])아마(도)?\s+(?=\S)")


def _drop_fade(text: str) -> str:
    """말끝의 ', 그래서 좀…'을 뗀다. 떼고 나서 말이 안 되면 그대로 둔다."""
    body = FADE_RE.sub("", text).rstrip(" ,.…")
    if body == text.rstrip(" ,.…") or len(body) < 8:
        return text
    if re.search(r"(요|니다|죠|까)$", body):
        return body + "."
    if re.search(r"((?<!에)서|는데|니까|거든|고)$", body):
        return body + "요."
    if body.endswith("라"):
        return body + "서요."
    if re.search(r"(?<![가-힣])\S+[는은]$", body) and "느낌" in text[-8:]:
        return body + " 느낌이에요."
    return text


# 실제 상담 내담자 말에서 '어제·지난주'는 2.0%인데 불안 카드는 12턴 중 5턴이 "어제도"로 시작했다(11/26)
WHEN_RE = re.compile(r"(^|(?<=[.?!…,]\s))(어제도?|그저께도?|지난\s*주에?도?|지난\s*주말에?도?|며칠\s*전에?도?)\s+(?=[가-힣])")
WHEN_ANY = re.compile(r"어제|그저께|지난\s*주|며칠\s*전")
# "이거 흔한 거 맞죠?" 같은 안심 구하기. 불안한 사람의 특징이지만 거의 매 턴이면 기계 같다
REASSURE_RE = re.compile(r"(맞죠|거죠|거겠죠|건가요|걸까요|괜찮은가요|이상한가요|정상인가요)\s*\?$")
SAYHARD_RE = re.compile(r"(?:(?:그리고|근데)\s*)?(?:이건|이게|그걸|이런\s*걸|이걸|그게)?\s*말\s*(?:씀\s*드리|하)(?:기가|기|는\s*게)\s*좀\s*그런데(?:요)?[,…\s]*")


def _own_echo(text: str) -> str:
    """한 대사 안에서 같은 이야기를 되풀이한 문장을 뺀다("기억이 안 났어요 … 그런데 다음 날 그 기억이 잘 안 났어요")."""
    sents = [s.text for s in segment.split(text)]
    if len(sents) < 2:
        return text
    kept, words = [], []
    for s in sents:
        w = segment.content_words(s)
        if len(w) >= 3 and any(len(w & o) / len(w) >= 0.6 for o in words):
            continue
        kept.append(s)
        words.append(w)
    return " ".join(kept) if len(kept) < len(sents) else text


def relief(text: str) -> bool:
    return bool(stock_phrases(text) & set(RELIEF))


def tidy(text: str, used: list[str], counselor_text: str = "", act: str | None = None, phase: str = "") -> str:
    """같은 버릇이 되풀이되지 않게 대사를 다듬는다(다시 쓰지 않고 낱말만 뗀다). 실제 상담 내담자 말 1만 9천 개와 견줘
    우리 대사에 훨씬 잦던 것: '네,'로 시작 45% 대 8%, '그게요'로 시작 36% 대 0%, '그래서 좀…' 9~18% 대 0%, '아마' 3~12% 대 1.4%(11/26)."""
    def keep(new: str) -> str:
        return new if len(new.strip()) >= 6 else text
    if any(LEAD_RE.match(t) for t in used[-5:]):
        text = keep(LEAD_RE.sub("", text, count=1))
    if LEAD_RE.match(text) and any("그게요" in t for t in used):
        text = keep(LEAD_RE.sub("", text, count=1))
    text = re.sub(r"(?<=[가-힣]\s)그게요,\s*", "", text)
    text = re.sub(r"^(네|예),\s*아니(에요|요)[.…\s]*", r"아니\2. ", text)
    if any(WHEN_ANY.search(t) for t in used[-6:]):
        text = keep(WHEN_RE.sub(lambda m: m.group(1) if act != "disclose" or m.group(2) in ("어제", "어제도") else m.group(0), text))
    if any(SAYHARD_RE.search(t) for t in used):
        text = keep(SAYHARD_RE.sub("", text))
    if act != "ask_back" and REASSURE_RE.search(text) and any(REASSURE_RE.search(t) for t in used[-2:]):
        rest = " ".join(s.text for s in segment.split(text)[:-1])
        if len(rest.replace(" ", "")) >= 12:
            text = rest
    text = _own_echo(text)
    yes_no = counselor_text.rstrip().endswith("?") or re.search(r"(나요|까요|세요)[.]*$", counselor_text.rstrip())
    if not yes_no and any(YES_RE.match(t) or t.strip(" .…") in ("네", "예") for t in used[-2:]):
        text = keep(YES_RE.sub("", text, count=1))
    if any("아마" in t for t in used[-8:]):
        text = keep(MAYBE_RE.sub("", text))
    if FADE_RE.search(text.rstrip()):
        text = _drop_fade(text.rstrip())
    # 벌써 나아졌다는 말은 마무리에서만, 한 회기에 한 번만. 다른 문장이 남으면 그 문장만 뺀다
    if relief(text) and (any(relief(t) for t in used) or not (act == "close" or phase in ("전2", "결"))):
        rest = " ".join(s.text for s in segment.split(text) if not relief(s.text))
        if len(rest.replace(" ", "")) >= 8:
            text = rest
    text = re.sub(r"[,，]\s*$", "." if re.search(r"(요|니다|죠|까)[,，]\s*$", text) else "…", text.rstrip())      # 쉼표로 끝난 대사
    return text


def stock_phrases(text: str) -> set[str]:
    """대사에 든 상투 표현의 이름들."""
    return {k for k, r in STOCK_RE.items() if r.search(text)}


def retold(text: str, older: list[str], counselor_text: str, min_words: int = 4, ratio: float = 0.6) -> bool:
    """이미 한 이야기를 다시 하는가: 이번 대사의 내용어 60% 이상이 예전 대사 하나에 있고, 상담자가 그 낱말로 묻지 않았다.
    (11/21 c1: '태호랑 회식 2차' 일화를 한 회기에 3번) — 다시 물었을 때 같은 답은 일관성이라 막지 않는다."""
    cw = segment.content_words(text)
    if len(cw) < min_words:
        return False
    asked = segment.content_words(counselor_text)
    olds = [segment.content_words(o) for o in older]
    # 한 대사에 예전 일화와 새 말이 섞여 있으면 전체로는 60%가 안 된다. 문장마다도 본다(11/26: '태호랑 회식 2차'를 두 번)
    for part in [cw] + [w for w in (segment.content_words(s.text) for s in segment.split(text)) if len(w) >= min_words]:
        for o in olds:
            shared = part & o
            if len(shared) / len(part) >= ratio and not (shared & asked):
                return True
    return False


# 같은 말을 바로 이어 두 번 쓴 것("그냥 그냥", "좀 좀"). 실제 AI 회기에서 나왔다(11/26). 쉼표로 끊은 머뭇거림("그냥, 그냥")은 둔다
DOUBLED_RE = re.compile(r"(?<![가-힣])(그냥|진짜|좀|너무|자꾸|계속|정말|막|되게|약간|사실|근데|그래서|그런데|다시|이미|아직)(\s+\1)+(?![가-힣])")
META_OPEN_RE = re.compile(r"^(네|예|음)?[,.…\s]*(그럼\s*)?(좀\s*)?(더\s*)?(말해|얘기해|이야기해|말씀드려)\s*(볼게요|드릴게요)[.!…]?\s*")
VOCATIVE_RE = re.compile(r"^(상담(자|사)\s*)?(님|선생님)\s*[,，…]?\s*|^상담(자|사)님\s*[,，…]?\s*")


def _plan_fragments() -> list[str]:
    from ..rules.client_plan import MODE_GUIDE
    out = ["자세한 사정은 말하지", "스치듯 꺼내", "이 줄은 대사에", "자기 말로 처음", "아직 말할 마음이 없다", "털어놓을 내용",
           "이유는 말하지 않고", "앞뒤가 맞게", "이 내용 하나만", "그다음 이야기는", "물은 것에 먼저", "이번 행동대로", "방금 한 말에서 이어", "생활에서 어떻게 나타나", "나아졌다는 말은"]
    from ..rules.session_arc import GUIDE as ARC_GUIDE, PASSIVE, REPEAT
    for g in list(MODE_GUIDE.values()) + list(ARC_GUIDE.values()) + [PASSIVE, REPEAT]:
        out += [p.strip()[:12] for p in g.split(".") if len(p.strip()) >= 12]
    return out


@dataclass
class PostResult:
    text: str
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


# 반말 어미(해요체 카드에서 문장 끝이 이것이면 재생성). '…', '?' 앞의 '요'가 있으면 존댓말
BANMAL_END = re.compile(r"((어|아|야|지|냐|니|거든|잖아|는데|했어|할래|줘|해)|(?<!니)다)[.!?…~]*$")   # 끝의 -다는 해라체(…무섭다.)
POLITE_END = re.compile(r"(요|니다|니까|죠|세요|셔요|까요)[.!?…~]*$|^…+$")


def _ngrams(t: str, n: int = 3) -> set[str]:
    t = re.sub(r"\s+", "", t)
    return {t[i:i + n] for i in range(max(0, len(t) - n + 1))}


def repetition(text: str, recent: list[str]) -> float:
    """직전 내담자 대사들과의 글자 3-그램 자카드 유사도 최댓값."""
    a = _ngrams(text)
    if not a:
        return 0.0
    return max((len(a & _ngrams(r)) / len(a | _ngrams(r)) for r in recent if r), default=0.0)


def clean(raw: str, max_sentences: int, extra_forbidden: list[str] | None = None, speech: str = "haeyo",
          recent: list[str] | None = None, max_chars: int | None = None, allow_thanks: bool = True) -> PostResult:
    problems: list[str] = []
    text = MARKDOWN.sub("", raw).strip()
    # 상담자 말을 한 번 따라 쓰고 답한 경우: 마지막 '내담자:' 뒤만 남긴다
    if re.match(r"\s*(상담자|상담사)\s*[:：]", text) and re.search(r"내담자\s*[:：]", text):
        text = re.split(r"\s*내담자\s*[:：]\s*", text)[-1]
    text = PREFIX.sub("", text)
    m = QUOTE_WRAP.match(text)
    if m:
        text = m.group(1)
    text = STAGE_DIR.sub("", text)
    # 내담자는 괄호로 말하지 않는다. 카드의 생활 세부 메모('(이용권 끊어 놓고 2주째 안 감)')가 그대로 새어 나온 적이 있다(11/21 c1 P2)
    text = PAREN.sub("", text)
    if EMOJI.search(text):
        text = EMOJI.sub("", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = DOUBLED_RE.sub(r"\1", text)
    # 여러 줄이면 첫 단락만(상담사 대사까지 이어 쓰는 경우)
    if re.search(r"\s내담자\s*[:：]", text):          # "상담자: … 내담자: …"를 한 번에 쓴 경우 마지막 내담자 대사만
        text = re.split(r"\s*내담자\s*[:：]\s*", text)[-1]
    text = re.split(r"\s*(?:상담사|상담자|Counselor)\s*[:：]", text)[0].strip()
    # 계획 지시문이 새어 나오면 그 뒤를 버린다
    text = re.sub(r"\(다시 쓰기[^)]*\)|\(지시[^)]*\)|\[(반응 방식|털어놓을 내용|살짝 비칠 화제|길이|이미 말한 것)[^\]]*\].*$", "", text).strip()
    if recent:
        text = GREET_RE.sub("", text).strip()
    for a, b in SPOUSE_HON:
        text = text.replace(a, b)
    # "상담자님,"으로 여는 말은 3턴에 한 번까지. 더 잦으면 부르는 말만 뗀다(재생성까지 할 일은 아니다)
    if recent and VOCATIVE_RE.match(text) and any(VOCATIVE_RE.match(r or "") for r in recent[-2:]):
        text = VOCATIVE_RE.sub("", text, count=1).strip()
    # "네, 좀 더 말해 볼게요." 같은 진행 맞장구로 여는 말은 떼고 바로 이야기로 들어간다(뒤에 할 말이 있을 때만).
    # 상담 연습 기록에서 같은 첫 문장이 회기마다 되풀이돼 비서처럼 들렸다(11/21 c1 P1: 공감 대본에서 3번)
    m = META_OPEN_RE.match(text)
    if m and len(text) - m.end() >= 8:
        text = text[m.end():].strip()
    if not text:
        problems.append("empty")
        return PostResult(text, problems)
    if NARRATION_RE.search(text):
        problems.append("narration")
    if CARD_LEAK_RE.search(text):
        problems.append("plan_leak")
    if ASSIST_RE.search(text) or (not allow_thanks and THANKS_RE.search(text)):
        problems.append("assistant_tone")
    for w in DIAGNOSIS + (extra_forbidden or []):
        if w and w in text:
            problems.append(f"forbidden:{w}")
    if ROLE_BREAK_RE.search(text):
        problems.append("role_break")
    if any(frag in text for frag in _plan_fragments()):
        problems.append("plan_leak")        # 계획 지시문을 대사로 옮겨 씀
    if [w for w in LATIN_WORD.findall(text) if not w.isupper()]:      # TV·PC 같은 약어는 괜찮다(r2: mostly, Then)
        problems.append("latin_mix")
    sents = [s.text for s in segment.split(text)]
    if len(sents) > max_sentences:
        sents = sents[:max_sentences]
        text = " ".join(sents)
    if max_chars and len(text.replace(" ", "")) > max_chars and len(sents) > 1:
        while len(sents) > 1 and len(" ".join(sents).replace(" ", "")) > max_chars:
            sents = sents[:-1]                     # 문장 경계에서 자른다(04 §7.4)
        text = " ".join(sents)
    if speech in ("haeyo", "hapsyo"):
        impolite = [x for x in sents if BANMAL_END.search(x.strip()) and not POLITE_END.search(x.strip())]
        if impolite or BANMAL_START.match(text):
            problems.append("banmal")
    if recent and repetition(text, recent) >= 0.7 and len(text) > 8:
        problems.append("repeat")
    elif recent and len(text) <= 8 and text.strip(" .…") in {r.strip(" .…") for r in recent[-3:] if r}:
        problems.append("repeat")            # 짧은 말도 직전 3턴과 똑같으면(r2 P2: "그냥요."가 네 번)
    return PostResult(text, problems)


def hidden_leak(text: str, pending: list[list[str]]) -> bool:
    """공개가 허용되지 않은 숨긴 정보가 새어 나왔는지(정보 하나의 표지가 모두 들어 있으면)."""
    return any(kws and all(k in text for k in kws) for kws in pending)
