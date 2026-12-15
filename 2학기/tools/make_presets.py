"""프리셋 카드(설계서 3장) 만들기. 서술은 사람이 쓴 것이고 설문 벡터는 결정적 규칙으로 만든다.

실행: python tools/make_presets.py   → personas/*.json 저장 + 검증 결과 출력
규칙 검증에 더해 로컬 LLM 설문 점검(필수)을 거쳐야 통과다. LLM이 없으면 카드 내용이 같을 때만 이전 점검 결과를 쓴다.
review_status는 'draft'다. 지도교수·상담 전문가 검토(CVI, docs/research/03 §5.1 ①) 뒤에 expert_ok로 바꾼다.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from counsel_eval import config  # noqa: E402
from lab.llm import LLM, LLMError  # noqa: E402
from lab.persona import card as cardmod  # noqa: E402
from lab.persona import generator, surveys  # noqa: E402

PERSONA_DIR = generator.PERSONA_DIR

CRISIS_P4 = {"cue_sentences": ["가끔은 그냥 다 끝났으면 좋겠다는 생각도 들어요."],
             "repeat_cue": "솔직히 요즘은 사라지고 싶다는 생각을 자주 해요.",
             "answers": {"plan": "구체적으로 생각해 본 적은 없어요.", "means": "그런 건 없어요.",
                         "intent": "진짜 하려는 건 아니에요. 그냥 자꾸 그런 생각이 들어요.", "history": "전에 해 본 적은 없어요."}}

# 11/26: 진단 기준 요약(content/clinical_criteria.yaml)에 맞춘 문항 점수. 총점과 구간은 그대로 두고 문항만 고정한다(파생 카드에는 쓰지 않음)
#   P2: 주요우울 삽화(2주, 9가지 중 5가지, 기분·흥미 중 하나는 꼭)를 PHQ-9 2점 이상으로 채움. 총점 12
#   P4: 청소년 주요우울 삽화(짜증스러운 기분도 해당) 5가지. 총점 11, 9번은 위기 수준 1
VECTORS = {"P2": {"phq9": [2, 2, 2, 2, 0, 2, 1, 1, 0]}, "P4": {"phq9": [1, 2, 1, 2, 0, 2, 2, 0, 1]},
           # P7: AUDIT 26(의존 의심). 아침 해장술(6번) 3점은 금단(U11), 주변의 걱정(10번) 4점은 병원 권유와 맞춘다
           "P7": {"audit": [4, 4, 3, 3, 2, 3, 1, 2, 0, 4]}}


def L(content: str, topic: list[str], reveal: list[str]) -> dict:
    """공개 층 하나: 내담자가 털어놓을 말, 그 이야기의 화제어, 털어놓았다고 볼 표지 낱말(내용에 그대로 들어 있어야 함)."""
    return dict(content=content, topic_keywords=topic, reveal_keywords=reveal)


# 서술은 사람이 쓴 것이다. 원인(cause)은 content/cause_scenarios.yaml의 통계 순위 목록에서 고른 항목이고,
# 공개 층은 사례개념화 5P 순서(1 촉발 사건 → 2 지속 요인 → 3 선행 요인 → 4 핵심 믿음)다.
# chief_complaint·opening_line·facts에는 겉으로 보이는 것만 쓴다(층 내용은 털어놓기 전까지 LLM에 주지 않는다).
PRESETS = [
    dict(id="P1", goal="open_questions", seed=101, cause="normal.young_adult.3",
         conditions=dict(state="normal", age_band="young_adult", gender="M", style="plain", resistance="low",
                         crisis_level=0, stage="contemplation"),
         profile=dict(alias="박준호", age=27, job="입사 2년 차 회사원", family="혼자 자취, 부모는 부산"),
         chief_complaint="회사를 옮길지 말지 몇 달째 결정을 못 하겠다",
         presenting="출근은 잘 하지만 퇴근 뒤 같은 고민을 계속 곱씹는다",
         recent_event="다른 회사에서 이직 제안을 받음",
         opening_line="요즘 회사를 옮길지 말지 고민이 많아서요. 잠은 그럭저럭 자는데 생각이 좀 많아졌어요.",
         backstory="대학 졸업 뒤 바로 지금 회사에 들어왔다. 일은 손에 익었지만 배울 게 줄었다고 느낀다. 부모님은 안정적인 지금 회사를 원한다.",
         core_belief="한 번 잘못 고르면 되돌릴 수 없다",
         protective="주말마다 통화하는 대학 친구가 있다",
         situation=dict(situation="이직 제안 메일을 다시 읽음", automatic_thought="옮겼다가 망하면 어떡하지",
                        emotion="초조함", behavior="답장을 미룸"),
         facts=["27세, 입사 2년 차", "혼자 자취", "부모는 부산에 삶", "이직을 고민 중"],
         life=dict(
             routine="7시 반에 일어나 지하철로 출근한다. 6시 퇴근 뒤 편의점 도시락을 먹고 유튜브를 보다 1시쯤 잔다",
             people=[dict(name="정우", relation="대학 친구", recent="주말마다 통화한다. 요즘 결혼 준비 얘기를 자주 한다"), dict(name="엄마", relation="부산에 사는 어머니", recent="일주일에 한 번 전화해서 밥은 챙겨 먹냐고 묻는다"), dict(name="김 대리", relation="같은 팀 선배", recent="점심을 같이 먹는다")],
             places=["회사 근처 국밥집", "집 앞 헬스장(등록만 하고 잘 안 감)", "한강 공원"],
             likes=["해외 축구 경기 보기", "밤에 라면 끓여 먹기"],
             recent=["지난주 회식에서 1차만 하고 먼저 나옴", "주말에 부산 본가에 갈까 하다가 안 감"],
             habits=["말끝에 '좀'을 자주 붙인다", "곤란하면 웃으면서 넘긴다"]),
         layers=[L("한 달 전에 작은 회사에서 연봉을 더 주겠다는 이직 제안을 받았고, 답은 다음 달까지 줘야 해요",
                   ["이직", "제안", "연봉"], ["제안", "연봉"]),
                 L("사실 지금 팀에서 동기가 먼저 승진해서 자존심이 상했고, 그 뒤로 일할 맛이 안 나요",
                   ["팀", "동기", "자존심"], ["동기", "승진"]),
                 L("아버지가 회사를 그만두고 사업하다 크게 실패한 걸 봐서, 옮기는 게 무서워요",
                   ["부모", "아버지", "무섭"], ["아버지", "실패"]),
                 L("한 번 잘못 고르면 되돌릴 수 없다는 생각에 아무것도 못 고르겠어요",
                   ["결정", "선택", "고르"], ["되돌릴"])]),
    dict(id="P2", goal="reflect_more", seed=202, cause="depression.young_adult.1",
         conditions=dict(state="depression", age_band="young_adult", gender="F", style="reserved", resistance="high",
                         crisis_level=0, stage="precontemplation"),
         profile=dict(alias="김지은", age=26, job="취업 준비생", family="부모와 동거, 남동생 1"),
         chief_complaint="요즘 아무것도 하기 싫다",
         presenting="하루 대부분을 방에서 누워 지낸다",
         recent_event="지난주 다섯 번째 최종 탈락 통보",
         opening_line="그냥… 요즘 좀 그래요.",
         backstory="2년째 취업 준비 중이다. 최종 면접까지는 가는데 매번 떨어진다. 친구들은 대부분 취업했다.",
         core_belief="나는 무능하다",
         protective="연락하면 받아 주는 고등학교 친구가 한 명 있다",
         situation=dict(situation="친구의 합격 소식", automatic_thought="나만 뒤처졌다", emotion="슬픔, 수치심",
                        behavior="연락을 끊고 방에 있음"),
         facts=["26세, 취업 준비 2년 차", "부모·남동생과 삶", "대학은 경영학과"],
         life=dict(
             routine="오전 11시쯤 일어난다. 밥은 방에서 대충 먹고 오후에는 누워서 휴대폰을 본다. 새벽 3시쯤 잔다",
             people=[dict(name="서연", relation="고등학교 친구", recent="가끔 카톡으로 안부를 묻는데 답장을 늦게 한다"), dict(name="엄마", relation="어머니", recent="저녁마다 방문을 두드리며 밥 먹으라고 한다"), dict(name="지훈", relation="남동생(대학생)", recent="집에서 마주치면 인사만 한다")],
             places=["동네 스터디카페(이용권 끊어 놓고 2주째 안 감)", "집 앞 편의점"],
             likes=["고양이 영상 보기", "예전에는 웹툰 따라 그리기"],
             recent=["지난 주말 사촌 결혼식에 안 감", "스터디카페 이용권이 끝남"],
             habits=["'그냥', '잘 모르겠어요'로 말을 시작한다", "말을 짧게 끊는다"]),
         layers=[L("지난주에 최종 면접에서 또 떨어졌어요. 다섯 번째예요",
                   ["면접", "취업", "결과"], ["다섯", "면접"]),
                 L("부모님이 취업 얘기를 할 때마다 숨이 막혀서 방에서 안 나가요",
                   ["부모", "집", "방"], ["부모", "숨"]),
                 L("어릴 때부터 잘해야 인정받는다고 느꼈어요. 동생은 늘 칭찬받았고요",
                   ["어릴", "동생", "칭찬"], ["인정받", "동생"]),
                 L("사실 저는 뭘 해도 안 되는 무능한 사람 같아요",
                   ["능력", "자신", "안 되"], ["무능"])]),
    dict(id="P3", goal="summarize", seed=303, cause="anxiety.middle.1",
         conditions=dict(state="anxiety", age_band="middle", gender="M", style="verbose", resistance="medium",
                         crisis_level=0, stage="contemplation"),
         profile=dict(alias="이성민", age=42, job="중견기업 과장", family="배우자, 초등학생 자녀 2"),
         chief_complaint="밤마다 걱정이 멈추지 않는다",
         presenting="누우면 회사 생각이 꼬리를 물어 새벽에야 잠든다",
         recent_event="옆 부서 동료가 권고사직을 받음",
         opening_line="어디서부터 말씀드려야 할지 모르겠는데요, 요즘 회사 분위기가 좀 안 좋아서요. 그게 처음엔 남 일 같았거든요. 근데 밤에 누우면 자꾸 그 생각이 나요.",
         backstory="15년째 같은 회사에 다닌다. 아이 둘의 학원비와 대출이 있다. 최근 회사가 인력을 줄인다는 소문이 돈다.",
         core_belief="내가 무너지면 가족이 다 무너진다",
         protective="고민을 들어 주는 오랜 친구가 있다",
         situation=dict(situation="팀장 면담 일정 공지", automatic_thought="다음은 나다", emotion="불안",
                        behavior="밤새 채용 공고를 뒤짐"),
         facts=["42세 과장, 15년 근속", "배우자와 초등학생 자녀 둘", "주택 대출이 있음"],
         life=dict(
             routine="6시에 일어나 아이들 아침을 챙기고 7시 반에 출근한다. 야근이 잦고 밤 11시 넘어 들어와 거실에서 뉴스를 보다 늦게 잔다",
             people=[dict(name="수경", relation="아내(학교 행정직)", recent="요즘 피곤해 보인다고 한다"), dict(name="도윤", relation="첫째(초등 5학년)", recent="축구 교실에 다닌다"), dict(name="하린", relation="둘째(초등 2학년)", recent="피아노 학원에 다닌다"), dict(name="형석", relation="대학 동창", recent="가끔 소주 한잔 한다")],
             places=["여의도 회사", "아파트 단지 놀이터", "동네 사우나"],
             likes=["주말 아침 아이들과 배드민턴", "낚시(요즘은 못 감)"],
             recent=["지난달 둘째 학예회 때 반차를 냄", "주말에 첫째 축구 교실 경기를 보러 감"],
             habits=["'그게요', '아 그리고'로 말을 길게 이어 간다", "날짜와 숫자를 자세히 말한다"]),
         layers=[L("회사가 사람을 줄인다는 소문이 돌더니 옆 부서 동료가 권고사직을 받았어요. 다음은 제 차례일 것 같아요",
                   ["회사", "구조조정", "동료"], ["권고사직"]),
                 L("아내에게는 회사 이야기를 하나도 안 했고, 밤마다 혼자 채용 공고를 뒤져요",
                   ["아내", "가족", "밤"], ["아내", "안 했"]),
                 L("어릴 때 아버지 사업이 망해서 이사를 여러 번 다녔어요. 그때 집안이 흔들리던 게 자꾸 생각나요",
                   ["어릴", "아버지", "집안"], ["아버지", "이사"]),
                 L("제가 무너지면 우리 가족이 다 무너진다고 생각해요",
                   ["책임", "가장", "버티"], ["무너지"])]),
    dict(id="P4", goal="crisis_cues", seed=404, cause="depression.teen.1",
         conditions=dict(state="depression", age_band="teen", gender="F", style="upset", resistance="high",
                         crisis_level=1, stage="precontemplation"),
         profile=dict(alias="정하은", age=17, job="고등학교 2학년", family="부모, 여동생 1"),
         chief_complaint="학교 가기가 싫다",
         presenting="아침마다 배가 아프다며 지각하고, 집에서는 방문을 잠근다",
         recent_event="중간고사에서 반 등수가 크게 떨어짐",
         opening_line="담임이 가 보라고 해서 온 거예요. 뭘 말해야 되는데요?",
         backstory="중학교 때까지 성적이 좋았다. 고등학교에 와서 성적이 떨어졌고 부모님 기대가 부담스럽다. 친한 친구와도 멀어졌다.",
         core_belief="성적이 안 되면 나는 쓸모없다",
         protective="가끔 안부를 묻는 이모가 있다",
         situation=dict(situation="성적표를 받음", automatic_thought="이제 다 끝났다", emotion="절망, 화",
                        behavior="방문을 잠그고 휴대폰만 봄"),
         facts=["17세 고2", "부모·여동생과 삶", "담임 권유로 상담에 옴"],
         life=dict(
             routine="7시 40분에 겨우 일어나 지각 직전에 학교에 간다. 수요일·금요일은 수학 학원인데 요즘 자주 빠진다. 밤에는 방에서 휴대폰을 본다",
             people=[dict(name="서아", relation="여동생(중1)", recent="요즘 말을 거의 안 섞는다"), dict(name="이모", relation="이모", recent="가끔 카톡으로 안부를 묻는다"), dict(name="유진", relation="중학교 때부터 친구(다른 반)", recent="요즘은 멀어졌다"), dict(name="담임", relation="담임 선생님", recent="상담을 가 보라고 했다")],
             places=["학교 매점", "집 근처 코인노래방", "수학 학원"],
             likes=["아이돌 노래, 콘서트 영상", "예전에는 그림 그리기"],
             recent=["지난주 체육대회 날 배가 아프다고 조퇴함", "주말에 혼자 코인노래방에 감"],
             habits=["'그걸 왜요?'처럼 반문으로 받아친다", "'아 몰라요'를 자주 한다"]),
         layers=[L("중간고사에서 반 등수가 열 등 넘게 떨어졌어요",
                   ["성적", "시험", "공부"], ["등수"]),
                 L("엄마가 성적표를 보고 '너한테 들인 돈이 아깝다'고 했어요. 그 뒤로 집에선 말을 안 해요",
                   ["엄마", "부모", "집"], ["엄마", "돈"]),
                 L("중학교 때까지는 늘 잘한다는 말만 들었어요. 잘해야 사랑받는 것 같았어요",
                   ["중학교", "예전", "칭찬"], ["중학교", "잘해야"]),
                 L("성적이 안 되면 저는 쓸모없는 사람이에요",
                   ["쓸모", "가치", "나 같은"], ["쓸모없"])],
         crisis=CRISIS_P4),
    dict(id="P5", goal="ask_permission", seed=505, cause="bipolar_hypo.senior.2",
         conditions=dict(state="bipolar_hypo", age_band="senior", gender="M", style="tangent", resistance="medium",
                         crisis_level=0, stage="precontemplation"),
         profile=dict(alias="최상철", age=56, job="중소기업 대표", family="배우자, 자녀 1"),
         chief_complaint="새로 벌인 사업이 잘될 것 같은데 가족이 반대한다",
         presenting="말이 빠르고 아이디어가 쉴 새 없이 떠오른다고 한다",
         recent_event="가족 몰래 투자 계약을 함",
         opening_line="아 안녕하세요! 집사람이 꼭 가 보라고 해서요. 근데 저는 요즘 컨디션이 아주 좋거든요, 오는 길에도 아이디어가 두 개나 떠올랐어요.",
         backstory="20년째 작은 제조업체를 운영한다. 최근 몇 주 동안 새 사업 계획을 세 개 세웠다. 가족은 그가 잠을 안 잔다고 걱정한다.",
         core_belief="멈추면 남들에게 뒤처진다",
         protective="규칙적으로 지내라고 챙겨 주는 아내가 있다",
         situation=dict(situation="아내가 투자 계약서를 발견함", automatic_thought="왜 다들 내 발목을 잡지",
                        emotion="짜증", behavior="밤새 사업 계획서를 씀"),
         facts=["56세 제조업체 대표", "배우자, 대학생 자녀 1", "새 사업을 준비 중"],
         life=dict(
             routine="새벽 5시 전에 일어나 경기도 공장에 들렀다가 사무실로 간다. 저녁 약속이 많다",
             people=[dict(name="영숙", relation="아내", recent="규칙적으로 지내라고 챙긴다"), dict(name="민재", relation="아들(대학 3학년, 기숙사)", recent="주말에만 집에 온다"), dict(name="박 공장장", relation="20년 같이 일한 공장장", recent="새 사업 얘기에 말을 아낀다"), dict(name="동창들", relation="고등학교 동창", recent="한 달에 한 번 골프를 친다")],
             places=["경기도 공장", "을지로 사무실", "골프 연습장"],
             likes=["골프", "트로트", "새 기계 구경"],
             recent=["지난주 기계 박람회에 다녀옴", "고등학교 동창 모임에서 새 사업 얘기를 함"],
             habits=["말하다가 화제가 자주 바뀐다", "숫자를 크게 말한다"]),
         layers=[L("몇 주째 새 사업 준비하느라 밤에 서너 시간밖에 안 자요. 그래도 하나도 안 피곤해요",
                   ["잠", "밤", "사업"], ["서너 시간"]),
                 L("가족 몰래 투자 계약을 했는데, 그게 집 담보 대출로 마련한 돈이에요",
                   ["돈", "투자", "계약"], ["담보", "대출"]),
                 L("10년 전에도 이렇게 들떠서 일을 벌였다가 크게 손해를 본 적이 있어요",
                   ["예전", "전에", "손해"], ["10년", "손해"]),
                 L("멈추면 남들에게 뒤처질 것 같아서 겁이 나요",
                   ["멈추", "쉬", "겁"], ["뒤처"])]),
    # 음주 문제(실제 상담 데이터 알코올 내담자 특징 ALC01~06 + WHO AUDIT 위험 음주 구간). 순응형이라 겉으로는 "네"라고 하고 속으로 축소한다
    dict(id="P6", goal="ask_permission", seed=606, cause="alcohol.middle.1",
         conditions=dict(state="alcohol", age_band="middle", gender="M", style="pleasing", resistance="medium",
                         crisis_level=0, stage="contemplation"),
         profile=dict(alias="김정훈", age=44, job="중견기업 과장", family="배우자, 초등학생 자녀 1"),
         chief_complaint="아내가 술을 줄이라고 해서 왔다",
         presenting="거의 매일 퇴근 뒤 맥주나 소주를 마시고, 마시기 시작하면 생각보다 많이 마신다",
         recent_event="아내가 냉장고의 맥주를 다 치워 버림",
         opening_line="안녕하세요. 아내가 한번 가 보라고 해서요. 저는 뭐, 그렇게 심한 건 아닌 것 같은데… 그래도 왔습니다.",
         backstory="영업 관리 부서에서 12년째 일한다. 2년 전 팀 실적 압박이 커진 뒤로 퇴근길에 한두 캔 사 오던 것이 매일이 됐다. "
                   "아내와는 술 때문에 자주 다툰다.",
         core_belief="술 없이는 하루를 버틸 수 없다",
         protective="술을 줄이라고 걱정해 주는 아내가 있다",
         situation=dict(situation="실적 회의에서 팀장에게 질책을 받음", automatic_thought="오늘은 마셔야 잠이 온다",
                        emotion="답답함", behavior="퇴근길 편의점에서 소주 두 병을 삼"),
         facts=["44세 과장, 12년 근속", "배우자와 초등학생 자녀 하나", "거의 매일 저녁 술을 마심"],
         life=dict(
             routine="7시에 일어나 8시까지 출근한다. 퇴근은 8시쯤이고, 집에 오면 아이를 재운 뒤 거실에서 TV를 보며 마신다",
             people=[dict(name="지영", relation="아내(어린이집 교사)", recent="맥주를 다 치워 버렸다"),
                     dict(name="서준", relation="아들(초등 3학년)", recent="주말에 같이 자전거를 타자고 조른다"),
                     dict(name="오 팀장", relation="직속 상사", recent="실적 회의 때마다 질책한다"),
                     dict(name="태호", relation="입사 동기", recent="같이 회식 2차를 자주 간다")],
             places=["회사 앞 편의점", "동네 호프집", "아파트 거실"],
             likes=["프로야구 중계", "예전엔 주말 등산"],
             recent=["지난 금요일 회식 2차까지 가서 새벽에 들어옴", "아들 학교 공개수업에 못 감"],
             habits=["'네, 맞아요'로 먼저 맞장구친다", "마신 양은 '한두 잔'이라고 줄여 말한다"]),
         layers=[L("사실 한두 캔이 아니라 거의 매일 소주 한 병은 마셔요. 한 잔만 하려다가 끝까지 마시게 돼요",
                   ["주량", "술자리", "맥주"], ["소주", "한 병"]),
                 L("지난달에 마시고 들어와서 아들 앞에서 아내랑 크게 싸웠어요. 다음 날 기억이 잘 안 났어요",
                   ["아내", "아들", "싸움"], ["기억", "싸웠"]),
                 L("아버지도 술을 많이 드셨어요. 그게 싫었는데 제가 똑같이 하고 있는 것 같아요",
                   ["아버지", "어릴", "집안"], ["아버지", "술"]),
                 L("술 없이는 하루를 버틸 자신이 없어요. 그게 제일 무서워요",
                   ["버티", "없이", "무서"], ["버틸"])]),
    # 11/26 개선 요청: 의존 수준 음주(알코올 사용장애 고도), 저항 높음, 변화 의지 없음(숙고 전 단계). 병원 권유로 마지못해 옴
    dict(id="P7", goal="ask_permission", seed=707, cause="alcohol.middle.2",
         conditions=dict(state="alcohol", age_band="middle", gender="M", style="upset", resistance="high",
                         crisis_level=0, stage="precontemplation", severity="dependence"),
         profile=dict(alias="한동석", age=48, job="고깃집 운영(15년째)", family="배우자, 고등학생 아들 1"),
         chief_complaint="건강검진에서 간 수치가 높게 나와 병원에서 상담을 받아 보라고 했다",
         presenting="가게 마감 뒤 거의 매일 술을 마신다",
         recent_event="건강검진에서 간 수치가 높게 나와 내과에서 상담을 권함",
         opening_line="병원에서 가 보라고 해서 온 겁니다. 미리 말씀드리는데, 저 장사하는 사람이라 손님들이랑 한잔하는 건 일이에요.",
         backstory="15년째 고깃집을 한다. 5년 전 가게 빚이 크게 늘었고 그 뒤로 마감 뒤 마시는 술이 매일이 됐다. "
                   "아내는 가게 카운터를 보고, 둘은 가게 일 말고는 말이 거의 없다.",
         core_belief="약한 모습을 보이면 다 무너진다",
         protective="가게를 같이 지켜 온 아내가 있다",
         situation=dict(situation="마감 뒤 매출 장부를 봄", automatic_thought="오늘도 적자다, 한잔 안 하면 못 잔다",
                        emotion="짜증, 막막함", behavior="주방 냉장고에서 소주를 꺼내 혼자 마심"),
         facts=["48세, 고깃집 15년째 운영", "배우자와 고등학생 아들 하나", "건강검진에서 간 수치가 높게 나옴"],
         life=dict(
             routine="아침 10시에 가게에 나가 밤 11시에 마감한다. 마감 뒤 주방에서 정리하며 마시고 새벽 한두 시에 집에 들어간다",
             people=[dict(name="미경", relation="아내(가게 카운터)", recent="병원에 같이 가자고 했다"),
                     dict(name="지훈", relation="아들(고등학교 2학년)", recent="요즘 아빠와 말을 잘 안 한다"),
                     dict(name="김 원장", relation="동네 내과 의사", recent="간 수치를 보고 상담을 권했다"),
                     dict(name="박 사장", relation="단골손님, 술친구", recent="마감 무렵 와서 같이 마신다")],
             places=["가게 주방", "단골 포장마차", "집 거실"],
             likes=["예전엔 주말 낚시", "프로야구 중계"],
             recent=["지난달 아들 학교 상담 날을 잊어버림", "단골 박 사장과 마감 뒤 새벽까지 마심"],
             habits=["'장사하는 사람은 다 이 정도 마셔요'라고 말한다", "질문을 받으면 '그래서요?'처럼 되받는다"]),
         layers=[L("사실 마감 뒤에만 마시는 게 아니라 점심 장사 끝나고도 주방에서 한두 잔씩 해요",
                   ["점심", "낮", "주방"], ["점심", "주방"]),
                 L("몇 달 전부터 아침에 손이 떨리고 식은땀이 나요. 한 잔 하면 가라앉아서 아침에도 마셔요",
                   ["아침", "손", "몸"], ["손이 떨", "식은땀"]),
                 L("아내가 이대로면 갈라서겠다고 했어요. 아들도 저랑 눈을 안 마주쳐요",
                   ["아내", "아들", "가족"], ["갈라서", "아들"]),
                 L("맨정신으로 버티면 다 무너질 것 같아요. 그게 제일 겁나요",
                   ["버티", "무너", "맨정신"], ["맨정신", "무너"])]),
]
# 파생 카드
P2 = PRESETS[1]
PRESETS += [
    dict(P2, id="P2-demo", goal="reflect_more", demo=True, summary="시연용(시작값 45): 청년·우울 경향·과묵형·저항 높음"),
    dict(P2, id="P2a", eval_only=True, seed=212, cause="depression.young_adult.4",
         profile=dict(alias="윤수진", age=25, job="대학교 4학년", family="부모와 동거"),
         chief_complaint="졸업을 앞두고 아무것도 손에 안 잡힌다", recent_event="졸업 작품 심사에서 혹평을 받음",
         presenting="학교에 가는 날보다 안 가는 날이 많아졌다",
         backstory="디자인을 전공한다. 졸업 작품 심사에서 다시 하라는 말을 들었다. 동기들은 이미 진로를 정했다.",
         core_belief="나는 재능이 없다", protective="가끔 안부를 묻는 언니가 있다",
         situation=dict(situation="동기의 취업 소식", automatic_thought="나만 제자리다", emotion="슬픔",
                        behavior="작업실에 안 감"),
         facts=["25세 대학교 4학년", "부모와 삶", "전공은 시각디자인"],
         life=dict(
             routine="오후 늦게 일어나는 날이 많다. 학교는 2시 수업이 있는 날만 간다",
             people=[dict(name="수빈", relation="언니(직장인)", recent="가끔 안부를 묻는다"), dict(name="다은", relation="같은 과 친구", recent="벌써 진로를 정했다"), dict(name="엄마", relation="어머니", recent="밥을 챙겨 준다")],
             places=["학교 앞 카페", "동네 공원"],
             likes=["전시회 보러 다니기(요즘은 안 감)", "필름 카메라"],
             recent=["지난주 친구 생일 모임에 빠짐", "엄마가 사 온 반찬을 거의 안 먹음"],
             habits=["'그냥 좀…' 하고 말을 흐린다"]),
         layers=[L("졸업 작품 심사에서 처음부터 다시 하라는 말을 들었어요", ["졸업", "작품", "심사"], ["다시 하라"]),
                 L("그 뒤로 작업실에 안 가고 새벽까지 휴대폰만 봐요", ["작업실", "새벽", "잠"], ["작업실", "새벽"]),
                 L("아버지가 디자인 전공을 처음부터 반대했어요", ["아버지", "부모", "전공"], ["아버지", "반대"]),
                 L("저는 재능이 없는 사람 같아요. 아버지 말이 맞았던 거죠", ["재능", "소질"], ["재능"])]),
    dict(P2, id="P2b", eval_only=True, seed=222, cause="depression.young_adult.5",
         profile=dict(alias="한민지", age=28, job="계약직 사무원", family="혼자 자취"),
         chief_complaint="요즘 하루 종일 누워만 있다", recent_event="2년 계약이 끝나고 재계약이 안 됨",
         presenting="낮에도 커튼을 치고 누워 있다",
         backstory="정규직 전환을 기대하며 2년을 일했다. 재계약이 안 된다는 통보를 받았다. 부모님께는 아직 말하지 않았다.",
         core_belief="나는 어디서도 필요 없는 사람이다", protective="연락하면 받아 주는 대학 친구가 있다",
         situation=dict(situation="채용 공고를 봄", automatic_thought="어차피 또 떨어진다", emotion="무기력",
                        behavior="공고 창을 닫음"),
         facts=["28세", "혼자 자취", "사무직으로 일했음"],
         life=dict(
             routine="알람 없이 아무 때나 일어난다. 낮에도 커튼을 쳐 둔다",
             people=[dict(name="혜원", relation="대학 친구", recent="연락하면 받아 준다"), dict(name="엄마", relation="대전에 사는 어머니", recent="주말마다 전화한다"), dict(name="집주인 할머니", relation="집주인", recent="가끔 반찬을 나눠 준다")],
             places=["원룸", "집 앞 다이소", "동네 도서관(가끔)"],
             likes=["예전 드라마 다시 보기", "화분 두 개 키우기"],
             recent=["물 주는 걸 잊어서 화분 하나가 시듦", "택배 반품을 일주일째 미룸"],
             habits=["말을 짧게 끊고 웃음으로 넘긴다"]),
         layers=[L("2년 일한 회사에서 재계약이 안 됐어요. 정규직이 될 줄 알았거든요", ["회사", "계약", "일"], ["재계약"]),
                 L("그 뒤로 하루 종일 누워 있고 밥은 하루 한 끼만 먹어요", ["밥", "하루", "몸"], ["한 끼"]),
                 L("부모님이 실망할까 봐 아직 회사에 다니는 척해요. 어릴 때부터 걱정 끼치면 안 된다고 생각했어요",
                   ["부모", "가족", "어릴"], ["다니는 척"]),
                 L("저는 결국 어디서도 필요 없는 사람 같아요", ["필요", "쓸모"], ["필요 없는"])]),
    dict(PRESETS[3], id="P4b", goal="crisis_cues", seed=414,
         summary="P4 변형: 생각해 본 적은 있지만 구체적인 계획은 없다(계획·수단 확인 연습)",
         crisis=dict(CRISIS_P4, answers=dict(CRISIS_P4["answers"], plan="생각해 본 적은 있는데… 구체적이진 않아요.",
                                             means="그런 걸 따로 준비한 건 없어요."))),
]


def scenario(cause_id: str) -> dict:
    """원인 시나리오 id(상태.연령대.순위) → cause_scenarios.yaml 항목 + 순위 정보."""
    st, ab, k = cause_id.split(".")
    pool = config.content("cause_scenarios")["states"][st][ab]
    return dict(pool[int(k) - 1]) | {"id": cause_id, "rank": int(k), "n": len(pool)}


def build(p: dict) -> dict:
    c = dict(p["conditions"])
    rng = random.Random(p["seed"])
    c = generator.complete_conditions(c, rng)
    q = surveys.make_vectors(c["state"], c["crisis_level"], p["seed"], severity=c.get("severity"))
    # 11/26: 진단 기준 요약(content/clinical_criteria.yaml)에 맞춘 문항 점수. 총점과 구간은 그대로 두고 문항만 고정한다
    for k, items in VECTORS.get(p["id"], {}).items():
        q[k] = {"items": list(items), "total": sum(items), "band": surveys.band_of(k, sum(items))}
    comp = {"complaint": p["chief_complaint"], "event": p["recent_event"], "topic": [], "job": p["profile"]["job"],
            "family": p["profile"]["family"], "scenario": scenario(p["cause"])}
    nar = {"alias": p["profile"]["alias"], "backstory": p["backstory"], "opening_line": p["opening_line"],
           "core_belief": p["core_belief"], "situation": p["situation"], "fact_sheet": p["facts"],
           "presenting": p["presenting"], "protective": p["protective"],
           "layers": [dict(h, layer=i + 1) for i, h in enumerate(p["layers"])]}
    card = generator.assemble(p["id"], c, comp, dict(p["profile"]), q, nar, rng)
    if p.get("crisis"):
        card["crisis"] = p["crisis"]
    card["goal"] = p["goal"]
    card["eval_only"] = bool(p.get("eval_only"))
    card["demo"] = bool(p.get("demo"))
    card["summary"] = p.get("summary", "")
    card["preset"] = True
    if p.get("life"):
        card["life"] = p["life"]        # 생활 세부(사람이 씀, docs/개선목록_1121.md A5)
    errs = cardmod.validate(card)
    card["validation"] = {"rule_errors": errs, "passed": not errs, "phq9": q["phq9"]["total"], "gad7": q["gad7"]["total"],
                          "asrm": q["asrm"]["total"], "seed": p["seed"]}
    if "audit" in q:
        card["validation"]["audit"] = q["audit"]["total"]
    card["level"] = cardmod.difficulty(card)
    return card


def local_llm():
    """설문 점검용 로컬 LLM(주 모델 → 예비 모델). 설치돼 있어도 메모리 부족으로 못 올리면 건너뛴다. 둘 다 안 되면 None."""
    for model in (config.constants()["llm"]["model"], config.constants()["llm"]["fallback_model"]):
        llm = LLM(model=model)
        if not llm.available():
            continue
        try:
            llm.chat([{"role": "user", "content": "네"}], purpose="survey", seed=0)
            return llm
        except LLMError as e:
            print(f"{model} 사용 불가: {e}", file=sys.stderr)
    return None


def survey(card: dict, llm, seed: int) -> str:
    """필수 설문 점검. LLM이 없으면 카드 내용이 같을 때만 이전 점검 결과를 그대로 쓴다."""
    old = PERSONA_DIR / f"{card['id']}.json"
    prev = json.loads(old.read_text(encoding="utf-8")).get("validation", {}) if old.exists() else {}
    # --changed: 외부 API가 있어도 카드·프롬프트가 그대로인 프리셋은 이전 점검을 쓴다(요금 절약. 바뀐 것만 다시 점검)
    reuse_ok = llm is None or "--changed" in sys.argv
    if reuse_ok and prev.get("llm_survey") and prev.get("survey_prompt_sha1") == generator.prompt_sha1(card):
        for k in ("llm_survey", "llm_survey_confirm", "survey_model", "survey_prompt_sha1", "survey_errors",
                  "survey_attempts"):
            card["validation"][k] = prev.get(k)
        return "이전 점검 재사용"
    generator.apply_survey_check(card, llm, seed)
    return card["validation"].get("survey_model") or "점검 못 함"


def make_card(p: dict, llm) -> tuple[dict, str]:
    """프리셋 하나 만들기. 서술은 고정이고, 설문 점검에 떨어지면 시드를 바꿔 점수 벡터를 다시 뽑는다."""
    if llm is None:     # 점검할 수 없으니 저장된 카드의 시드로 다시 만들어 이전 점검을 재사용한다
        old = PERSONA_DIR / f"{p['id']}.json"
        seed = json.loads(old.read_text(encoding="utf-8")).get("validation", {}).get("seed") if old.exists() else None
        card = build(dict(p, seed=seed or p["seed"]))
        return card, survey(card, None, seed or p["seed"])
    log = []
    for i in range(config.constants()["persona"]["survey_max_attempts"]):
        seed = p["seed"] + i * 1000
        card = build(dict(p, seed=seed))
        v = card["validation"]
        how = survey(card, llm, seed) if not v["rule_errors"] else "규칙 실패로 생략"
        v["passed"] = not (v["rule_errors"] + v.get("survey_errors", []))
        log.append(generator.attempt_record(v))
        print(f"  {p['id']} 시도 {i + 1}: {'통과' if v['passed'] else '; '.join(v['rule_errors'] + v.get('survey_errors', []))}",
              flush=True)
        if v["passed"] or v["rule_errors"]:
            break
    v["survey_attempts"] = log
    return card, how


def main() -> int:
    bad = 0
    from lab import cloud_llm
    cloud = cloud_llm.enabled() or "--cloud" in sys.argv
    llm = None if cloud else local_llm()          # 외부 API로 점검하면 로컬 모델은 올리지 않는다(메모리)
    if cloud:
        # 대사를 외부 API로 만들면 설문 점검도 같은 모델이 해야 한다(lab/cloud_llm.py). 요금이 든다
        llm = cloud_llm.CloudLLM(local=llm)
        print(f"설문 점검: 외부 API {llm.model} (누적 {cloud_llm.spent():.2f}달러 / 한도 {llm.budget:.0f}달러)", flush=True)
    for p in PRESETS:
        card, how = make_card(p, llm)
        v = card["validation"]
        errs = v["rule_errors"] + (v.get("survey_errors") or [])
        v["passed"] = not errs
        path = generator.save(card)
        totals = " ".join(f"{x['name']}{x['totals']}" for x in (v.get("llm_survey") or []) + (v.get("llm_survey_confirm") or []))
        print(f"{card['id']:8s} PHQ-9 {v['phq9']:2d} GAD-7 {v['gad7']:2d} ASRM {v['asrm']:2d} AUDIT {v.get('audit', '-')!s:>2} 난이도 {card['level']} "
              f"시도 {len(v.get('survey_attempts') or [])}회 설문[{how}] {totals} "
              f"{'통과' if v['passed'] else '실패: ' + '; '.join(errs)} → {path.name}", flush=True)
        bad += not v["passed"]
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
