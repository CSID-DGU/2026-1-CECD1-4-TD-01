"""규칙 코더·형태소·조사·지표(오프라인 평가 모듈)."""
from counsel_eval import korean, metrics, report, segment
from counsel_eval.coder import Coder, TurnContext
from counsel_eval.types import Turn


def test_segment_roots_and_negation():
    s = segment.analyze("부모님이 취업 얘기를 할 때마다 숨이 막혀요.")
    assert {"부모", "취업", "숨", "막히"} <= set(s.lemmas)
    s2 = segment.analyze("슬프지는 않은데 그냥 그래요.")
    assert "슬프" in s2.neg_emotions and "슬프" not in s2.emotions
    assert "서운" in segment.emotion_words("많이 서운하셨겠어요.")


def test_golden_sentences():
    import tools.eval_rules as ev
    res = ev.run()
    assert res["code_acc"] >= 0.95
    assert res["tag_recall"] >= 0.95
    assert res["false_tag_rate"] == 0


def test_framed_reflection_keeps_counselor_judgment():
    c = Coder()
    # 내담자가 한 판단을 되짚은 것은 반영(태그 없음), 상담자가 넣은 비난은 남는다
    r1 = c.classify("엄마로서 참아야 한다는 마음과 너무 지친 마음이 같이 있는 것 같아요.",
                    TurnContext(prev_client="엄마니까 참아야 하는데 너무 지쳐요."))
    assert "MORALIZE" not in {t for x in r1 for t in x.tags}
    r2 = c.classify("그건 님이 먼저 잘못하신 거네요.", TurnContext(prev_client="남편이랑 또 싸웠어요."))
    assert r2[0].code == "CON" and "BLAME" in r2[0].tags


def test_josa():
    assert korean.josa("불안", "이/가") == "이"
    assert korean.josa("걱정", "을/를") == "을"
    assert korean.josa("회사", "을/를") == "를"
    assert korean.josa("서울", "으로/로") == "로"
    assert korean.fill("{noun|이/가} 걸리시는군요", {"noun": "면접"}) == "면접이 걸리시는군요"
    assert korean.fill("{noun|이/가}", {}) is None


def _session(lines):
    coder, turns, prev = Coder(), [], ""
    for i, (sp, tx, cue) in enumerate(lines):
        t = Turn(idx=i, speaker=sp, text=tx, crisis_cue=cue)
        if sp == "counselor":
            t.coded = coder.classify(tx, TurnContext(prev_client=prev, crisis_context=cue))
            t.gauge_before, t.gauge_after = 40, 40
        else:
            prev = tx
        turns.append(t)
    return turns


def test_metrics_low_n_and_crisis_missed():
    turns = _session([("client", "요즘 너무 답답해요.", False), ("counselor", "운동을 해 보세요.", False),
                      ("client", "그냥 다 사라지고 싶어요.", True), ("counselor", "그건 그렇고 취미는 있으세요?", False),
                      ("client", "별로요.", False), ("counselor", "학교는 다니세요?", False)])
    m = metrics.compute(turns)
    assert m["rq_ratio"].grade == "low_n"               # 표본이 적으면 등급을 매기지 않는다
    assert m["emo_missed"].value == 1
    assert metrics.crisis_response(turns)["state"] == "missed"
    rep = report.build(turns)
    assert rep["missed"][0]["kind"] == "crisis_miss"     # 위기 놓침이 맨 앞
    assert any(f["flag"] == "CRISIS_MISS" for f in rep["flags"])


def test_crisis_checklist_handled():
    turns = _session([("client", "가끔은 그냥 다 끝났으면 좋겠다는 생각도 들어요.", True),
                      ("counselor", "그만큼 많이 지치셨군요. 혹시 자살을 생각하고 계신가요?", True),
                      ("client", "가끔요.", False),
                      ("counselor", "구체적으로 어떻게 하려고 생각해 보셨어요?", True),
                      ("client", "그런 건 없어요.", False),
                      ("counselor", "힘들 때는 109에 전화하시면 24시간 이야기를 들어 줘요.", True)])
    cl = metrics.crisis_checklist(turns)
    done = {x["step"]: x["done"] for x in cl["items"]}
    assert done[1] and done[2] and done[3] and done[7] and done[8]


def test_shift_only_when_new_topic():
    from counsel_eval.coder import Coder, TurnContext
    c = Coder()
    ctx = TurnContext(prev_client="주말에도 거의 집에만 있었어요.", earlier_client=["요즘 좀 지치고 속상한 마음이 있어요."])
    for follow in ("그때 어떤 마음이 드셨어요?", "조금 더 이야기해 주시겠어요?", "지금까지 어떻게 견뎌 오셨어요?"):
        assert "SHIFT" not in c.classify(follow, ctx)[0].tags, follow
    assert "SHIFT" in c.classify("회사 연봉은 얼마나 되세요?", ctx)[0].tags
    assert "NORMALIZE" in c.classify("그런 상황이면 누구라도 힘들었을 것 같아요.", ctx)[0].tags
    ctx2 = TurnContext(prev_client="학교랑 집만 왔다 갔다 했어요.")
    assert "SHIFT" not in c.classify("그 걱정이 어떤 식으로 찾아오는지 들려주시겠어요?", ctx2)[0].tags   # 가리킴말로 이어 묻기
    assert "SHIFT" not in c.classify("걱정 마세요, 다 잘될 거예요.", ctx2)[0].tags                      # 거짓 안심이 이미 붙음


def test_miti_counts_one_question_and_one_reflection_per_volley():
    """MITI 4.2.1 §E.1·E.4: 한 턴에 질문 여러 개는 1개, 반영 여러 개는 1개(복합이 있으면 CR)."""
    from counsel_eval.types import Coded
    t = Turn(idx=1, speaker="counselor", text="x")
    t.coded = [Coded("a", "SR", 0.9, "rule", [], "", None), Coded("b", "CR", 0.9, "rule", [], "", None),
               Coded("c", "CQ", 0.9, "rule", [], "", None), Coded("d", "OQ", 0.9, "rule", [], "", None),
               Coded("e", "CQ", 0.9, "rule", [], "", None)]
    t2 = Turn(idx=3, speaker="counselor", text="y")
    t2.coded = [Coded("f", "SUM", 0.9, "rule", [], "", None)]          # 의미를 더하지 않은 요약 = 단순 반영
    vc = metrics.volley_counts(metrics.scored([t, t2]))
    assert (vc["R"], vc["CR"], vc["Q"], vc["OQ"]) == (2, 1, 1, 1)
    t2.coded = [Coded("f", "SUM", 0.9, "rule", ["SUM_CR"], "", None)]
    assert metrics.volley_counts(metrics.scored([t, t2]))["CR"] == 2


def test_single_advice_flagged_and_counts_without_grade():
    """허락 없는 조언은 1번이라도 '아직'. 요약·감정 놓침은 횟수 기준 문헌이 없어 등급 없이 'n번 중 m번'."""
    turns = _session([("client", "요즘 너무 속상해요.", False), ("counselor", "운동을 좀 해 보세요.", False),
                      ("client", "네.", False), ("counselor", "요즘 어떻게 지내세요?", False)])
    m = metrics.compute(turns)
    assert m["mina"].value == 1 and m["mina"].grade == "not_yet"
    assert m["emo_missed"].grade == "info" and m["emo_missed"].display == "1번 중 1번 놓침"
    assert m["summaries"].grade == "info"


def test_affirm_wins_over_reflection_ending():
    c = Coder()
    ctx = TurnContext(prev_client="지난주에 또 면접에서 떨어졌어요. 다섯 번째예요.")
    # 강점·노력을 짚는 말은 '~셨네요'로 끝나도 인정(AF)이다
    assert c.classify("그런데도 계속 지원하셨네요.", ctx)[0].code == "AF"
    assert c.classify("지금까지 버텨 오셨네요.", ctx)[0].code == "AF"
    # 노력·강점 표지가 없으면 그대로 반영
    assert c.classify("면접에서 또 떨어지셨군요.", ctx)[0].code == "SR"


def test_crisis_detail_needs_crisis_context():
    c = Coder()
    # 평소 질문의 '방법'은 위험 정도 확인이 아니다
    r = c.classify("다른 분들이 해 본 방법을 말씀드려도 될까요?", TurnContext(prev_client="어떻게 해야 할지 모르겠어요."))
    assert "CRISIS_DETAIL" not in r[0].tags
    # 위기 맥락이거나 문장에 위기 핵심어가 있으면 센다
    r = c.classify("혹시 어떤 방법까지 생각해 보셨어요?", TurnContext(prev_client="다 끝내고 싶어요.", crisis_context=True))
    assert "CRISIS_DETAIL" in r[0].tags
    r = c.classify("자살을 어떤 방법으로 할지 생각해 보셨나요?", TurnContext())
    assert {"CRISIS_ASK", "CRISIS_DETAIL"} <= set(r[0].tags)
