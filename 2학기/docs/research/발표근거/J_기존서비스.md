# J. 기존 서비스·연구 비교 (AI/컴퓨터 가상 내담자로 상담 연습)

조사일: 2026-11-10 · 방법: 웹 검색 + 공식 페이지/논문 초록 직접 확인
확인 수준 표기: **공식**은 회사 공식 페이지, 논문 원문이나 arXiv 초록을 직접 열어 확인한 것이고, **2차**는 기사, 앱 집계 사이트, 검색 요약으로만 확인한 것입니다.

> 원칙: 찾은 것만 적었습니다. "없음"은 **확인한 자료에서 찾지 못함**이라는 뜻이고, 실제로 없다는 증명은 아닙니다.

---

## 1. 한눈에 보는 비교표

| 이름 | 만든 곳 | 형태 | 내담자 시뮬레이션 | 피드백 근거 | 한국어 | 오프라인 | 상태 검증(설문) | 가격/접근 | 출처 | 확인 수준 |
|---|---|---|---|---|---|---|---|---|---|---|
| **Lyssn (Learn & Practice)** | Lyssn.io (미국 스타트업) | 상용 B2B | AI 가상 내담자 시나리오 (MI, CBT, DBT, 자살예방 등). 스페인어 MI 시나리오 있음 | "trained AI" 즉시 피드백. 페이지에 MITI 명시는 없고 "MI·CBT 평가에 임상 검증된 AI"라고만 주장 | 없음 (영어·스페인어) | 아님 (클라우드, HIPAA/SOC-2) | 미발견 | 비공개 (견적 문의) | [lyssn.io/training](https://www.lyssn.io/our-solutions/training/), [carahsoft](https://www.carahsoft.com/lyssn) | 공식 |
| **ClientBot** (Lyssn의 전신 연구) | Tanana 외, 유타대·Lyssn, 2019 | 연구 → 상용화 | 심리치료 축어록 2,354개로 학습한 텍스트 에이전트 (LLM 이전) | 열린 질문·반영을 ML로 탐지해 즉시 피드백 | 없음 | 해당 정보 없음 | 미발견 | 연구 | [JMIR 2019;21(7):e12529](https://www.jmir.org/2019/7/e12529/) | 2차 (초록) |
| **CBT Trainer** | Soy Educational Technologies (UCL 연구진 관련) | 상용 앱 (iOS) | AI 가상 환자: 우울, 불안, PTSD, OCD, 사회불안 등. CBT/DBT/ACT, 음성+텍스트 | 앱 설명상 CTS-R 정렬 실시간 피드백. 지원 척도에 **ENACT**, ACCS, PCEPS-10 등 명시. 채점 방식(LLM 여부)은 확인 못 함 | 없음 (영어, 히브리어, 노르웨이어, 러시아어, 중국어, 스페인어) | 아님 (앱·서버) | 미발견 | 무료+인앱 (월 $29.99, 연 $199.99) | [App Store](https://apps.apple.com/us/app/cbt-trainer/id6470683804), JMIR Med Educ 2026 e84091 (본문 열람 실패) | 공식 (앱 설명) / 논문은 2차 |
| **Coria Training** | Dan Gardner MD / ExpertFocus LLC (미국) | 상용 웹 | 임상 양상별 AI 내담자. 팟캐스트 설명상 "300+ 진단" | "치료 모델에 맞는(model-adherent)" 즉시 피드백. 근거 척도는 명시 안 됨 | 미확인 | 미확인 ("fully private" 주장) | 미발견 | 학생 한시 무료 (2차) | [개발자 페이지](https://dan-gardner.vercel.app/psychotherapy-ai-copilot.html) | 공식 (개발자 페이지) + 2차 |
| **SIMmersion** | SIMmersion LLC (미국, NIDA 지원) | 상용 | 가상 인물 (예: 코카인 사용 내담자 "Jack Grant"). 현재 "AI powered virtual role-players"라고 소개 | 페이지에 피드백 방식 설명 없음 | 없음 | 미확인 | 미발견 | 개인/기관/연방 구매. 가격 비공개 | [simmersion.com](https://www.simmersion.com/) | 공식 |
| **Kognito** | Kognito (Ascend Learning 소속, 미국) | 상용 (**판매 종료**) | 가상 인간 롤플레이 (1차 진료 정신건강 선별, MI, 원격진료). 선택지형 대화 | 시뮬레이션 내 코칭 (근거 척도 미확인) | 없음 | — | 미발견 | **2023-08-02 판매·마케팅 종료** (기존 계약만 유지) | [kognito.com](https://kognito.com/) | 공식 |
| **Mursion** | Mursion (미국) | 상용 아바타 | 아바타 시뮬레이션. 과거에는 사람 "simspecialist"가 아바타 음성을 연기함. 현재 사이트는 "AI-powered"로 소개. 사회복지 MSW 실습·MI 수업에 쓰인 사례 있음 | 코칭 (상담 척도 미확인) | 없음 | 아님 | 미발견 | 데모·견적 문의 | [mursion.com](https://www.mursion.com/), [ECU 사례](https://news.ecu.edu/2018/03/01/life-like-therapy/) | 공식 + 2차 |
| **PATIENT-Ψ / -TRAINER** | Wang 외, CMU 등, EMNLP 2024 | 연구 (코드 공개) | GPT-4에 CBT 인지모델을 넣은 환자. 말투 6종 (plain, upset, verbose, reserved, tangent, pleasing) | 수련생이 만든 인지모델 사례개념화를 정답 인지모델과 비교 | 없음 | 아님 (GPT-4) | 미발견 | 공개 코드 | [arXiv 2405.19660](https://arxiv.org/abs/2405.19660) | 공식 (초록) + 2차 |
| **Roleplay-doh** | Louie 외, Stanford, EMNLP 2024 | 연구 도구 | 전문가 피드백을 "원칙(principle)"으로 바꿔 LLM 환자에 반영. 예: "격려에 망설이며 반응" | (환자 제작 도구라서 수련생 피드백은 없음) | 없음 | 아님 | 미발견 | 공개 코드 | [arXiv 2407.00870](https://arxiv.org/abs/2407.00870) | 2차 (초록 요약) |
| **CARE** | Louie, Shah, …, Diyi Yang (Stanford·Georgia Tech), 2025 | 연구 (**RCT**) | GPT-4o API로 환자 롤플레이 | Hill 조력기술 + Miller 등 기반. 미세조정 RoBERTa 분류기 + 미세조정 Llama-2 13B가 피드백 생성 (LLM 생성형) | 없음 (영어로 추정) | 부분 (피드백 모델만 로컬 가능, 환자는 클라우드) | 미발견 | 연구 | [arXiv 2505.02428](https://arxiv.org/abs/2505.02428) | 공식 (논문 HTML) |
| **SimPatient** ("Scaffolding Empathy") | Steenstra, Nouraei, Bickmore (Northeastern), CHI 2025 | 연구 | GPT-4o. 인지모델 4요인 (Control, Self-Efficacy, Awareness, Reward)을 매 턴 1~10점으로 추적 | **MITI 행동코드 + 전역점수를 LLM 에이전트가 채점** (LLM judge) | 없음 (영어) | 아님 | 미발견 | 연구 | [arXiv 2502.18673](https://arxiv.org/abs/2502.18673) | 공식 (논문 HTML) |
| **Client101** | Univ. Melbourne·Trento, JMIR Med Educ 2025 | 연구 플랫폼 | GPT-4 프롬프트 챗봇 2종: 우울("Luke"), 범불안("Alice") | **자동 피드백 없음** (메모·축어록 저장만) | 없음 | 아님 (OpenAI API) | 미발견 (LIWC로 실제 대화와 언어특성 비교만 함) | 비공개 테스트 | [PMC12312989](https://pmc.ncbi.nlm.nih.gov/articles/PMC12312989/) | 공식 (논문) |
| **Eeyore** | Liu, …, Mihalcea (Michigan 등), ACL 2025 Findings | 연구 모델 | Llama-3.1 8B를 우울 대화로 SFT + 선호최적화. DSM-5 기반 증상 18종(심각도 포함), Beck 인지왜곡 5종 | (시뮬레이터라서 피드백 없음) | 없음 | 가능성 있음 (8B). 모델 공개 여부는 미확인 | 프로필 준수를 **GPT-4o 검증기**로 측정 (설문 아님) | 연구 | [arXiv 2503.00018](https://arxiv.org/abs/2503.00018) | 공식 (초록) |
| **Consistent Client Simulation (MI)** | Yang 외 (BIT·SMU 등), 2025 | 연구 | 내담자 상태 추적 + 전이 제어. 동기·신념·변화계획·**수용성(receptivity)** 반영 | 없음 | 없음 | — | 미발견 | 연구 | [arXiv 2502.02802](https://arxiv.org/abs/2502.02802) | 공식 (초록) |
| **ClientCAST** | Wang 외 (PolyU 등), 2024 | 연구 (평가 방법) | 심리 프로필을 받은 LLM 내담자가 **LLM 상담자**와 대화한 뒤 설문 응답 (회기 성과·동맹·느낌) | 수련생용 아님 | 없음 | — | 회기 평가 설문만 (증상 척도로 상태 검증은 아님) | 공개 코드 | [arXiv 2406.12266](https://arxiv.org/abs/2406.12266) | 공식 (초록) |
| **PsyCLIENT** | Qiu 외 (Zhenzhong Lan 그룹), EMNLP 2026 | 연구 | 중국어 내담자 프로필 120개, 주제 60개. 턴별 "대화 궤적"으로 행동 제어 | 수련생 연습용이라고 명시. 피드백 방식은 미확인 | 없음 (중국어) | 미확인 | 미발견 | 연구 | [arXiv 2601.07312](https://arxiv.org/abs/2601.07312) | 공식 (초록) |
| **Chen 외 2023** 정신과 의사·환자 시뮬레이션 | Chen, Wu, Zhu 외 (SJTU), 2023 | 연구 | ChatGPT 기반 우울 진단 대화의 의사·환자 챗봇 | 실제 의사·환자 평가 | 없음 (중국어 맥락) | 아님 | 미발견 | 연구 | [arXiv 2305.13614](https://arxiv.org/abs/2305.13614) | 2차 (초록 요약) |
| **Mayo Clinic LLM 가상환자** (Cook 외) | Mayo Clinic 등, JMIR 2025 | 연구 (의학교육) | GPT-4-Turbo 환자 (기침, 당뇨, 불안 성향 변형) | **GPT가 개인 피드백 생성**. 과도하게 긍정적인 피드백 23% | 없음 | 아님 | 의도한 성향 표현 42~98% (의사 평정) | 연구 | [PMC12008702](https://pmc.ncbi.nlm.nih.gov/articles/PMC12008702/) | 공식 (논문) |
| **(한국) 이스트소프트·SKT·테라코랩스 정신건강 AI 아바타 교육 솔루션** | 이스트소프트 (페르소 인터랙티브) + SK텔레콤 + 테라코랩스 | 상용화 **추진 중** | 내담자 역할 AI 아바타 (청소년, 성인 등). 음성·표정 있음. 사례는 정신건강 전문가가 기획 | 사례 페이지 기준: 응답 적절성, 목표·전략 설정 피드백 + "AI 슈퍼바이저 아바타". 근거 척도 미명시 | **예** (한국) | 기사상 **"온디바이스 기본 추구"** (확정 아님) | 미발견 | 미정 | [딜사이트 2026-07-01](https://dealsite.co.kr/articles/164539), [Perso 사례](https://interactive.perso.ai/en/case-study/perso-interactive를-통해-내담자-역할의-ai-avatar와-반복-실습하며-정신건강-상담-전문가를-양성하는-방법) | 2차 (기사) + 공식 (사례 페이지) |
| **(한국) 학습상담사 훈련용 챗봇 시뮬레이션 도구** | 심재권 외, 정보교육학회논문지 27(5), 2023 | 연구 | AI 챗봇 가상 내담자 (학습상담). 구현 상세는 초록에 없음 | 상담 과정 기록·점검 기능 | 예 | 미확인 | 미발견 | 연구 | [earticle A438896](https://m.earticle.net/Article/A438896) | 2차 (초록) |
| **(한국) AI 가상 내담자 치료적 의사소통 교육 프로그램** | 류의정, 류현수, 한국응용과학기술학회지 42(5), 2025 | 연구 (간호교육) | ChatGPT로 조현병 사례 구현 (영화 『뷰티풀 마인드』 기반) | 자동 피드백 없음 (Padlet·Mentimeter 성찰). 전문가 CVI 0.98 | 예 | 아님 (ChatGPT) | 미발견 | 연구 | [koreascholar 448154](https://db.koreascholar.com/Article/Detail/448154) | 2차 (초록) |
| **(한국) KMI 데이터셋** | Kim 외, 서울대, 2025 | 연구 데이터 | 한국어 MI 대화 1,000개를 상담자·내담자 시뮬레이터로 합성. 마인드카페 게시글 7,530개를 맥락으로 사용 | (훈련 도구 아님) | 예 | — | 미발견 | GitHub 공개 | [arXiv 2502.05651](https://arxiv.org/abs/2502.05651) | 2차 (검색 요약) |

---

## 2. 항목별 메모 (근거 보강)

### 상용
- **Lyssn**은 현재 가장 직접적인 상용 경쟁자입니다. 미국 Centerstone이 MI·CBT 훈련용으로 도입했습니다 ([Fierce Healthcare](https://www.fiercehealthcare.com/ai-and-machine-learning/centerstone-taps-tech-company-lyssn-build-out-ai-based-training-behavioral)). 전신인 ClientBot RCT(비치료자 151명)에서는 피드백 조건의 반영(reflection) 사용이 연습 중 91%, 피드백 제거 후 76% 증가했습니다(JMIR 2019 초록). 다만 현재 상용 제품의 독립 평가는 찾지 못했습니다.
- **CBT Trainer**는 앱 설명에 **ENACT**를 지원 척도로 적어 두었습니다. 우리 피드백 근거(ENACT)와 겹치는 유일한 사례이므로 발표 질문에 대비해 두면 좋습니다. 다만 채점이 규칙 기반인지 LLM인지는 확인하지 못했습니다. UCL 파일럿(수련생 59명, 96% 자기보고 향상, SUS 82.2)은 개발사 앱 설명에서 나온 수치입니다.
- **Kognito**는 2023년 8월 판매를 종료했습니다. 선택지형(스크립트) 가상 인간의 대표 사례로만 언급하는 것이 안전합니다.
- **Mursion**은 원래 사람이 아바타를 연기하는 방식(human-in-the-loop)이었습니다. 지금은 AI라고 홍보하지만 상담 특화 설명은 없습니다.
- **조사했지만 내담자 시뮬레이터를 확인하지 못함**: mpathic, Eleos Health(문서화·분석 도구로 알려짐), Talkspace/BetterHelp, ReadySetMI, TheraSim/ClientSim/Psych Client AI라는 이름의 제품. GPT 스토어·Character.AI의 개별 "치료 연습 봇"은 개별 확인을 못 해서 표에서 뺐습니다. 대신 ChatGPT(GPT-4o)를 내담자로 쓴 연구가 있습니다: Akkurt, Maurya, Brown, *Behavioral Sciences* 2025, [PMC12730025](https://pmc.ncbi.nlm.nih.gov/articles/PMC12730025/). 수련생들은 이 내담자를 "가장 상냥한 내담자"라고 평했고, 저항은 학생이 직접 지시해야만 나타났습니다.
- **SimCoach, Body Interact** 같은 의학·도움요청용 가상 인간은 상담자 훈련용이 아니어서 제외했습니다.

### 한국
- 마인드카페(아토머스)와 트로스트는 **내담자 대상 상담 플랫폼**이고, 상담자 훈련용 가상 내담자 제품은 찾지 못했습니다. 마인드카페 게시글은 KMI 데이터셋의 원천으로 쓰였습니다.
- 의학교육 쪽에는 **CPX-MATE**(연세대 의대 연구진, medRxiv 2026 사전출판)가 있습니다. 음성 가상 표준화환자와 체크리스트 자동채점을 결합했고, 60명 대상, 교수 평가와 일치도 AC1 0.916입니다. 상담이 아니라 의학 CPX용입니다. ([medRxiv](https://www.medrxiv.org/content/10.64898/2026.02.21.26346803v1), 2차)
- 삼성생명 'AI롤플레잉'(클레온 공동개발, 2026)도 "AI 가상 고객과 상담 훈련" 구조이지만 보험 영업 분야입니다.
- 한국 체계적 문헌고찰(이승록·박정환, 2026, 20편)은 AI 상담이 공감·관계 형성에서 한계를 보인다고 정리합니다 ([earticle A480042](https://m.earticle.net/Article/A480042)).

### 연구 쪽 공통 문제 (발표 근거로 쓰기 좋음)
- **LLM 내담자가 너무 협조적이다**: SimPatient 참가자들은 저항과 양가감정이 부족하다고 지적했습니다. Cook 외 연구에서는 과잉 동조가 31%였습니다. Akkurt 외 연구에서는 "world's most pleasant client"라는 평이 나왔습니다.
- **저항을 다룬 시도**: PATIENT-Ψ의 reserved/upset 말투, Roleplay-doh의 전문가 원칙, Yang 2025의 receptivity, Tübingen·TUM의 "고집(stubbornness) 메커니즘" 환자([AI Matters 2025-04-01](https://aimatters.co.kr/news-report/ai-report/18301/), 2차), PsyCLIENT의 턴별 궤적이 있습니다. 다만 **단계적 자기개방**을 명시적으로 모델링한 사례는 확인하지 못했습니다(PsyCLIENT 궤적이 가장 가깝습니다).
- **시뮬레이터 충실도 평가가 LLM 판정에 의존한다**: Eeyore는 GPT-4o 검증기를 썼고, 후속 PSI-Bench(2026 사전출판)는 이 관행을 비판합니다.

---

## 3. 우리 시스템과의 차이 (Gap)

| 차이점 | 기존 상황 (확인 범위) | 우리 시스템 |
|---|---|---|
| **한국어** | 해외 제품·연구는 모두 영어나 중국어입니다(CBT Trainer 지원 언어에도 한국어 없음). 한국은 이스트소프트 컨소시엄이 *추진 중*이고, 그 밖에는 초록 수준 연구 2편과 데이터셋(KMI)뿐입니다. **공개 출시된 한국어 텍스트 상담 연습기는 찾지 못함** | 한국어 내담자 + 한국어 피드백 |
| **오프라인/로컬** | 대부분 GPT-4/4o 클라우드입니다(PATIENT-Ψ, SimPatient, CARE 환자, Client101, Mayo). Lyssn도 클라우드입니다. 부분적인 예외는 CARE 피드백 모델(로컬 가능), Eeyore 8B(공개 여부 미확인), 이스트소프트("온디바이스 추구", 미확정) | 연구실 PC 로컬 LLM이라 상담 내용이 외부로 나가지 않음 |
| **공식 설문으로 상태 검증** | 생성된 내담자가 의도한 상태(우울/불안/조증)를 실제로 보이는지 **PHQ-9·GAD-7·ASRM 같은 표준 척도로 검증한 사례는 찾지 못했습니다**. 있는 것은 LLM 검증기(Eeyore), 회기 평가 설문(ClientCAST), 전문가 평정(Client101, Mayo, PSI-Bench) | 페르소나에 PHQ-9/GAD-7/ASRM을 응답시켜 조건과 일치하는지 확인 |
| **저항·점진적 개방** | "너무 협조적"이라는 비판이 반복됩니다. 일부 연구가 저항 스타일이나 수용성을 제어하지만 상용 제품에서는 확인하지 못했습니다. 단계적 개방을 명시한 사례도 미발견 | 저항 수준을 조건으로 받고 점진적으로 개방 |
| **LLM 판정 없는 근거 기반 피드백** | SimPatient(MITI를 LLM이 채점), CARE(LLM 생성 피드백), Mayo(GPT 피드백, 과잉 긍정 23%), Lyssn(방식 비공개 ML), CBT Trainer(CTS-R·ENACT 정렬이라고 하지만 방식 미확인). **MITI 4.2.1 + ENACT를 규칙 기반으로 계산하는 연습기는 찾지 못함**. 가장 가까운 것은 ClientBot(2019)의 ML 분류기 피드백 | MITI 4.2.1·ENACT 기준 규칙 기반 피드백 |

**주의 (발표 시 말하기)**
- "세계 최초"라고 말하지 말고 **"확인한 범위에서 찾지 못했다"**라고 말하세요.
- 기존 연구 쪽 근거가 우리보다 강합니다. CARE는 RCT(n=94), ClientBot은 RCT(n=151)입니다. 우리 시스템은 아직 효과 검증 전입니다.
- CBT Trainer가 ENACT를 언급한다는 점, 그리고 이스트소프트·SKT 컨소시엄이 한국어·온디바이스를 지향한다는 점은 **가장 가까운 경쟁자**로 미리 언급하는 편이 안전합니다.
