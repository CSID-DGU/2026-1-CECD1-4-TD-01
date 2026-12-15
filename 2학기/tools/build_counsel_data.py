"""심리상담 데이터(AI허브 '16. 심리상담 데이터', 개방데이터)에서 상태별 내담자 말하기 특징을 뽑아
content/state_patterns.yaml과 분석 보고서(docs/research/12_심리상담데이터_분석.md)를 만든다. 외부 API를 쓰지 않는다.

데이터: 실제 상담 회기 전사(상담사·내담자 문단) + 문단마다 붙은 증상·변화·상담 기법 라벨.
        우울증·불안장애·중독·일반군 4개 군, 같은 내담자를 1~8회기(일부 11회기)까지 따라간다.
지키는 선:
  - 원문 발화를 결과 파일에 옮기지 않는다(재배포 금지). 근거는 '파일명#문단 번호'와 비율로만 남긴다.
  - 원본은 data/raw_counsel16/에만 두고 공유 zip에서 뺀다(tools/make_share.py).
  - 진단 근거가 아니다. 자살·자해 라벨은 비율로만 세고 프롬프트에 넣지 않는다.

실행(원본 zip을 data/raw_counsel16/에 푼 뒤):
  .venv/Scripts/python tools/build_counsel_data.py [--root data/raw_counsel16] [--dry]
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import yaml  # noqa: E402

import speech_features as sf  # noqa: E402

OUT_YAML = ROOT / "content" / "state_patterns.yaml"
OUT_DOC = ROOT / "docs" / "research" / "12_심리상담데이터_분석.md"

CLASS_DOM = {"DEPRESSION": "DEP", "ANXIETY": "ANX", "NORMAL": "NOR"}      # 중독(ADDICTION)은 술 내담자만 ALC
DOM_LABEL = {"DEP": "우울증", "ANX": "불안장애", "ALC": "중독 중 알코올", "NOR": "일반군"}
ALC_RE = r"술|음주|알코올|소주|맥주|막걸리|와인|취해|숙취"
OTHER_ADD_RE = r"담배|흡연|스마트폰|핸드폰|유튜브|게임|인터넷|도박|주식|코인"
ALC_MIN = 100            # 회기 전체에서 술 낱말이 이만큼 이상이고 다른 대상보다 많으면 알코올 내담자로 본다 [설계]

QUESTIONNAIRE_RE = re.compile(r"\d+\s*점|\d+\s*번(?:[.,\s]|$)|점수|\d\s*에서\s*\d")      # 검사 문항에 답하는 말
BACKCHANNEL = {"네", "예", "네네", "네에", "아", "음", "어", "응", "그렇죠", "맞아요", "맞아", "그쵸", "아니요", "아뇨", "그렇네요",
               "그러네요", "그렇습니다", "맞습니다", "아하", "아~", "네~", "그렇구나", "예예"}

TECH = ["sympathy_support", "clarification_reflection", "cognitive_restructuring", "structuring", "information_provision",
        "training_of_coping_skills", "process_feedback", "motivation_for_change", "behavioral_intervention", "task_assignment",
        "emotional_regulation_education_training", "goal_setting"]
CHANGE = ["cognitive_change", "acceptance_change", "behavioral_change", "enhancement_of_motivation", "emotional_change"]
NO_PROMPT = {"suicidal"}           # 비율로만 세고 프롬프트·주제 목록에 넣지 않는다
NAME = {
    "depressive_mood": "우울한 기분", "worthlessness": "쓸모없다는 느낌", "guilt": "죄책감", "impaired_cognition": "집중·판단이 흐려짐",
    "suicidal": "죽음에 대한 생각", "anhedonia": "흥미·즐거움 잃음", "psychomotor_changes": "몸이 처지거나 안절부절",
    "weight_appetite": "식욕·체중 변화", "sleep_disturbance": "잠 문제", "fatigue": "피로·기운 없음", "trauma_experience": "상처가 된 경험",
    "negative_self-image": "나를 나쁘게 보는 생각", "emotional_requlation": "감정 조절", "emotional_regulation": "감정 조절",
    "belief": "오래된 믿음·생각 틀", "unrealistic_recovery_expectations": "빨리 나아질 거라는 기대", "loss_of_control": "조절이 안 됨",
    "coping": "대처하는 방식", "lifestyle": "생활 습관", "family_history": "가족 이야기(가족력)", "underlying_physical_condition": "몸의 병",
    "history_of_mental_illness": "예전 치료·진료 경험", "stressful_event": "스트레스가 된 일", "social_support": "주변 사람과 지지",
    "social_resources": "기댈 곳·자원", "emotional_change": "감정이 달라짐", "cognitive_change": "생각이 달라짐",
    "behavioral_change": "행동이 달라짐", "acceptance_change": "상담자 말을 받아들임", "enhancement_of_motivation": "해 보려는 마음",
    "anxiety_mood": "불안한 기분", "irrational_beliefs": "'~해야만 한다' 같은 생각", "irritability": "짜증·화", "avoidance": "피하기",
    "anxiety_control": "불안을 다스리기 어려움", "perceived_loss_of_control": "통제를 잃은 느낌", "concentration": "집중 어려움",
    "physical_symptoms": "몸으로 오는 증상", "derealization": "현실감이 떨어지는 느낌", "craving": "하고 싶은 강한 마음(갈망)",
    "reward_sensitivity": "즐거움·보상 때문에 함", "salience": "생활에서 차지하는 비중", "self_management": "스스로 관리하기",
    "accepting_attitude": "괜찮다고 여기는 태도", "daily_functioning": "일상생활 영향", "resource_investment": "돈·시간을 씀",
    "opportunity": "쉽게 할 수 있는 환경", "negative_consequences": "나쁜 결과·대가", "self_control": "스스로 참기",
    "social_norms": "주변 분위기·관계", "tolerance": "양이 늘어남", "withdrawal": "안 하면 불편함", "social_problems": "관계·사회 문제",
    "lying": "숨기기", "sympathy_support": "공감·지지", "clarification_reflection": "명료화·반영", "cognitive_restructuring": "생각 바꾸기 돕기",
    "structuring": "구조화", "information_provision": "정보 주기", "training_of_coping_skills": "대처 기술 훈련", "process_feedback": "과정 피드백",
    "motivation_for_change": "변화 동기 높이기", "behavioral_intervention": "행동 개입", "task_assignment": "과제 주기",
    "emotional_regulation_education_training": "감정 조절 교육", "goal_setting": "목표 정하기",
}

# 말하는 모습 패턴: 라벨이 붙은 내담자 문단을 읽고 팀이 정리한 것(AI 보조 해석, 전문가 미검수).
# say·example은 팀이 새로 쓴 문장이다(원문 아님). 비율·근거 위치는 실행할 때 데이터에서 센다.
PATTERNS = {
    "DEP01": ("DEP", ["fatigue", "anhedonia"], "기운 없음을 생활 장면으로",
              "기운이 없고 딱히 하고 싶은 게 없다는 것을 '꼭 해야 하는 것만 하고 집에 있다'처럼 하루 모습으로 말한다.",
              "꼭 해야 하는 것만 하고, 나머지는 그냥 집에 누워 있어요.", "무기력을 과장하지 않는다. 좋아하는 것 한두 가지는 남아 있을 수 있다."),
    "DEP02": ("DEP", ["worthlessness", "negative_self-image"], "나를 깎아 보는 생각",
              "'내가 부족해서 그런가', '하루하루 그냥 보낸다'처럼 자기를 낮춰 보는 생각을 혼잣말 옮기듯 말한다.",
              "제가 좀 부족해서 그런 건가, 그런 생각이 자꾸 들어요.", "매 대사에 자기 비난을 넣지 않는다."),
    "DEP03": ("DEP", ["guilt"], "지난 일에 대한 죄책감",
              "지나간 일을 되짚으며 그때 내가 더 했어야 했다는 마음이 남아 있다고 말한다.",
              "그때 제가 좀 더 신경 썼으면 어땠을까, 그게 계속 남아 있어요.", "죄책감의 사건은 카드에 정한 것만 쓴다."),
    "DEP04": ("DEP", ["social_support"], "관계 속 서운함과 내 편 없음",
              "가족·가까운 사람에게 서운했던 장면과 '내 편이 없는 것 같다'는 느낌을 함께 말한다.",
              "다들 자기 얘기만 하고, 제 편은 없는 것 같아요.", "사람을 악역으로 만들지 않는다. 고마운 면도 말할 수 있다."),
    "DEP05": ("DEP", ["belief"], "자라면서 생긴 생각 틀",
              "'잘해야 한다', '나는 별로 중요하지 않다' 같은 오래된 생각을 자라 온 이야기와 함께 꺼낸다.",
              "어릴 때부터 잘해야 된다는 말을 듣고 자라서 그런지, 쉬는 게 불편해요.", "핵심 믿음 층이 열리기 전에는 겉으로만 비친다."),
    "DEP06": ("DEP", ["depressive_mood"], "우울을 낮춰 말함",
              "'우울까지는 아닌데', '마음이 좀 힘든'처럼 기분을 한 단계 낮춰 부른다. 특정 일 뒤에 가라앉는다고 말한다.",
              "우울까지는 아닌데, 그 통화하고 나면 마음이 좀 가라앉아요.", "스스로 '우울증'이라 이름 붙이지 않는다."),
    "ANX01": ("ANX", ["irrational_beliefs"], "실수하면 안 된다·좋게 보여야 한다",
              "실수하면 안 된다, 남에게 좋게 보여야 한다는 생각이 커서 그게 힘들다고 말한다.",
              "실수하면 안 된다는 생각이 너무 커서 시작을 못 하겠어요.", "강박 같은 새 꼬리표를 붙이지 않는다."),
    "ANX02": ("ANX", ["physical_symptoms"], "몸으로 먼저 오는 불안",
              "가슴이 답답하거나 몸이 굳고 숨이 막히는 느낌처럼 불안을 몸 반응으로 먼저 말한다.",
              "긴장하면 가슴이 꽉 막히고 몸이 굳어요.", "공황 발작을 기본 증상처럼 넣지 않는다."),
    "ANX03": ("ANX", ["avoidance"], "마음은 있는데 피하고 싶음",
              "해야 하는 건 알지만 피하고 싶다, 생각을 아예 멈춰 버린다고 말한다.",
              "해야 되는 건 아는데, 자꾸 도망가고 싶어요.", "기능이 무너진 사람으로 그리지 않는다."),
    "ANX04": ("ANX", ["irritability", "perceived_loss_of_control"], "불안이 짜증·화로 번짐",
              "불안할 때 가만히 있기 어렵고 옆 사람에게 짜증이나 화가 치민다고 말한다.",
              "불안하면 괜히 옆 사람한테 짜증을 내게 돼요.", "폭력 장면을 만들지 않는다."),
    "ANX05": ("ANX", ["anxiety_mood"], "걱정거리를 여러 개 겹쳐 말함",
              "돈, 남의 시선, 약속을 못 지킬까 하는 걱정을 하나씩 이어 붙여 말한다.",
              "돈 문제도 그렇고, 사람들이 어떻게 볼지도 걱정되고요.", "걱정의 내용은 카드 설정 안에서만."),
    "ANX06": ("ANX", ["anxiety_control"], "이래도 되나, 내가 이상한가",
              "자기 반응이 정상인지 스스로 의심하고, 가끔 상담자에게 확인하듯 묻는다.",
              "이거 정상 맞나 싶어요. 제가 좀 이상한 건가요?", "매번 안심을 구하는 사람으로 만들지 않는다."),
    "ALC01": ("ALC", ["loss_of_control", "salience"], "습관처럼, 혼자 마시는 일이 늘어남",
              "시간이 되면 마시게 되고, 예전엔 어울려 마셨는데 요즘은 혼자 마신다고 말한다.",
              "요즘은 들어올 때 맥주를 그냥 사 오게 돼요.", "양·기간은 카드 설정 안에서만."),
    "ALC02": ("ALC", ["reward_sensitivity"], "마시는 이유를 내 입장에서",
              "심심해서, 잠이 빨리 와서, 같이 있으면 재밌어서 마신다고 자기 입장에서 설명한다.",
              "마시면 잠이 빨리 드니까, 그런 것도 있어요.", "술의 효과를 사실처럼 말하지 않는다(내담자의 느낌일 뿐)."),
    "ALC03": ("ALC", ["tolerance"], "양이 늘고 잘 안 취함",
              "남들보다 잘 안 취해서 더 마시게 되고 예전보다 양이 늘었다고 말한다.",
              "처음엔 한 병이었는데, 요즘은 두 병은 먹어야 잠이 와요.", "금단·내성으로 확정하지 않는다."),
    "ALC04": ("ALC", ["withdrawal", "craving"], "안 마시면 허전함",
              "안 마신 날은 허전하거나 조급해서 다른 것(영상 몰아보기 등)으로 채운다고 말한다.",
              "안 마신 날은 허전해서 새벽까지 드라마를 틀어 놔요.", "떨림·환각 같은 심한 금단을 넣지 않는다."),
    "ALC05": ("ALC", ["negative_consequences"], "대가는 짧게 인정",
              "다음 날 앓아눕거나 기억이 안 났던 일을 '그렇죠, 있죠'처럼 짧게 인정하고 넘어간다.",
              "다음 날 하루 종일 누워 있었죠. 그런 적 있죠.", "도덕적 자책만 하는 사람으로 그리지 않는다."),
    "ALC06": ("ALC", ["accepting_attitude", "social_norms"], "괜찮다는 이유와 주변 분위기",
              "다음 날 할 건 다 하니 괜찮다, 주변이 오히려 권한다, 밖 술과 집 술은 다르다고 말한다.",
              "다음 날 할 건 다 하니까, 그렇게 문제라고는 생각 안 했어요.", "부정·병식 없음으로 확정하지 않는다."),
    "NOR01": ("NOR", ["stressful_event"], "구체적인 스트레스 장면",
              "관계나 일에서 겪은 일을 누가 무슨 말을 했는지까지 장면으로 말한다.",
              "그날 회의에서 그 말을 듣고 나서 계속 마음이 불편했어요.", "문제를 크게 부풀리지 않는다."),
    "NOR02": ("NOR", ["coping"], "스스로 해 온 대처를 말함",
              "선을 긋거나 미리 최악을 대비하는 식으로 자기가 해 온 대처를 설명한다.",
              "그래서 그건 제 일이 아니라고 선을 긋고 있어요.", "대처가 늘 잘되는 것으로 그리지 않는다."),
    "NOR03": ("NOR", ["cognitive_change", "enhancement_of_motivation"], "작게 해 볼 수 있는 쪽으로",
              "거창한 계획보다 작은 실천(걷기부터 등)을 해 보겠다고 말한다.",
              "거창한 건 말고, 걷기부터 해 보려고요.", "상담 초반부터 해결을 다 내놓지 않는다."),
    "NOR04": ("NOR", ["anxiety_mood", "irritability"], "마음이 엉켜 혼란스러움",
              "내 마음을 나도 잘 모르겠다, 극과 극을 오간다처럼 감정이 엉킨 것을 말한다.",
              "제 마음을 저도 잘 모르겠어서 더 혼란스러워요.", "오래가는 무기력·불안 장애처럼 그리지 않는다."),
}


# ---------------------------------------------------------------- 읽기

def load(f: Path) -> dict:
    """라벨 JSON 읽기. 원본 14개 파일은 summary 칸의 따옴표가 깨져 있어 그 칸만 비운다(우리는 summary를 쓰지 않는다)."""
    t = f.read_text(encoding="utf-8-sig")
    t = t[t.find("{"):]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        t = re.sub(r'"summary":.*?\n(\s*)"silence"', r'"summary": "",\n\1"silence"', t, count=1, flags=re.S)
        return json.loads(t)


def session_no(name: str) -> int | None:
    m = re.search(r"_(\d+)_check", name)
    return int(m.group(1)) if m else None


def is_backchannel(t: str) -> bool:
    w = [x.strip(".,!?~ ") for x in t.split()]
    return 0 < len(w) <= 3 and all(x in BACKCHANNEL or not x for x in w)


def read_all(root: Path):
    docs = {}
    for f in sorted(root.rglob("label_*.json")):
        d = load(f)
        docs.setdefault(d["filename"], d)          # 같은 회기 파일이 두 번 있으면 하나만
    alc = collections.Counter()
    oth = collections.Counter()
    for d in docs.values():
        if d["class"] == "ADDICTION":
            t = " ".join(str(p["paragraph_text"]) for p in d["paragraph"])
            alc[d["id"]] += len(re.findall(ALC_RE, t))
            oth[d["id"]] += len(re.findall(OTHER_ADD_RE, t))
    alc_ids = {i for i in alc if alc[i] >= ALC_MIN and alc[i] > oth[i]}
    add_ids = set(alc)
    return docs, alc_ids, add_ids


def domain(d: dict, alc_ids: set) -> str | None:
    return CLASS_DOM.get(d["class"]) or ("ALC" if d["class"] == "ADDICTION" and d["id"] in alc_ids else None)


def counselor_kind(text: str) -> str:
    t = sf.clean(text)
    if "?" not in t:
        return "statement"
    q = [s for s in re.split(r"(?<=[?.!])\s+", t) if "?" in s][-1]
    return "open_q" if re.search(r"어떤|어떻게|무엇|무슨|뭐가|뭘|뭐를|뭐였|왜|어디|언제|누구|얼마나|어땠|어떠|어떨|어떤지", q) else "closed_q"


# ---------------------------------------------------------------- 세기

def pct(a, b) -> float:
    return round(100 * a / b, 1) if b else 0.0


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(p * len(xs)))] if xs else None


def analyze(docs: dict, alc_ids: set) -> dict:
    turns = collections.defaultdict(list)       # dom -> [(doc, para_index, text, labels, feats)]
    meta = collections.defaultdict(lambda: {"clients": set(), "sessions": 0, "all_client_turns": 0, "backchannel": 0,
                                            "questionnaire": 0, "ages": [], "female": 0})
    resp = collections.defaultdict(lambda: collections.defaultdict(list))   # dom -> kind -> [(eojeol, backch, change)]
    trend = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0, 0, []]))   # dom -> sess -> [n, change, sym, eojeol]
    third = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))         # dom -> third -> [n, change]
    for name, d in docs.items():
        dom = domain(d, alc_ids)
        if not dom:
            continue
        m = meta[dom]
        m["clients"].add(d["id"])
        m["sessions"] += 1
        m["ages"].append(d["age"])
        m["female"] += d["gender"] == "여"
        paras = d["paragraph"]
        sess = session_no(name)
        cl_idx = [i for i, p in enumerate(paras) if p["paragraph_speaker"] == "내담자"]
        for i, p in enumerate(paras):
            if p["paragraph_speaker"] != "내담자" or not isinstance(p["paragraph_text"], str):
                continue
            t = sf.clean(p["paragraph_text"])
            if not t:
                continue
            m["all_client_turns"] += 1
            # 원본에 같은 라벨이 두 철자로 있다(emotional_requlation 오타). 하나로 합친다
            labels = {("emotional_regulation" if k == "emotional_requlation" else k) for k, v in p.items()
                      if isinstance(v, int) and v == 1 and k not in TECH and k != "index"}
            prev = paras[i - 1] if i else None
            if prev is not None and prev["paragraph_speaker"] in ("상담사", "상담자") and isinstance(prev["paragraph_text"], str):
                ch = bool(labels & set(CHANGE))
                rec = (len(t.split()), is_backchannel(t), ch)
                resp[dom][counselor_kind(prev["paragraph_text"])].append(rec)
                for k in TECH:
                    if prev.get(k) == 1:
                        resp[dom][k].append(rec)
                resp[dom]["all"].append(rec)
            if is_backchannel(t):
                m["backchannel"] += 1
                continue
            if QUESTIONNAIRE_RE.search(t):
                m["questionnaire"] += 1
                continue
            turns[dom].append((name, p.get("index", i), t, labels, None, d["id"]))
            ch = bool(labels & set(CHANGE))
            sym = bool(labels - set(CHANGE) - {"stressful_event", "social_support", "social_resources", "coping", "lifestyle",
                                                "family_history", "history_of_mental_illness", "underlying_physical_condition",
                                                "paragraph_text"})
            if sess:
                tr = trend[dom][sess]
                tr[0] += 1; tr[1] += ch; tr[2] += sym; tr[3].append(len(t.split()))   # noqa: E702
            pos = cl_idx.index(i) / max(1, len(cl_idx))
            th = third[dom][min(2, int(pos * 3))]
            th[0] += 1; th[1] += ch                                                    # noqa: E702
    return {"turns": turns, "meta": meta, "resp": resp, "trend": trend, "third": third}


def features(turns: dict) -> dict:
    out = {}
    for dom, rows in turns.items():
        fs = []
        for k, r in enumerate(rows):
            fs.append(sf.turn_features(r[2]))
            if k % 20000 == 0:
                print(f"  {dom} {k}/{len(rows)}", flush=True)
        out[dom] = fs
    return out


# ---------------------------------------------------------------- 결과 만들기

def ref_of(rows, labels, n=3):
    cand = [r for r in rows if r[3] & set(labels) and 20 <= len(r[2]) <= 110]
    cand.sort(key=lambda r: hashlib.sha1(f"{r[0]}#{r[1]}".encode()).hexdigest())
    return [f"{r[0]}#{r[1]}" for r in cand[:n]]


def build(res: dict, feats: dict, root: Path, alc_ids: set, add_ids: set) -> dict:
    turns, meta = res["turns"], res["meta"]
    doms = [d for d in ("DEP", "ANX", "ALC", "NOR") if d in turns]
    style, content, topics, shape, response, trend = {}, {}, {}, {}, {}, {}
    for dom in doms:
        fs, rows, m = feats[dom], turns[dom], meta[dom]
        n = len(fs)
        ej = [f["eojeol"] for f in fs]
        ns = [f["n_sents"] for f in fs]
        style[dom] = {"n_turns": n, **{k: pct(sum(f[k] for f in fs), n) for k in sf.STYLE_KEYS if k != "ellipsis"}}
        content[dom] = {k: pct(sum(f["c_" + k] for f in fs), n) for k in sf.CONTENT_RE
                        if not (k.startswith("drink_") and dom != "ALC")}
        shape[dom] = {"clients": len(m["clients"]), "sessions": m["sessions"], "client_turns": m["all_client_turns"],
                      "age_median": statistics.median(m["ages"]), "female_pct": pct(m["female"], m["sessions"]),
                      "backchannel_pct": pct(m["backchannel"], m["all_client_turns"]),
                      "questionnaire_pct": pct(m["questionnaire"], m["all_client_turns"]),
                      "eojeol_median": statistics.median(ej), "eojeol_p25_p75": [q(ej, .25), q(ej, .75)],
                      "eojeol_p10_p90": [q(ej, .10), q(ej, .90)], "short_le3_pct": pct(sum(x <= 3 for x in ej), n),
                      "one_sentence_pct": pct(sum(x <= 1 for x in ns), n), "three_plus_pct": pct(sum(x >= 3 for x in ns), n),
                      "sents_median": statistics.median(ns)}
        lab = collections.Counter(x for r in rows for x in r[3] if x in NAME and x not in set(CHANGE))
        topics[dom] = [{"key": k, "label": NAME[k], "pct": pct(c, n)} for k, c in lab.most_common() if pct(c, n) >= 0.5]
        response[dom] = {}
        for kind, recs in sorted(res["resp"][dom].items(), key=lambda kv: -len(kv[1])):
            if len(recs) < 50:
                continue
            response[dom][kind] = {"n": len(recs), "next_eojeol_median": statistics.median(r[0] for r in recs),
                                   "next_eojeol_mean": round(statistics.mean(r[0] for r in recs), 1),
                                   "backchannel_pct": pct(sum(r[1] for r in recs), len(recs)),
                                   "change_pct": pct(sum(r[2] for r in recs), len(recs))}
        trend[dom] = {"by_session": {s: {"n": v[0], "change_pct": pct(v[1], v[0]), "symptom_pct": pct(v[2], v[0]),
                                         "eojeol_median": statistics.median(v[3])}
                                     for s, v in sorted(res["trend"][dom].items()) if v[0] >= 300},
                      "by_third": {["early", "middle", "late"][k]: pct(v[1], v[0]) for k, v in sorted(res["third"][dom].items())}}
    # 다른 상태보다 두드러지는 말하는 습관 → speech_rules.say
    labels = yaml.safe_load((ROOT / "content" / "condition_profiles.yaml").read_text(encoding="utf-8"))["habits"]["labels"]
    rules = {}
    for dom in doms:
        others = [d for d in doms if d != dom]
        cand = []
        for k, v in list(style[dom].items()) + [("c_" + k, v) for k, v in content[dom].items()]:
            if k not in labels or v < 5:
                continue
            base = statistics.mean((style[o].get(k) if not k.startswith("c_") else content[o].get(k[2:], 0)) or 0 for o in others)
            cand.append((v / (base + 2), k, v))
        cand.sort(reverse=True)
        unfinished = style[dom]["unfinished"]
        # 글로 쓰는 AI 대사의 말줄임표 ≈ 말끝을 맺지 않은 턴. 그 비율을 상한으로 쓴다 [데이터 환산, 0.1~0.35]
        rules[dom] = {"ellipsis_max": round(min(0.35, max(0.1, unfinished / 100)), 2),
                      "say": [f"{labels[k]}가 다른 상태보다 조금 잦다(데이터 {v}%)" for r, k, v in cand[:3] if r >= 1.1]
                      or [f"{labels[k]}(데이터 {v}%)" for _, k, v in sorted(((0, k, v) for _, k, v in cand), key=lambda x: -x[2])[:3]]}
    # 되묻기(ask_back)와 짧은 답(minimal)의 상태별 배수 = 그 상태 비율 / 4개 상태 평균 [데이터 비율 + 설계 환산, 0.4~1.6]
    qmean = statistics.mean(style[d]["question"] for d in doms)
    smean = statistics.mean(shape[d]["short_le3_pct"] for d in doms)
    clamp = lambda x: round(min(1.6, max(0.4, x)), 1)  # noqa: E731
    act = {d: {"ask_back": clamp(style[d]["question"] / qmean), "minimal": clamp(shape[d]["short_le3_pct"] / smean)} for d in doms}
    act["ALC"].update({"minimize": 1.5, "yes_but": 1.3})        # [문헌 miller2013 양가감정·유지 대화, 설계 배수]
    pats = {}
    for pid, (dom, labs, label, say, ex, limit) in PATTERNS.items():
        rows = turns.get(dom, [])
        hit = [r for r in rows if r[3] & set(labs)]
        pats[pid] = {"domain": dom, "label": label, "say": say, "example": ex, "limit": limit, "data_labels": labs,
                     "data": {"turn_pct": pct(len(hit), len(rows)), "clients": len({r[5] for r in hit}),
                              "of_clients": len(meta[dom]["clients"])},
                     "evidence": ref_of(rows, labs)}
    return {
        "source": {"dataset": "AI허브 16. 심리상담 데이터(개방데이터) — 실제 상담 회기 전사와 문단 라벨",
                   "files": f"라벨 JSON {sum(m['sessions'] for m in meta.values())}회기(4개 영역) / 원본 {root.as_posix()}",
                   "alcohol_rule": f"중독군 {len(add_ids)}명 중 회기 전체에서 술 낱말 {ALC_MIN}회 이상이고 다른 대상(담배·스마트폰·게임 등)보다 "
                                   f"많은 {len(alc_ids)}명만 ALC로 쓴다",
                   "unit": "턴(내담자 문단). 맞장구만 한 턴과 검사 문항에 답한 턴은 습관 비율에서 뺀다",
                   "review": "통계는 규칙으로 센 값. 패턴 문장은 라벨 붙은 문단을 읽고 AI가 정리한 해석이며 전문가 검수 전",
                   "built_by": "tools/build_counsel_data.py"},
        "state_domain": {"depression": "DEP", "bipolar_dep": "DEP", "anxiety": "ANX", "alcohol": "ALC", "normal": "NOR"},
        "unit": "turn",
        "shape": shape, "style_stats": style, "content_rates": content, "topics": topics,
        "response": response, "session_trend": trend, "speech_rules": rules, "act_weights": act, "patterns": pats,
    }


HEADER = """# 상태별 말하는 모습(데이터 근거). tools/build_counsel_data.py가 만든다 — 손으로 고치지 말고 그 파일을 고쳐 다시 만든다.
#
# 출처: AI허브 '16. 심리상담 데이터'(개방데이터). 실제 상담 회기 전사 + 문단마다 붙은 증상·변화·상담 기법 라벨.
#   - 우울증·불안장애·일반군은 군 그대로, 중독군은 술이 주 대상인 내담자만 ALC로 쓴다(source.alcohol_rule).
#   - 단위는 '턴'(내담자 문단)이다. 맞장구만 한 턴(네, 그렇죠)과 검사 문항에 답한 턴(6번, 1점)은 습관 비율에서 뺀다.
#   - 비율 = 그 특징이 한 번이라도 든 턴의 비율(%). 말줄임표는 전사에서 적지 않아 세지 않고, 대신 '말끝을 맺지 않은 턴'(unfinished)을 센다.
#   - 원문 발화는 여기에 옮기지 않는다(재배포 금지). 근거는 '파일명#문단 번호'로만 남긴다. example은 팀이 새로 쓴 문장이다.
#   - 진단 근거가 아니다. 자살·자해 라벨은 주제 목록에서 뺀다(위기는 카드의 crisis 블록만 쓴다).
# 이전 출처(웰니스 대화 스크립트, 챗봇용 한 줄 발화 우울 93·불안 99·알코올 23개)는 2026-11-22에 이 데이터로 바꿨다.
"""


def write_doc(out: dict, path: Path) -> None:
    sh, st, ct, rs, tr = out["shape"], out["style_stats"], out["content_rates"], out["response"], out["session_trend"]
    doms = list(sh)
    L = ["# 심리상담 데이터 분석 — AI 내담자 말하기 특징의 근거", "",
         "`tools/build_counsel_data.py`가 만든다. 원문은 옮기지 않고 비율만 적는다. 상태 = 우리 앱의 내담자 상태와 대응하는 데이터 군.", "",
         "## 1. 데이터", "", "| 군 | 내담자 | 회기 | 내담자 턴 | 나이 중앙값 | 여성 회기 % | 맞장구만 % | 검사 답 % |", "|---|---|---|---|---|---|---|---|"]
    for d in doms:
        s = sh[d]
        L.append(f"| {d} {DOM_LABEL[d]} | {s['clients']} | {s['sessions']} | {s['client_turns']} | {s['age_median']} | {s['female_pct']} | "
                 f"{s['backchannel_pct']} | {s['questionnaire_pct']} |")
    L += ["", out["source"]["alcohol_rule"] + ".", "",
          "## 2. 턴 모양 (맞장구·검사 답 뺀 턴)", "", "| 군 | 어절 중앙값 | 어절 25~75% | 10~90% | 3어절 이하 % | 한 문장 % | 세 문장 이상 % |",
          "|---|---|---|---|---|---|---|"]
    for d in doms:
        s = sh[d]
        L.append(f"| {d} | {s['eojeol_median']} | {s['eojeol_p25_p75']} | {s['eojeol_p10_p90']} | {s['short_le3_pct']} | "
                 f"{s['one_sentence_pct']} | {s['three_plus_pct']} |")
    keys = [k for k in st[doms[0]] if k != "n_turns"]
    L += ["", "## 3. 말하는 습관 (턴 비율 %)", "", "| 특징 | " + " | ".join(doms) + " |", "|---|" + "---|" * len(doms)]
    for k in keys:
        L.append(f"| {k} | " + " | ".join(str(st[d][k]) for d in doms) + " |")
    for k in ct[doms[0]]:
        L.append(f"| c_{k} | " + " | ".join(str(ct[d].get(k, '-')) for d in doms) + " |")
    if "ALC" in ct:
        for k in [k for k in ct["ALC"] if k.startswith("drink_")]:
            L.append(f"| c_{k} | " + " | ".join(str(ct[d].get(k, '-')) for d in doms) + " |")
    L += ["", "## 4. 자주 꺼내는 이야기 (라벨이 붙은 턴 %, 상위 10)", ""]
    for d in doms:
        L.append(f"- **{d}**: " + ", ".join(f"{t['label']} {t['pct']}" for t in out["topics"][d][:10] if t["key"] not in NO_PROMPT))
    L += ["", "## 5. 상담자 말 바로 다음 내담자 턴", "",
          "open_q = 열린 질문(어떤·어떻게·무엇…), closed_q = 닫힌 질문, statement = 질문 없는 말. 기법 이름은 상담사 문단 라벨.", "",
          "| 군 | 상담자 말 | n | 다음 턴 어절 중앙값 | 평균 | 맞장구만 % | 변화 라벨 % |", "|---|---|---|---|---|---|---|"]
    for d in doms:
        for kind, v in rs[d].items():
            L.append(f"| {d} | {NAME.get(kind, kind)} | {v['n']} | {v['next_eojeol_median']} | {v['next_eojeol_mean']} | "
                     f"{v['backchannel_pct']} | {v['change_pct']} |")
    L += ["", "## 6. 회기가 지나며 (변화 라벨·증상 라벨이 붙은 턴 %)", ""]
    for d in doms:
        bs = tr[d]["by_session"]
        L.append(f"- **{d}** 회기별 변화 %: " + ", ".join(f"{s}회 {v['change_pct']}" for s, v in bs.items())
                 + " / 증상 %: " + ", ".join(f"{s}회 {v['symptom_pct']}" for s, v in bs.items())
                 + f" / 한 회기 안 앞·중간·뒤 변화 %: {tr[d]['by_third']}")
    L += ["", "## 7. 말하는 모습 패턴", "", "| id | 군 | 이름 | 데이터 라벨 | 턴 % | 보인 내담자 |", "|---|---|---|---|---|---|"]
    for pid, p in out["patterns"].items():
        L.append(f"| {pid} | {p['domain']} | {p['label']} | {', '.join(NAME[x] for x in p['data_labels'])} | {p['data']['turn_pct']} | "
                 f"{p['data']['clients']}/{p['data']['of_clients']} |")
    L += ["", "## 8. 한계", "",
          "- 라벨은 데이터 제공 측 작업자가 붙였다. 우리 팀은 라벨 기준을 검수하지 않았다.",
          "- 말 습관은 규칙(낱말 목록·형태소)으로 센 값이라 의미까지 맞는지는 표본을 사람이 봐야 한다.",
          "- 전사는 말한 것을 받아 적은 글이라, 글로 쓰는 AI 대사와 그대로 같을 수는 없다(말줄임표 등). 비율은 방향과 크기의 기준으로 쓴다.",
          "- 상담 기법 다음 턴 비교는 같은 회기 안의 단순 비교다. 기법이 원인이라는 뜻이 아니다.",
          "- 회기 수·내담자 수가 군마다 다르고, 중독군 중 술 내담자는 일부라 ALC 표본이 가장 작다.", ""]
    path.write_text("\n".join(L), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT / "data" / "raw_counsel16"))
    ap.add_argument("--dry", action="store_true", help="파일을 쓰지 않고 요약만 출력")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    root = Path(a.root)
    docs, alc_ids, add_ids = read_all(root)
    print("회기 파일", len(docs), "알코올 내담자", len(alc_ids), "/ 중독", len(add_ids))
    res = analyze(docs, alc_ids)
    print({d: len(v) for d, v in res["turns"].items()}, "턴 특징 세는 중", flush=True)
    feats = features(res["turns"])
    out = build(res, feats, root.relative_to(ROOT) if root.is_relative_to(ROOT) else root, alc_ids, add_ids)
    text = HEADER + yaml.safe_dump(out, allow_unicode=True, sort_keys=False, width=180, default_flow_style=None)
    if a.dry:
        print(text[:6000])
        return 0
    OUT_YAML.write_text(text, encoding="utf-8")
    write_doc(out, OUT_DOC)
    print("저장:", OUT_YAML, OUT_DOC)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
