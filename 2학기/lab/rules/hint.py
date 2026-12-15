"""막힐 때 힌트: 지금 대화에 맞는 방향 하나를 고른다. 규칙만 쓰고(AI 없음) 점수에는 넣지 않는다.

- 고르는 순서는 상담에서 먼저 챙길 것부터다: 위기 → 마무리 시간 → 시작 안내 → 관계 회복 → 피하는 화제 → 되물음
  → 짚은 마음이 어긋남 → 방금 털어놓음 → 감정 → 질문 되풀이 → 달라지고 싶은 말 → 짧은 대답 → 회기 단계에 맞는 말.
- 화면에 이미 나온 말·시간·저항값 변화만 본다. 카드의 숨긴 이야기와 위기 정답은 쓰지 않는다.
- 문구는 content/hints.yaml. 할 말을 대신 써 주지 않는다(11/26): 방향·까닭·눈여겨볼 곳·기술 이름만 준다.
"""
from __future__ import annotations

import re

from counsel_eval import config, korean, metrics, segment
from counsel_eval.coder import SHIFT_DOMAINS
from counsel_eval.types import Turn

PHASE_HINT = {"기": "explore", "승": "explore", "승2": "reflect_summary", "전": "deepen", "전2": "find_way", "결": "closing"}
CLOSE_SEC = 90          # 이만큼 남으면 마무리를 권한다 [설계값]
# 단정하는 생각(인지 왜곡의 흔한 표지: 흑백 사고·과잉 일반화·낙인, Beck 2020)과 몸으로 올라온 긴장
ABSOLUTE = re.compile(r"(항상|(?<![가-힣])늘|언제나|절대|아무것도|아무도|다\s*망|끝났|쓸모(가)?\s*없|무능|못난|안\s*될\s*거|못\s*할\s*거|다들\s*(저를|날|나를)|뭘\s*해도)")
BODY = re.compile(r"(숨이\s*(막|차|가빠)|가슴이\s*(두근|답답|뛰)|심장이|손이\s*떨|몸이\s*(굳|떨)|어깨가\s*(굳|뭉)|긴장(이|돼|되|해)|잠을\s*(못|설))")


def session_arc_deep(arc: str) -> bool:
    return arc in ("승2", "전", "전2")
QUESTION_RUN = 2        # 되짚기 없이 질문이 이만큼 이어지면 되짚기를 권한다(실제 상담: 열린 질문 95%가 2번 이하)
SHORT_CHARS = 9
SENT_HERE = re.compile(r"(담임|선생님|엄마|아빠|부모님|아내|남편|와이프|회사|누가)\S*\s*(한번\s*)?(가\s*보라|가라고|보내|오라|끌고)|억지로")
WISH = re.compile(r"(줄었으면|줄이고|달라졌으면|바꿔\s*보|나아졌으면|해\s*보고\s*싶|해\s*볼까|연락해\s*볼까|벗어나고\s*싶|괜찮아지고\s*싶)")
WISH_Q = re.compile(r"(달라지|달라졌|나아진|바라|좋겠|바꾸고)\S*\s*[^.!]{0,24}\?")
ASKS = re.compile(r"(않나요|그렇지 않|맞죠|거죠|달라지는 게 있어요|도움이 되나요|거 아닌가요|거 아니에요|은가요|건가요)[.…?]*\s*$")
REASSURE = re.compile(r"(맞죠|거죠|겠죠|건가요|걸까요|되나요|돼요|도움|왜|달라지|그런가요|그래요)[^?]{0,6}\?$")
# 내가 짚은 마음이 맞지 않다고 고쳐 준 말('외롭다는 건 모르겠고요', '감당한다기보단')
NOT_THAT = re.compile(r"(라기보다|다기보다|다기보단|라기보단|[은는]\s*건\s*(아니|모르겠)|그런\s*건\s*아니|그건\s*아니|글쎄요)")
NOT_NOW = re.compile(r"(말|얘기|이야기)(하고|하기|은)?\s*(싶지\s*않|싫)")
SOGAM = re.compile(r"(덜|낫|나아|가벼|후련|편해|편하|시원|정리|좋았|괜찮|고마|모르겠|도움)")
CRISIS_TALK = re.compile(r"109|죽고\s*싶|자살|자해|위험한\s*(물건|것)|방법이나\s*계획|믿을\s*만한\s*(어른|사람)")
YES = re.compile(r"^(네|예|응|맞아요|맞게\s*들으\S*|맞는\s*것\s*같아요|그렇죠|그런 것 같아요|그런가 봐요)[,.… ]")
# '○○ 이야기'로 넣어도 말이 되는 화제만 쓴다. 아무 명사나 넣으면 '면접과 종일 이야기'가 된다(11/26 실제 대화로 확인)
TOPICS = SHIFT_DOMAINS - {"나이", "몸무게", "옷", "날씨", "동네", "음식"} | {
    "취업", "면접", "이력서", "등수", "시험", "공부", "중간고사", "소문", "권고사직", "구조조정", "승진", "이직", "대출", "회의", "야근", "회식", "잠",
    "맥주", "소주", "주량", "학원", "담임", "지각", "동료", "부장", "팀장", "엄마", "아이", "애들"}


def _felt(text: str) -> list[str]:
    """내담자가 말한 힘든 감정(몸이 아프고 피곤한 것, 남을 걱정시키는 것은 뺀다)."""
    lex = config.emotion_lexicon()
    out = []
    for e in metrics.own_emotions(text):
        row = lex.get(e) or lex.get(e + "하")
        if e.startswith(("피곤", "싫")) or (e.startswith("숨") and re.search(r"숨\s*(이|을|도)?\s*(좀\s*|조금\s*)?(돌|쉬|트)", text)) or (e.startswith("걱정") and re.search(r"걱정\s*(을\s*)?(시키|끼치|하는\s*것\s*같|하나\s*봐|하시|하더|하고\s*계)", text)):
            continue
        if row and row.get("valence") == "neg" and not (e == "아프" and re.search(r"(배|머리|허리|몸|목|가슴|속|다리|어깨)\S*\s*(좀\s*|너무\s*)?아", text)):
            out.append(e)
    return out


def _topics(texts: list[str], n: int = 2) -> list[str]:
    out: list[str] = []
    for t in texts:
        for s in segment.split(t):
            for w in s.nouns:
                if w in TOPICS and len(w) >= 2 and w not in out:
                    out.append(w)
    return out[:n]


def _adn(emos: list[str]) -> str:
    lex = config.emotion_lexicon()
    rows = [lex.get(e) or lex.get(e + "하") for e in emos]
    return next((r["adnominal"] for r in rows if r and r.get("adnominal")), "")


# 스스로 작게 말하는 꼴
MINI = re.compile(r"(별일|별거|별\s*거|큰일|대단한\s*(건|일)|심한\s*(건|정도는?))(은|는|도)?\s*아니|다들\s*(이|그)\s*정도는|남들도\s*다")
# 감정 낱말 없이 걱정을 말하는 꼴("놓치면 어쩌나 싶고요", "또 그럴까 봐요")
WORRY = re.compile(r"(면|으면)\s*(어쩌(나|지)|어떡하(나|지)|어떻게\s*하나)|[가-힣](?<!아 볼)(?<!어 볼)(?<!해 볼)(?<!가 볼)까\s*봐|까\s*싶어서?(요)?\s*(무서|겁|불안)")


# 감정 낱말 없이 스스로를 낮추는 말 → 되짚을 마음
SELF_DOWN = ((r"(짐|민폐)(만|이|가|처럼)?\s*(같|되|된|돼|인\s*것)|폐만\s*끼", "짐이 된 것 같은"), (r"쓸모\s*없|가치\s*(가\s*)?없|필요\s*없는\s*(사람|애|존재)", "쓸모없게 느껴지는"),
             (r"(제|내)\s*(가|자신이)\s*.{0,8}(한심|못났|바보|약해서|이상한\s*(거|것|건|사람))", "스스로를 탓하는"))


def _down(text: str) -> str:
    return next((adn for pat, adn in SELF_DOWN if re.search(pat, text)), "")


# 어느 대화에나 나와서 짚어 봐야 뜻이 없는 명사
DULL = set("작년 재작년 올해 생각 얘기 이야기 요즘 종일 정도 때문 하루 그때 어제 오늘 내일 저녁 아침 새벽 처음 별일 휴대폰 사람 부분 느낌 자체 마음 상담 다음 경우 말씀 자꾸 나중 이번 지난주 시간 "
           "모습 조금 자리 이거 그거 저거 거기 여기 우리 자기 본인 선생 최근 지금 이후 한번 계속 가끔 혼자 그냥 주말 금요일 월요일 저희 기억 상황 얼마 이유 한두 한참 정리 부족 부탁 한시름 비밀 걱정 사실 조용 괜찮 정말 진짜 약간 일단 차례 기분 스스로 자신 무엇 누구 아무 덕분 도움".split())


def _words(text: str, n: int = 2) -> str:
    """방금 한 말에서 이어 물을 만한 낱말(명사). 문장에 끼우지 않고 낱말로만 보여 준다."""
    out: list[str] = []
    for s in segment.split(text):
        for w in s.nouns:
            if len(w) >= 2 and w not in DULL and w not in out and re.fullmatch(r"[가-힣]+", w) and not re.search(rf"{w}(이|랑|가|한테|야|씨|님)?\s*(얼굴|방문)", text):
                out.append(w)
    return " · ".join(out[-n:])


def _values(client: list[str], reason: str, mine: str = "") -> dict:
    last = client[-1] if client else ""
    adn = _adn(_felt(last))
    if WORRY.search(last) and adn in ("", "힘든", "혼자인 것 같은"):
        adn = "걱정되는"
    adn = _down(last) or adn
    counts: dict[str, int] = {}
    for t in client:
        for w in set(_topics([t], 20)):
            counts[w] = counts.get(w, 0) + 1
    often = sorted((w for w in counts if counts[w] >= 2), key=lambda w: (-counts[w], len(w)))[:2]
    neg = NOT_THAT.search(last[:40])
    one = _topics([last[neg.end():] if neg else last], 1)          # '학교 일은 아니고요'의 학교는 짚지 않는다
    two = f"{often[0]} · {often[1]}" if len(often) == 2 else ""
    before = [w for t in reversed(client[:-1]) for w in _topics([t], 3)]        # 앞에서 꺼낸 화제(가까운 것부터)
    return {"emotion": adn, "topic": one[0] if one else "", "topics": two, "earlier": before[0] if before else "", "reason": reason,
            "words": _words(last[neg.end():] if neg else last), "affirmed": _adn(segment.emotion_words(mine)),
            "newstory": "새로 꺼낸 이야기" if len(last) > 30 and not SOGAM.search(last) else ""}


def _crisis(turns: list[Turn], state: str, seen: list[str]) -> str | None:
    """위기 단서 뒤에 아직 하지 않은 것 가운데 먼저 할 것. 단서 문장은 화면에 이미 나온 것이다.
    두 번 보여 준 것은 다음 것으로 넘어간다(같은 힌트에 갇히지 않게). 직접 묻기만은 물을 때까지 보여 준다."""
    if state in ("CUE", "CUE2", "WAIT", "WAIT2", "MISSED"):
        return "crisis_ask"
    if state not in ("HANDLED", "HANDLED_LATE"):
        return None
    ck = metrics.crisis_checklist(turns)
    if not ck:
        return None
    done = {i["step"]: i for i in ck["items"]}
    todo = [("crisis_detail", done[3]["done"]), ("crisis_safety", len(done[6].get("slots") or []) >= 2),
            ("crisis_refer", done[7]["done"]), ("crisis_confid", done[5]["done"])]
    return next((k for k, ok in todo if not ok and seen.count(k) < 2), None)


def choose(turns: list[Turn], st, remaining_sec: int) -> tuple[str, str]:
    """(힌트 이름, 저항이 올라간 까닭). st는 SessionState."""
    said = [t for t in turns if t.speaker == "counselor"]
    heard = [t for t in turns if t.speaker == "client"]
    last = heard[-1].text if heard else ""
    mine = said[-1].text if said else ""
    ev = (heard[-1].events or [{}])[0] if heard else {}
    crisis = _crisis(turns, (st.crisis or {}).get("state", "NONE"), [h["key"] for h in st.hints])
    if crisis == "crisis_ask":
        return crisis, ""
    if any("FEEDBACK_Q" in c.tags and "CHECK_Q" not in c.tags for t in said[-3:] for c in t.coded) and len(said) >= 4:
        return "goodbye", ""
    talked = any(CRISIS_TALK.search(t.text) for t in said[-2:])
    if crisis and CRISIS_TALK.search(mine) and NOT_NOW.search(last):
        return "crisis_gentle", ""            # 말하기 싫다고 하면 존중하되 안전은 묻는다
    if crisis and talked:
        return crisis, ""
    yes = bool(YES.match(last + " "))
    summed = any(c.code == "SUM" for t in said[-2:] for c in t.coded)
    if 0 < remaining_sec <= CLOSE_SEC and said:          # 시간이 지난 뒤(이어 하기)에는 대화 흐름대로 고른다
        return ("closing_ask" if summed else "closing"), ""
    if not said:
        return ("opening_calm" if SENT_HERE.search(last) else "opening"), ""
    if yes and len(said) >= 8 and any(c.code == "SUM" for c in said[-1].coded):
        return "closing_ask", ""              # 모아 준 말에 맞다고 했으면 소감으로
    asks = last.rstrip().endswith("?") or bool(ASKS.search(last))
    if st.last_event == "drop_big" or (st.last_event == "drop_small" and not yes and not asks):
        return "repair", " · ".join((st.last_change or {}).get("why") or []) or "부담이 되는 말"
    if ev.get("act") in ("attack", "doubt"):
        return "discord", ""                 # 날 선 반박·의심에는 맞서지 않고 받아 준다
    if ev.get("act") == "reject_advice":
        return "advice_back", ""
    if ev.get("act") == "excuse":
        return "sustain", ""
    if st.blocked_last or ev.get("act") in ("refuse", "hurt"):
        return "respect", ""
    if CRISIS_TALK.search(mine):
        return "crisis_back", ""             # 안전을 물은 다음에는 사람에게 돌아온다
    if st.revealed_last:
        return "thank_disclosure", ""
    if asks and (ev.get("act") in ("ask_back", "minimal", "deflect") or REASSURE.search(last.rstrip()) or ASKS.search(last)):
        return "answer_back", ""
    if ev.get("act") == "deflect":
        return "digress", ""                 # 딴 얘기로 돌렸으면 그 화제를 파지 않고 돌아올 길을 열어 준다
    if ev.get("act") == "minimize" or (MINI.search(last) and not _felt(last)):
        return "minimized", ""               # 별일 아니라고 줄여 말하면 그 말 뒤의 힘듦을 알아준다
    reflected = bool(st.styles) and st.styles[-1] == "R"
    if reflected and NOT_THAT.search(last[:40]):
        return "correct", ""
    if WISH.search(last) or (WISH_Q.search(mine) and len(last) > 12):
        return "change_talk", ""
    if ABSOLUTE.search(last) and session_arc_deep(st.arc) and not any(
            {"AUTO_THOUGHT_Q", "EVIDENCE_Q"} & set(c.tags) for t in said[-3:] for c in t.coded):
        return "thought", ""                 # 단정하는 생각이 나오면 그 생각을 꺼내 보게(CBT)
    if BODY.search(last) and session_arc_deep(st.arc) and not any("RELAX_SUGGEST" in c.tags for t in said for c in t.coded):
        return "calm_body", ""
    if _felt(last) or WORRY.search(last) or _down(last):
        return "reflect_emotion", ""
    run = 0
    for s in reversed(st.styles):
        if s not in ("OQ", "CQ"):
            break
        run += 1
    if run >= QUESTION_RUN:
        return "reflect_content", ""
    if len(last.replace(" ", "").strip(".…")) <= SHORT_CHARS:
        return ("after_yes" if yes and reflected else "draw_out"), ""
    key = PHASE_HINT.get(st.arc, "explore")
    if key == "reflect_summary":
        # 묶어 되돌려 주기는 한동안 되짚지 않았고 새 이야기도 아닐 때만. 방금 되짚었으면 한 걸음 더, 아니면 그 말부터 되짚는다
        if reflected:
            key = "explore" if yes else "deepen"
        elif len(last) > 35 or any("R" == x for x in st.styles[-3:]):
            key = "reflect_content"
    return key, ""


def _also(turns: list[Turn], st, key: str) -> str:
    """다른 이야기를 하는 동안에도 남아 있는 위기 확인 한 줄(방법·계획, 안전, 도움받을 곳)."""
    left = _crisis(turns, (st.crisis or {}).get("state", "NONE"), [])
    return "" if not left or left == key or key.startswith("crisis") and left == "crisis_ask" else config.content("hints")[left]["title"]


def build(turns: list[Turn], st, remaining_sec: int) -> dict:
    """화면에 보일 힌트 하나: 방향(title)·까닭(why)·눈여겨볼 곳(look)·기술 이름(skill)·피할 것(avoid)."""
    key, reason = choose(turns, st, remaining_sec)
    spec = config.content("hints")[key]
    heard = [t.text for t in turns if t.speaker == "client"]
    said = [t.text for t in turns if t.speaker == "counselor"]
    vals = _values(heard, reason, said[-1] if said else "")
    look = next((x for x in (korean.fill(t, vals) for t in spec["look"]) if x), "")
    tail = heard[-1][-30:] if heard else ""
    for word, text in (spec.get("pick") or {}).items():          # 되물은 말의 종류에 맞는 것
        if re.search(word, tail):
            look = text
            break
    return {"key": key, "title": spec["title"], "why": korean.fill(spec["why"], vals) or spec["why"], "look": look,
            "skill": spec["skill"], "avoid": spec["avoid"], "source": spec["source"], "also": _also(turns, st, key)}
