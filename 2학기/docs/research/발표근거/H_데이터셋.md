# H. 원인 시나리오 빈도 순위용 데이터셋 조사

> 목적: 페르소나(우울 / 불안 / 양극성-경조증 / 양극성-우울 / 정상)마다 "왜 이런 상태인가" 원인 시나리오를 **실제 데이터의 빈도 순서**로 뽑기 위한 근거 데이터 찾기.
> 조사일: 2026-11-10. 숫자는 **직접 읽은 원문에서 확인한 것만** 적었다. 못 찾은 것은 "not found"로 표기했다.
> 확인 수준: **원문** = 논문 PDF·데이터셋 공식 페이지를 직접 읽음 / **2차** = 다른 논문·블로그·검색 요약을 통해서만 확인 / **미확인** = 확인 못 함.

---

> **11/22 갱신:** 팀이 받은 **AI Hub 심리상담 데이터의 개방데이터 부분**(라벨 JSON + 전사 텍스트 1,501회기, 우울증·불안장애·중독·일반군)을
> 페르소나 말하기 특징의 근거로 쓴다(`tools/build_counsel_data.py`, `docs/research/12_심리상담데이터_분석.md`). 원본은 `data/raw_counsel16/`에만 두고 공유 zip에서 뺀다.
> 아래 표의 '안심존' 안내는 보건의료 원본(음성 등) 기준이다. 개방데이터의 이용 조건(신청자, 출처 표기, 재배포 금지)은 받은 팀원이 AI Hub 약관으로 확인한다.

## 1. 데이터셋 한눈에 보기

| 이름 | 언어 | 원인/상황 라벨 | 크기 | 라이선스·사용 조건 | 오프라인 사용 | 확인 수준 |
|---|---|---|---|---|---|---|
| **AI Hub 감성 대화 말뭉치** (dataSetSn=86) | 한국어 | 상황키워드(예: 가족관계, 학교폭력/따돌림, 대인관계, 진로·취업·직장, 연애·결혼·출산 등), 감정 6 대분류·60 세부, 연령대(청소년/청장년/노년), 성별 | 코퍼스 27만 문장, 음성 약 1만 발화, 1,500명 참여. 한 논문은 "40,879개의 발화정보"라고 적음 | 내국인만 신청 가능, 승인 후 다운로드. AI Hub 공통 정책: 재배포 금지, 결과 공개 시 출처(NIA 사업 결과) 표기 | 가능 (승인 후 내려받아 로컬 보관) | 원문(페이지)+2차(상황키워드 목록은 논문으로만 확인) |
| **AI Hub 웰니스 대화 스크립트** (dataSetSn=267) | 한국어 | 359개 대화 의도: 감정(감정조절이상, 걱정, 자괴감 등)/배경(남편, 대인관계 등)/증상(대인기피, 두근거림 등)/치료이력 | 사용자 발화 5,232, 챗봇 발화 1,023 (상담 기록 약 1만 6천 건 중 4,200건 기반, 강남세브란스 초진 환자) | 내국인만 신청, 승인 필요 | 가능 | 원문(페이지) |
| **AI Hub 심리상담 데이터** (2024 구축, dataSetSn=71806) | 한국어 | 진단군(우울증/불안장애/중독/일반군), **risk_factor 20개 항목**(예: 외상 경험, 사회적 지지), symptom_factor 28개, 나이·성별 | 1,661건(1,661시간 음성, 40만+ 토큰), 라벨 465,474개 | 내국인만, **보건의료 데이터 → 안심존(IRB 승인서·연구계획서 등 필요)** 경유 안내 | 제한적 (안심존: 내려받지 않고 분석) | 원문(페이지) |
| **AI Hub 아동·청소년 상담데이터** (2023, dataSetSn=71680) | 한국어 | 7문항 18항목(대인관계: 아버지/어머니/친구/교사 등, 기본생활: 걱정/미래·진로, 학대, 응급: 가정폭력/학교폭력/자해·자살 등), 위기단계 | 3,596건, 만 7~12세 | 내국인만, 승인 필요, 안심존 안내 있음(대상 여부 불명확) | 승인 시 가능 | 원문(페이지) |
| **AI Hub 복지 분야 콜센터 상담데이터** (2021, dataSetSn=470) | 한국어 | 정신건강복지센터 상담 주제: 조현병, 우울증, **조울증**, 불안장애, 물질중독, 행위중독, 치매, 자살위기 개입, 기타 (+가정불화 등) | 2,276,065 발화, 약 2,945시간 | 내국인만, 승인 필요 | 가능(대용량 323GB) | 원문(페이지). 주제별 건수는 그림이라 not found |
| **KorEmpatheticDialogues** (HF passing2961) | 한국어(DeepL 번역) | situation 자유서술 + 감정 32개 | 24,847 대화 | CC BY-NC 4.0, 연구용 | 가능 | 원문(카드) |
| **MICA** (GitHub atommerce-ai) | 한국어 | 상담사 답변을 고민 재구성/원인 분석/방안 제시로 구조화 | not found (저장소에 데이터 파일 없음) | Apache-2.0(저장소) | 데이터 미공개 상태로 보임 | 원문(저장소)+2차(논문 요약) |
| **ESConv** (Liu et al., ACL 2021) | 영어 | **problem_type** 5종(→ 공개본 12종), emotion_type 7종, situation 자유서술 | 논문 1,053 대화 / 공개본 1,300 대화 | "academic research use only", All rights reserved | 가능 (GitHub) | 원문(논문+README) |
| **CAMS** (Garg et al., LREC 2022) | 영어(Reddit) | 원인 6분류: 이유없음/편견·학대/직업·진로/약물(질병)/관계/소외 | 5,051 게시글 | 논문 CC-BY-NC-4.0. 데이터 라이선스 미확인 | 가능 (GitHub) | 원문(논문) |
| **PATIENT-Ψ-CM** (Wang et al., EMNLP 2024) | 영어 | 상황 8분류, 감정 9종, 핵심신념 3대분류·19세부 | 인지모델 106개 | 신청서(form) 제출 후 접근. 데이터 라이선스 미확인 | 승인 시 가능 | 원문(논문+저장소) |
| **SAD** (Mauriello et al., CHI EA 2021) | 영어 | 스트레스 요인 9분류(Work, School, Financial, Emotional Turmoil, Social Relationships, Family, Health, Everyday Decision, Other) | 6,850 문장 | MIT(저장소) | 가능 | 원문(논문). 분류별 건수는 그림이라 not found |
| **Dreaddit** (Turcan & McKeown, 2019) | 영어(Reddit) | 도메인 5개(abuse, anxiety, financial, PTSD, social) + 스트레스 여부 | 187,444 게시글, 라벨 3,553 구간 | 미확인 | 가능 | 원문(논문) |
| **CounselChat** (HF nbertagnolli) | 영어 | topic(예: depression 등) | 2,775 행 | MIT | 가능 | 원문(카드). topic별 건수 not found |
| **Psych8k** (HF EmoCareAI) | 영어 | 정식 문제 라벨 없음 (설명에 emotion, family, relationship, career, academic stress 언급) | 약 260개 상담 녹음 기반, 6.58MB | CC BY-NC-SA 4.0, gated, 재배포 자제 요청 | 승인 시 가능 | 원문(카드) |
| **Reddit Mental Health Dataset** (Low et al., JMIR 2020) | 영어 | **원인 라벨 없음** (서브레딧 이름만, 28개) | 826,961 사용자 | PDDL 1.0 + Reddit API 약관 | 가능 | 2차(검색 요약) |

> 연령별로 원인을 나눠 볼 수 있는 데이터: **감성 대화 말뭉치(연령대 라벨)**, 심리상담 데이터(나이 필드), 아동·청소년 상담데이터(만 7~12세 한정). 영어 데이터셋(ESConv, CAMS, SAD, PATIENT-Ψ-CM)은 **연령별 원인 분포 not found**.

---

## 2. 데이터셋별 분포 (원문에서 확인한 숫자만)

### 2.1 ESConv — 원문 (논문 Table 3 + GitHub README)
출처: https://arxiv.org/pdf/2106.01144 (논문 PDF 직접 읽음), https://github.com/thu-coai/Emotional-Support-Conversation (README 직접 읽음)

**논문 버전 (1,053 대화)** — 도움 요청자가 대화 전 설문에서 5개 중 1개 선택

| 순위 | 문제 유형 | 건수 | 비율 |
|---|---|---|---|
| 1 | Ongoing Depression (지속되는 우울) | 306 | 29.1% |
| 2 | Job Crisis (실직·직장 위기) | 233 | 22.1% |
| 3 | Breakup with Partner (이별) | 216 | 20.5% |
| 4 | Problems with Friends (친구 문제) | 159 | 15.1% |
| 5 | Academic Pressure (학업 압박) | 139 | 13.2% |

감정: Anxiety 281(26.7%), Depression 276(26.2%), Sadness 250(23.7%), Anger 96(9.1%), Fear 88(8.4%), Disgust 32(3.0%), Shame 30(2.8%).
논문은 COVID-19 영향으로 우울·실직이 많았을 수 있다고 직접 언급함.

**공개 데이터 버전 (README: 1,300 대화)** — 건수만 표기(비율 없음)
ongoing depression 351, job crisis 280, breakup with partner 239, problems with friends 179, academic pressure 156, sleep problems 28, issues with parent 18, procrastination 13, alcohol abuse 12, appearance anxiety 12, issues with children 10, school bullying 2.

주의: 선택지 5개는 "파일럿 수집에서 나온 것을 바탕으로" 정해졌다(논문). 즉 **보기 자체가 제한된 강제 선택**이라 실제 유병 원인 분포와 같지 않다. 문제유형 × 감정(anxiety vs depression) 교차표는 논문에 **not found** (공개 JSON에서 직접 셀 수 있음).

### 2.2 CAMS — 원문 (논문 Table 5)
출처: https://aclanthology.org/2022.lrec-1.686.pdf (직접 읽음)

| 원인 | 크롤링 3,155 | SDCNL train 1,517 | SDCNL test 379 | **CAMS 합계 5,051** | 합계 비율(계산) |
|---|---|---|---|---|---|
| Alienation (소외·무의미·외로움) | 976 | 340 | 92 | **1,408** | 27.9% |
| Relationship (관계: 이별·갈등·부모·아동기 외상 포함) | 956 | 297 | 91 | **1,344** | 26.6% |
| No reason (이유 없음) | 292 | 332 | 70 | 694 | 13.7% |
| Jobs/careers (직업·재정·학업 포함) | 399 | 181 | 48 | 628 | 12.4% |
| Medication (약물·물질·신체질환) | 410 | 170 | 43 | 623 | 12.3% |
| Bias or abuse (따돌림·외모 비하·학대) | 122 | 194 | 35 | 351 | 6.9% |

비율은 표의 건수로 우리가 계산한 값. 대상은 우울·자살 관련 Reddit 게시글(SDCNL 기반)이라 **"우울" 쪽 원인 근거로만** 쓸 수 있다. 연령·성별 없음.

### 2.3 PATIENT-Ψ-CM — 원문 (논문 Table 2, Table 7)
출처: https://arxiv.org/pdf/2405.19660 (직접 읽음)

상황(106개 인지모델): family dynamics 25, workplace pressure 20, relationship dynamics 19, social interactions 18, personal growth issues 8, financial concerns 8, daily life stressors 8.
감정(복수 선택): anxious 60, sad 50, angry 22, hurt 21, disappointed 19, ashamed 17, guilty 13, suspicious 2, jealous 1.
핵심신념: helpless 94, unlovable 71, worthless 15.
주의: 실제 상담 녹취 요약을 바탕으로 **임상심리사 2명이 새로 만든 사례**라 빈도 자체보다는 "상황 범주 목록 + 인지모델 형식"의 근거로 적합.

### 2.4 AI Hub 심리상담 데이터 (2024) — 원문 (공식 페이지)
출처: https://www.aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=71806

원천 데이터: 우울증 484(29.14%), 불안장애 487(29.32%), 중독 448(26.97%), 일반군 242(14.57%), 합계 1,661.
라벨: 우울증 137,196(29.47%), 불안장애 130,349(28%), 중독 127,905(27.48%), 일반군 70,024(15.04%), 합계 465,474.
**risk_factor(20개 항목)별 빈도: not found** (페이지에 없음. 데이터 안에서 셀 수 있을 것으로 보임).
→ 실제 환자 상담 기반이고 우울/불안/일반군이 나뉘어 있어 **가장 목적에 맞는 데이터**지만, 안심존(IRB) 경유 가능성이 높다.

### 2.5 AI Hub 아동·청소년 상담데이터 — 원문 (공식 페이지)
출처: https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=71680

성별 남 1,797(49.9%) / 여 1,799(50.1%). 유형: 일반아동 2,211(61.5%), 시설거주 470(13.1%), 저소득 314(8.7%), 다문화 124(3.4%), 학대경험 477(13.3%). 위기단계: 정상군 736 / 관찰필요 701 / 상담필요 705 / 학대의심 717 / 응급 737 (거의 균등 → **구축 시 할당한 분포**로 보임).
문항·항목별 건수: not found. 대상이 만 7~12세라 우리 페르소나(성인)와는 맞지 않음.

### 2.6 AI Hub 감성 대화 말뭉치 — 원문(페이지) + 2차(논문)
- 공식 페이지: 상황키워드 범주·건수, 연령대별 건수, 성별 분포 **모두 not found** (페이지에는 "세대별(청소년, 청장년층, 노년층) 코퍼스 구축" 문구만 있음).
- 김상민 외(2022, 한국컴퓨터정보학회 동계학술대회, https://koreascience.kr/article/CFKO202223650450386.pdf, 직접 읽음):
  - 상황키워드 값으로 "대인관계", "진로,취업,직장", "연애,결혼,출산", "학교폭력/따돌림", "가족관계"가 등장.
  - 성별 주요 키워드: 남녀 공통 대인관계, 남성 진로·취업·직장, 여성 연애·결혼·출산 (그림으로만 제시, **숫자 not found**).
  - 청소년: 남성은 학교폭력/따돌림, 여성은 가족관계와 연관성 높음 (연관규칙 결과, 숫자는 표 이미지).
- 감정 6 대분류(분노, 슬픔, 불안, 상처, 당황, 기쁨): 2023 학술대회 논문(https://www.koreascience.kr/article/CFKO202306643316130.pdf)에서 확인.
- 전체 상황키워드 목록과 건수는 **데이터 내려받은 뒤 직접 세야 함**. 크라우드소싱 시 "페르소나 및 감정 상태에 따른 상황 제시" 방식이라(공식 페이지), 상황 분포가 **수집 설계(할당)** 를 반영할 수 있다는 점 주의.

### 2.7 웰니스 대화 스크립트 — 원문 (공식 페이지)
출처: https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=267
359개 의도의 대분류 예시만 있음(감정/배경/증상/치료이력). **"배경" 의도별 발화 수: not found** (데이터에서 셀 수 있음). 실제 정신과 초진 환자 상담 기반이라는 점이 장점.

### 2.8 SAD — 원문 (논문), 분포는 not found
출처: https://www.eecis.udel.edu/~mlm/docs/2021-Mauriello-CHI-StressAnnotatedDataset-Abstract.pdf (직접 읽음)
9분류 정의는 확인. 최종 분포는 Figure 2(그림)에만 있어 **숫자 not found**. 검색 요약에 나온 2차 수치(Work 1,043, School 1,043 …)는 합계가 6,850과 맞지 않아 **사용 금지**. 또 저빈도 범주를 LiveJournal 스크래핑으로 **인위적으로 늘렸다**(3,546문장)고 논문에 명시 → 빈도 근거로 부적합.

### 2.9 Dreaddit — 원문 (논문 Table 1)
출처: https://arxiv.org/pdf/1911.00133v1.pdf
라벨 구간: abuse 703, anxiety 728, financial 717, PTSD 711, social 694 (합계 3,553). 논문이 "도메인별로 비슷한 양을 라벨링하려 했다"고 명시 → **의도적 균형 표본, 빈도 근거 아님**. 전체 게시글 수(예: social r/relationships 107,908, anxiety 59,208)는 서브레딧 인기도일 뿐.

### 2.10 CounselChat / Psych8k / KorEmpatheticDialogues / Reddit MH(Low)
원인 범주 분포: **not found** (CounselChat은 topic 컬럼이 있으나 건수 미공개, 나머지는 원인 라벨 없음).

### 2.11 양극성(경조증/우울) 원인 분포
조사한 어떤 데이터셋에서도 **양극성 환자의 원인/촉발 상황 분포는 not found**. 복지 콜센터 데이터에 "조울증" 상담 주제가 있으나 건수는 그림으로만 제시됨.

---

## 3. 추천

### 3.1 쓸 데이터 1~2개
1. **주 데이터: AI Hub 감성 대화 말뭉치** (한국어, 상황키워드 × 감정 × 연령대 × 성별이 한 행에 같이 있음 — 연령별 원인 순위를 만들 수 있는 유일한 대규모 한국어 데이터).
2. **교차 검증: ESConv(공개본) + CAMS 논문 표** (영어지만 분포가 논문에 공개돼 있어 숫자를 바로 인용 가능).
3. (여건이 되면) **AI Hub 심리상담 데이터 2024**: 실제 우울증/불안장애 환자의 risk_factor 빈도를 셀 수 있는 가장 임상적인 근거. 다만 안심존·IRB 절차가 필요할 수 있어 종설 일정상 "향후 과제"로 두는 것이 현실적.

### 3.2 만드는 방법 (감성 대화 말뭉치)
1. 승인받아 내려받은 원본은 연구실 PC 로컬 폴더에만 두고 **저장소에는 올리지 않는다** (`.gitignore`).
2. 스크립트로 **(연령대, 감정 대분류, 상황키워드)별 건수**만 센다.
3. 우리 상태로 매핑: 예) 슬픔·상처 → 우울 계열, 불안 → 불안 계열, 기쁨 → 정상 계열. (이 매핑은 근거가 아닌 **설계 가정**이므로 발표 때 그렇게 밝힌다.)
4. 상태·연령대마다 상황키워드를 빈도 순으로 정렬 → 상위 N개를 생성기의 원인 후보로, 건수를 **샘플링 가중치**로 사용.
5. 먼저 분포가 거의 균등한지 확인한다. 균등하면 "수집 설계 할당"일 가능성이 커서 **빈도 근거로 쓰지 말고 범주 목록으로만** 쓰고, 순위는 ESConv/CAMS로 보강한다.
6. ESConv/CAMS 순위와 비교해 상위 원인(우울감 지속·직업/진로·이별/관계·친구·학업)이 겹치는지 표로 보여 준다.
7. 양극성은 원인 분포 데이터가 없으므로 "데이터 없음 → 우울 계열 원인 목록 재사용 + 한계로 명시".

### 3.3 저장소에 넣어도 되는 것 / 안 되는 것
| 항목 | 저장소 포함 | 근거 |
|---|---|---|
| AI Hub 원문 텍스트·발화 | **불가** | AI Hub 이용정책: 승인받지 않은 제3자에게 "열람하게 하거나 제공, 양도, 대여, 판매" 금지 (https://www.aihub.or.kr/intrcn/guid/usagepolicy.do) |
| AI Hub 집계 건수(범주별 count 표) | **가능성 높음, 단 정책에 명시 없음** | 정책은 연구결과 공개 시 데이터셋명·"한국지능정보사회진흥원 사업결과"임을 밝히라고만 함. 파생 통계 공개는 언급 없음 → AI Hub에 문의해 확인 권장. 건수가 매우 작은 칸(예: 10 미만)은 합치거나 숨김 |
| ESConv 원문 대화 | 불가 | README: "All rights reserved", 학술 연구용 |
| ESConv·CAMS·PATIENT-Ψ 논문에 실린 숫자 | 가능 (출처 인용) | 출판된 표 인용 |
| LLM이 범주명만 보고 새로 쓴 페르소나 원인 문장 | 가능 | 원문 문장을 복사하지 않음 (원문을 few-shot으로 넣어 베끼지 않도록 주의) |

추가 제약: AI Hub 데이터는 **내국인만 신청 가능**(각 데이터셋 페이지). 신청은 팀원 개인 명의로 하고 원본은 그 PC에만 둔다.

---

## 4. 출처 목록
- ESConv 논문: https://arxiv.org/pdf/2106.01144 (원문)
- ESConv README: https://github.com/thu-coai/Emotional-Support-Conversation (원문)
- CAMS: https://aclanthology.org/2022.lrec-1.686.pdf (원문)
- PATIENT-Ψ: https://arxiv.org/pdf/2405.19660 , https://github.com/ruiyiw/patient-psi (원문)
- SAD: https://www.eecis.udel.edu/~mlm/docs/2021-Mauriello-CHI-StressAnnotatedDataset-Abstract.pdf , https://github.com/PervasiveWellbeingTech/Stress-Annotated-Dataset-SAD (원문)
- Dreaddit: https://arxiv.org/pdf/1911.00133v1.pdf (원문)
- AI Hub 감성 대화 말뭉치: https://www.aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&aihubDataSe=realm&dataSetSn=86 (원문)
- AI Hub 웰니스 대화 스크립트: https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=267 (원문)
- AI Hub 심리상담 데이터: https://www.aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=71806 (원문)
- AI Hub 아동·청소년 상담데이터: https://aihub.or.kr/aihubdata/data/view.do?dataSetSn=71680 (원문)
- AI Hub 복지 분야 콜센터 상담데이터: https://aihub.or.kr/aihubdata/data/view.do?currMenu=115&topMenu=100&dataSetSn=470 (원문)
- AI Hub 이용정책: https://www.aihub.or.kr/intrcn/guid/usagepolicy.do?currMenu=151&topMenu=105 (원문)
- 김상민 외(2022) 감성대화 말뭉치로 보는 청소년의 문제 도출: https://koreascience.kr/article/CFKO202223650450386.pdf (원문)
- 2023 학술대회 논문(감성대화·웰니스 데이터 설명): https://www.koreascience.kr/article/CFKO202306643316130.pdf (원문)
- KorEmpatheticDialogues: https://huggingface.co/datasets/passing2961/KorEmpatheticDialogues (원문)
- MICA: https://github.com/atommerce-ai/MICA (원문, 내용 거의 없음)
- CounselChat: https://huggingface.co/datasets/nbertagnolli/counsel-chat (원문)
- Psych8k: https://huggingface.co/datasets/EmoCareAI/Psych8k (원문)
- Reddit Mental Health Dataset: https://zenodo.org/records/3941387 (2차: 검색 요약)
