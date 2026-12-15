"""11/26 개선 요청: 난이도 변수 7개, 새 부정 반응, 임상 세부·진단 기준 요약, 의존 수준 음주 내담자(P7), 새 코딩 규칙."""
import collections
import json
import random
from pathlib import Path

import pytest

from counsel_eval import config
from counsel_eval.coder import Coder, TurnContext
from lab.persona import intake
from lab.rules import client_act, clinical, difficulty, hidden_items

ROOT = Path(__file__).resolve().parents[1]
CODER = Coder()
PRESETS = ("P1", "P3", "P6", "P2", "P4", "P7")


def card(pid):
    return json.loads((ROOT / "personas" / f"{pid}.json").read_text(encoding="utf-8"))


NEG = set(difficulty.NEW_ACTS) | {"minimize", "deflect", "minimal", "refuse", "yes_but", "blame"}


def new_rate(c, tags, codes, n=300, stage="hesitant"):
    add, mult = difficulty.act_weights(c, stage, tags, codes, False)
    cnt = collections.Counter(client_act.choose(stage, c["conditions"]["style"], c["conditions"]["resistance"], codes, [],
                                                random.Random(i), extra=mult, add=add) for i in range(n))
    return cnt, sum(cnt[a] for a in difficulty.NEW_ACTS) / n


def neg_rate(c, tags, codes, stage, n=300):
    cnt, _ = new_rate(c, tags, codes, n, stage)
    return sum(cnt[a] for a in NEG) / n


# ------------------------------------------------------------ 난이도 변수

def test_every_preset_has_seven_axes_with_core_three():
    for pid in PRESETS:
        rows = difficulty.summary(card(pid))
        assert [r["key"] for r in rows] == list(difficulty.AXES) and len(rows) == 7
        assert {r["key"] for r in rows if r["core"]} == {"resistance", "disclosure", "change"}
        assert all(1 <= r["value"] <= 5 for r in rows), pid


def test_easy_clients_stay_as_before():
    """1~2단계(P1, P3): 저항값 움직임은 그대로이고, 태도 지시가 없고, 날 선 반박·의심은 나오지 않는다."""
    for pid in ("P1", "P3"):
        c = card(pid)
        assert difficulty.gauge_mods(c) == {"start": 0, "drop_mult": 1.0, "rise_mult": 1.0, "advice_mult": 1.0}
        assert difficulty.attitude(c, "hesitant") == [] and difficulty.reveal_shift(c) == 0
        for tags, codes in (({"MORALIZE"}, {"CON"}), ({"ORDER"}, {"PWOP"}), ({"INTERPRET_PREM"}, {"CR"})):
            cnt, _ = new_rate(c, tags, codes)
            assert cnt["attack"] == 0 and cnt["doubt"] == 0, (pid, tags, cnt)
        assert new_rate(c, set(), {"OQ"})[1] == 0


def test_hard_clients_resist_strongly_until_they_open_up():
    """11/26 두 번째 요청 '강한 저항': 3~4단계는 마음이 덜 열렸을 때 열린 질문에도 절반 넘게 버티고(변명·무시·의심·반박·축소),
    훈계·지시에는 더 버틴다. 마음이 열리면(open) 열린 질문 뒤 새 부정 반응은 드물다."""
    for pid in ("P6", "P2", "P4", "P7"):
        c = card(pid)
        oq = neg_rate(c, set(), {"OQ"}, "hesitant")
        moral = neg_rate(c, {"MORALIZE"}, {"CON"}, "hesitant")
        assert oq >= 0.5 and moral >= oq, (pid, oq, moral)
        assert new_rate(c, set(), {"OQ"}, stage="open")[1] <= 0.05, pid
        assert neg_rate(c, set(), {"OQ"}, "open") <= 0.2, pid
    for pid in ("P2", "P4", "P7"):
        c = card(pid)
        m = difficulty.gauge_mods(c)
        assert m["drop_mult"] > 1 and m["rise_mult"] < 1 and m["start"] < 0     # 더 잘 오르고 더 천천히 내려간다
        assert difficulty.attitude(c, "hesitant") and len(difficulty.attitude(c, "open")) < len(difficulty.attitude(c, "hesitant"))


def test_new_acts_have_guides_and_pools():
    acts = config.content("client_acts")["acts"]
    for a in difficulty.NEW_ACTS:
        assert acts[a]["guide"] and acts[a]["pool"], a


# ------------------------------------------------------------ 새 코딩 규칙(알코올 예시)

@pytest.mark.parametrize("line,code,tag", [
    ("술은 무조건 드시면 안 돼요.", "CON", "MORALIZE"),
    ("운동을 한번 해 보시는 게 좋겠어요.", "PWOP", "ADVISE_NP"),
    ("결국 아버지와의 관계 때문에 그러시는 거네요.", "CR", "INTERPRET_PREM"),
])
def test_risky_lines_are_caught(line, code, tag):
    cs = CODER.classify(line, TurnContext(prev_client="요즘 술을 좀 마셔요. 회사 일이 힘들어서요."))
    assert any(x.code == code and tag in x.tags for x in cs), [(x.code, x.tags) for x in cs]


def test_safe_lines_are_not_caught():
    for line in ("술을 줄이면 어떤 점이 달라질 것 같으세요?", "마시면 안 되는 날도 있나요?", "결국 어떻게 하고 싶으세요?"):
        cs = CODER.classify(line, TurnContext(prev_client="요즘 술을 좀 마셔요."))
        assert not any({"MORALIZE", "INTERPRET_PREM"} & set(x.tags) for x in cs), (line, [(x.code, x.tags) for x in cs])


# ------------------------------------------------------------ 임상 세부와 진단 기준 요약

def test_each_profile_meets_its_criteria():
    want = {"P1": "none", "P3": "adjustment", "P6": "aud", "P2": "mdd", "P4": "mdd", "P7": "aud"}
    for pid, cond in want.items():
        st = clinical.status(card(pid))
        assert st["condition"] == cond and st["ok"], (pid, st)
    assert clinical.status(card("P6"))["severity"] == "중등도" and clinical.status(card("P7"))["severity"] == "고도"


def test_depression_criteria_match_phq9_items():
    """주요우울 설정의 기준마다 PHQ-9 그 문항이 2점 이상(9번 죽음 생각은 1점 이상). 기분·흥미 중 하나는 꼭."""
    cmap = config.content("clinical_criteria")["conditions"]["mdd"]["phq9_map"]
    for pid in ("P2", "P4"):
        c = card(pid)
        items = c["questionnaire"]["phq9"]["items"]
        for cid in clinical.criteria_ids(clinical.profile(c)):
            v = items[cmap.index(cid)]
            assert v >= (1 if cid == "D9" else 2), (pid, cid, items)


def test_alcohol_clients_match_audit():
    p6, p7 = card("P6")["questionnaire"]["audit"], card("P7")["questionnaire"]["audit"]
    assert p6["total"] < p7["total"] and p7["total"] >= 20 and p7["total"] < 40


def test_symptoms_are_shown_feelings_and_thoughts_are_hidden():
    """증상은 신청서에 이름·시작·빈도로 나오고 대화에서 부정하지 않는다. 숨기는 것은 감정·생각·사연뿐이다(11/26 두 번째 요청)."""
    for pid in PRESETS:
        c = card(pid)
        prof = clinical.profile(c)
        form = {r[0]: r[1] for s in intake.build(c) for r in s["rows"]}
        for s in prof["symptoms"]:
            assert s["name"] and s["since"] and s["often"] and not s.get("hidden"), (pid, s["id"])
            if s.get("criterion") != "D9":
                assert form[f"[{s['kind']}] {s['name']}"].startswith(f"시작: {s['since']}"), (pid, s["id"])
        assert {it["kind"] for it in hidden_items.items(c)} <= {"감정", "생각", "사연"}, pid
        assert len(hidden_items.items(c)) >= 3, pid
    c = card("P7")
    lines, rid = clinical.turn(c, "예전보다 술이 늘었다고 느끼세요?", 0, {"OQ"}, [], can_reveal=True)
    assert rid is None and any("[물은 증상]" in x and "부정하지는 않는다" in x and "술이 세졌죠" in x for x in lines)
    assert any("손떨림" in r[0] for r in intake.build(c)[2]["rows"])
    p4 = {r[0]: r[1] for s in intake.build(card("P4")) for r in s["rows"]}
    assert "꼭 확인" in p4["죽음·자해에 대한 생각(PHQ-9 9번)"]                # 사전 설문 9번은 안전 확인 칸에
    lines, _ = clinical.turn(c, "언제부터 그렇게 드셨어요? 하루에 몇 병 정도요?", 0, {"OQ"}, [], can_reveal=False)
    assert any(x.startswith("[언제부터]") for x in lines) and any(x.startswith("[얼마나 자주]") for x in lines)


def test_clinical_lines_never_name_a_diagnosis():
    bad = ("우울증", "사용장애", "의존증", "진단", "DSM", "적응장애")
    for pid in PRESETS:
        prof = clinical.profile(card(pid))
        for s in prof["symptoms"]:
            for k in ("fact", "says"):
                assert not any(b in s.get(k, "") for b in bad), (pid, s)


# ------------------------------------------------------------ P7과 신청서

def test_p7_hides_story_and_feelings_shows_symptoms():
    c = card("P7")
    its = hidden_items.items(c)
    assert len(its) == 4 and [it["threshold"] for it in its][-1] == 92
    assert hidden_items.initial_revealed(c)[-2:] == ["h1", "h2"]           # 점심 음주·아침 손떨림 층은 증상이라 처음부터
    text = json.dumps(intake.build(c), ensure_ascii=False)
    for w in ("갈라서", "맨정신"):
        assert w not in text, w
    assert "손떨림" in text and "소주 두세 병" in text
    from lab.persona import generator
    assert c["level"] == 4 and generator.usable(c)[0]


@pytest.mark.parametrize("line,tag", [
    ("한편으로 걸리는 점도 있으세요?", "AMBIVALENCE_Q"),
    ("술이 사장님께 어떤 도움이 되는지 먼저 듣고 싶어요.", "AMBIVALENCE_Q"),
    ("제가 들은 걸 정리해도 될까요?", "ASK_PERMISSION"),
])
def test_mi_lines_from_real_ai_check_are_counted(line, tag):
    """11/26 실제 AI 회기(P7, 동기강화식)에서 기법으로 안 잡혔던 말."""
    cs = CODER.classify(line, TurnContext(prev_client="장사하는 사람은 다 이 정도 마셔요."))
    assert any(tag in x.tags for x in cs), [(x.code, x.tags) for x in cs]


# ------------------------------------------------------------ 문제별 방어 방식(11/26 두 번째 요청)

def test_each_problem_has_its_own_defense():
    """술은 변명, 우울은 의심·무시, 청소년은 '몰라요' 같은 무시가 앞선다. 1~2단계(P1·P3)는 태도 문장을 넣지 않는다."""
    def top(pid):
        cnt, _ = new_rate(card(pid), set(), {"OQ"})
        return {a for a, _ in cnt.most_common(3)}
    assert "excuse" in top("P6") and "excuse" in top("P7")
    assert "doubt" in top("P2")
    assert "ignore" in top("P4")
    for pid, word in (("P6", "마시는 이유"), ("P7", "마시는 이유"), ("P2", "소용없다"), ("P4", "몰라요")):
        assert any(word in x for x in difficulty.attitude(card(pid), "hesitant")), pid
    for pid in ("P1", "P3"):
        assert not difficulty.defensive(card(pid)) and difficulty.attitude(card(pid), "hesitant") == []
    rs = config.content("defense_styles")["states"]["alcohol"]["reasons"]
    assert difficulty.reason(card("P7"), "excuse", random.Random(1)) in rs
    assert difficulty.reason(card("P7"), "surface", random.Random(1)) == ""
    line = client_act.pool_line("excuse", card("P7"), [], random.Random(3))
    assert line


# ------------------------------------------------------------ 11/26 실제 AI 회기에서 찾아 고친 것

def test_fixes_from_real_ai_sessions():
    from lab.llm import ScriptedLLM
    from lab.session import Session
    # ① 특히 싫어하는 조언은 17만 오른다(난이도 배율을 또 곱해 +31이 되던 것)
    s = Session(session_id="t", card=card("P2"), llm=ScriptedLLM(), coder=CODER, seed=5)
    s.begin()
    before = s.st.gauge
    s.counselor_turn("하루에 30분이라도 산책을 해 보시면 좋겠어요.")
    assert before - s.st.gauge <= 17
    # ② 증상 항목을 빼도 남은 사연의 문턱은 앞당겨지지 않는다(P6 '아들 앞에서 싸움'이 3턴 만에 나오던 것)
    c = card("P6")
    thr = {it["id"]: it["threshold"] for it in hidden_items.items(c)}
    assert thr["h2-1"] > hidden_items.start_gauge(c) + 3 * (92 - hidden_items.start_gauge(c)) // 8 - 2
    # ③ 숨긴 화제를 건드리지 않은 말에는 '말하고 싶지 않아요'(refuse)로 답하지 않는다
    for pid in ("P7", "P4", "P2"):
        s = Session(session_id="t", card=card(pid), llm=ScriptedLLM(), coder=CODER, seed=7)
        s.begin()
        for ln in ("어떻게 오시게 됐어요?", "요즘 어떻게 지내세요?", "오늘 어떤 이야기를 하고 싶으세요?"):
            r = s.counselor_turn(ln)
            assert r["client"]["act"] != "refuse" or s.st.blocked_last, (pid, ln)


def test_obligation_advice_is_advice():
    """11/26 실제 AI 회기: '술을 좀 줄이셔야 할 것 같아요'가 판정 불확실로 저항을 안 바꿨다."""
    for ln in ("술을 좀 줄이셔야 할 것 같아요.", "술을 줄이셔야 해요.", "운동을 하셔야 할 것 같아요."):
        c = CODER.classify(ln, TurnContext(prev_client="장사하는 사람은 다 마셔요."))[0]
        assert (c.code, c.rule_id) == ("PWOP", "AD8"), ln
    for ln in ("출근하셔야 해서 힘드시겠어요.", "회사에 가셔야 한다고 느끼시는군요.", "오늘은 몇 시에 가셔야 해요?"):
        assert CODER.classify(ln, TurnContext())[0].rule_id != "AD8", ln


def _card(pid):
    return json.loads((Path(__file__).resolve().parents[1] / "personas" / f"{pid}.json").read_text(encoding="utf-8"))


def test_symptom_layers_count_so_stories_can_open():
    """11/26 실제 AI 전체 회기(P7): 증상만 있는 층을 빼고 세서 '마음 탐색' 단계로 못 넘어가 사연이 0/4였다."""
    for pid in ("P6", "P7"):
        c = _card(pid)
        assert hidden_items.max_layer(c, hidden_items.initial_revealed(c)) >= 2, pid


def test_counselor_lines_from_full_real_sessions():
    one = lambda t: CODER.classify(t, TurnContext(prev_client="그냥 그래요."))
    assert [x.code for x in one("조심해서 돌아가세요.")] == ["OTHER"]          # 헤어질 때 인사는 지시가 아니다
    assert [x.code for x in one("그건 선생님이 판단하실 부분이에요. 병원에서 이 떨림 얘기를 한번 해 보시는 건 어떨까요?")] == ["EMPH", "PWP"]
    assert [x.code for x in one("당장 끊으세요. 선택은 선생님 몫이에요.")][0] == "PWOP"   # 지시는 자율성 말을 붙여도 지시
    assert "RELAX_SUGGEST" in one("캔을 따기 전에 천천히 숨을 쉬며 10분만 두고 보는 방법을 같이 해 봐도 될까요?")[0].tags
    assert "CONFID_EXPLAIN" not in one("다만 몸이 보내는 신호가 안전과 관련될 수 있어요.")[0].tags


def test_open_client_tries_a_suggested_skill():
    """마음이 열린 뒤 허락을 구해 기법을 권하면 '제안 받아 보기'가 나올 수 있고, 닫힌 단계·허락 없는 조언에는 드물다."""
    c = _card("P7")
    w = lambda stage, codes, tags=(): difficulty.act_weights(c, stage, set(tags), set(codes), False)[0].get("try", 0)
    assert w("open", {"SEEK"}, {"RELAX_SUGGEST"}) > 2 * w("open", {"PWOP"}) > 0
    assert w("open", {"SEEK"}) > 5 * w("guarded", {"SEEK"})
    assert difficulty.act_weights(c, "open", set(), {"SEEK"}, True)[0].get("try", 0) == 0    # 방금 마음이 닫힌 턴
    assert w("open", {"OQ"}) == 0


def test_echo_question_habit_is_rewritten():
    from lab.client.generate import naturalness_problems
    assert "echo_q" in naturalness_problems("스치는 거요? 그냥 앉아 있어요.", ["1점이요? 0점 적기엔 좀 그래서요.", "네."], "마음에 어떤 게 스치는지")
    assert "echo_q" not in naturalness_problems("간 수치요? 들었죠.", ["그냥 왔어요."], "간 수치 얘기를 들으셨을 때")


def test_reflecting_client_view_is_not_judgment():
    """11/26 실제 AI 전체 회기(P7): 내담자 생각을 되짚은 말이 축소·비난으로 잡혀 저항 +17·+33. '받아들일게요'의 '아들'이 숨긴 화제로 잡힘."""
    one = lambda t: {g for c in CODER.classify(t, TurnContext(prev_client="간 수치야 나이 먹으면 다 올라가요.")) for g in c.tags}
    assert not one("나이 들면서 몸이 달라지는 건 누구나 겪는 일이라고 보시는군요.") & {"MINIMIZE"}
    assert not one("줄이는 건 마음먹기에 달렸다고 보시는 것도 잘 들었습니다.") & {"MINIMIZE"}
    assert not one("선생님 혼자 탓할 일만은 아니라는 그 말씀, 마음에 담아 두겠습니다.") & {"BLAME"}
    assert "MINIMIZE" in one("누구나 다 겪는 일이에요.") and "BLAME" in one("그건 선생님 탓이에요.")
    assert not hidden_items.touches("그대로 받아들일게요.", ["아들"])
    assert hidden_items.touches("아들도 저랑 눈을 안 마주쳐요", ["아들"]) and hidden_items.touches("어릴 때는 어떠셨어요?", ["어릴"])


def test_farewell_wishes_are_not_advice():
    """11/26 실제 AI 전체 회기(P2): 헤어질 때 바람을 말한 것이 조언으로 잡혀 마지막에 저항 +17."""
    code = lambda t: [c.code for c in CODER.classify(t, TurnContext())]
    assert "PWOP" not in code("다음에 또 편하게 뵐 수 있으면 좋겠어요.")
    assert "PWOP" not in code("오늘 이야기가 조금이라도 도움이 됐으면 좋겠어요.")
    assert "PWOP" in code("하루에 30분 걷기만 하시면 좋겠어요.")


def test_guided_exercise_and_permission_lines():
    """11/26 실제 AI 전체 회기(P3·P4): 같이 해 보는 호흡 안내, '편안히 지내세요', 허락 뒤 이어진 설명이 조언·지시로 잡혀 저항 +17."""
    from lab.session import AFFIRM_RE
    code = lambda t: [(c.code, c.tags) for c in CODER.classify(t, TurnContext())]
    assert code("어렵지 않고 1분이면 돼요.")[0][0] != "PWOP"
    assert code("하루에 30분만 걸으시면 돼요.")[0][0] == "PWOP"
    assert code("싫으시면 언제든 멈춰도 괜찮아요.")[0][0] == "EMPH"
    assert "RELAX_SUGGEST" in code("의자에 편하게 앉아서 코로 천천히 들이마시고, 입으로 아주 천천히 내쉬어 볼게요.")[0][1]
    assert code("목요일까지 편안히 지내세요.")[0][0] == "OTHER" and code("이번 주 잘 지내세요.")[0][0] == "OTHER"
    assert AFFIRM_RE.search("종이에 적는 건 해 볼 수 있을 것 같아요.") and AFFIRM_RE.search("한번 해 볼게요")
    assert not AFFIRM_RE.search("그건 안 해 볼래요.") and not AFFIRM_RE.search("못 해 볼 것 같아요.")


def test_report_counts_change_words_and_picks_agreed_plan():
    """5차 실제 회기: P7의 '줄었으면 하긴 해요'·'해 볼게요'가 변화 말 0으로, P3의 계획이 '과제'를 말한 마지막 질문으로 나왔다."""
    from types import SimpleNamespace as NS
    from lab.session import change_talk, plan_line
    assert change_talk("줄었으면 하긴 해요. 근데 어떻게 하는 건지는 잘")
    assert change_talk("10분 미뤄 본다고 될 것 같지는 않은데, 그래도 한 번 해 볼게요.")
    assert not change_talk("그 얘기는 하고 싶지 않아요.")
    assert not change_talk("좀 더 말해 볼게요.")
    assert not change_talk("해 봤는데 소용없어요.")
    co = Coder()
    lines = ["오늘 밤 숨 세 번을 이번 주 작은 과제로 정했어요.",
             "오늘 이야기와 오늘 정한 과제까지 하고 나서 마음이 어떠신지 한 번만 더 들려주시겠어요?"]
    couns = [NS(coded=co.classify(x, TurnContext())) for x in lines]
    assert plan_line(couns) == lines[0]
    assert plan_line([NS(coded=co.classify("조금이라도 달라졌으면 하는 부분이 있다면, 어떤 게 있을까요?", TurnContext()))]) == ""


def test_cbt_writing_safety_plan_scope_and_echo_strip():
    """11/26 실제 AI 전체 회기(P3·P7): 걱정 적기·걱정 시간은 CBT 기법, 위기 없는 회기의 '병원'은 안전 계획 아님, 남은 되묻는 첫마디는 뗀다."""
    from lab.client import postprocess
    tags = lambda t, **k: {g for c in CODER.classify(t, TurnContext(**k)) for g in c.tags}
    assert "THOUGHT_RECORD" in tags("밤에 걱정이 들면 종이에 적어 보는 건 어떨까요?")
    assert "THOUGHT_RECORD" in tags("저녁에 10분만 '걱정 시간'을 정해 두면 어떨까요?")
    assert "SAFETY_PLAN" not in tags("병원에서 이 떨림 얘기를 한번 해 보시는 건 어떨까요?", crisis_seen=False)
    assert "SAFETY_PLAN" in tags("그런 생각이 세게 올 때 연락할 수 있는 사람이 있을까요?", crisis_seen=True)
    assert postprocess.strip_echo("달라졌으면 하는 거요? 그 부분은 좀 걸리긴 하는데요.") == "그 부분은 좀 걸리긴 하는데요."
    assert postprocess.strip_echo("간 수치요?") == "간 수치요?"
