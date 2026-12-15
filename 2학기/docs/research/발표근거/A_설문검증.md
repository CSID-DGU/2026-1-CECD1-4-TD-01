# 연구 A — 가상 내담자 설문 점검(PHQ-9·GAD-7·ASRM) 근거 조사

작성일: 2026-11-10 · 대상 저장소: F:\종설 (읽기만 함, 수정 없음)
현재 설정 확인: `content/surveys.yaml`, `config/constants.yaml` 의 `survey_runs: 3`, `survey_max_range: 4`, `survey_confirm_seed_offset: 500`, `survey_max_attempts: 5`, survey 샘플링 `temperature: 0.7, top_p: 0.95`.

## 검증 수준 표기

| 표기 | 뜻 |
|---|---|
| [원문 확인] | 1차 문헌의 본문이나 공식 문서를 직접 읽음 (PDF 텍스트 추출 또는 출판사 본문) |
| [초록 확인] | 1차 문헌의 초록만 읽음 (Europe PMC API, 출판사 초록) |
| [2차 확인] | 다른 문헌이나 2차 자료가 인용한 내용만 확인 |
| [미확인] | 찾지 못했거나 확인할 수 없었음 |
| [계산] | 위 출처의 수치에서 표준 공식으로 직접 계산함. 문헌에 그 숫자가 있는 것은 아님 |

---

## 1. 사용 허가와 공식 한국어판

### 1.1 PHQ-9 · GAD-7

| 주장 | 근거 | 수준 |
|---|---|---|
| PHQ와 GAD-7 선별도구 및 번역본은 사이트에서 내려받을 수 있다. 사이트 문구: "no permission is required to reproduce, translate, display or distribute them." | phqscreeners.com, *Select a Screener* 페이지 (Pfizer 운영). https://www.phqscreeners.com/select-screener | [원문 확인] |
| 매뉴얼 원문: "All of the measures included in Table 1 are in the public domain. No permission is required to reproduce, translate, display or distribute." Table 1에는 PHQ-9, PHQ-8, GAD-7, PHQ-15, PHQ-2/GAD-2/PHQ-4가 들어 있다. | *Instruction Manual: Instructions for Patient Health Questionnaire (PHQ) and GAD-7 Measures* (Spitzer, Williams, Kroenke 외, Pfizer 교육 지원). 사본: https://manual.jointcommission.org/pub/BHCInstruments/RomInstr00054/instructions_PHQ.pdf (p.8) | [원문 확인] |
| 매뉴얼에 따르면 번역본 다수는 MAPI Research Institute가 표준 절차로 만들어 언어적으로는 타당하다. 다만 "few of the translations have been psychometrically validated"라고 적혀 있다. | 같은 매뉴얼, p.7 | [원문 확인] |
| **소프트웨어 탑재:** 위 문구는 복제·번역·표시·배포를 모두 허락하고, 소프트웨어 사용을 따로 막는 조항은 없다. 따라서 문항 원문을 앱에 넣는 것은 허가 문구의 범위 안이라고 해석된다. 다만 법률 판단은 아니다. 일부 배포 양식 하단에는 "Copyright © Pfizer Inc." 표기가 있다. 출처 표기(Spitzer, Williams, Kroenke, Pfizer 교육 지원)는 유지하는 것이 안전하다. | 위 두 문서에서 해석 | [원문 확인] + 해석 |
| **K-PHQ-9 (박승진 외 2010):** Park SJ, Choi HR, Choi JH, Kim KW, Hong JP. 한글판 우울증 선별도구(PHQ-9)의 신뢰도와 타당도. *대한불안의학회지(Anxiety and Mood)* 2010;6(2):119–124. Kroenke 2001 부록의 PHQ-9를 번역했고, "원저자에게 e-mail을 통해 원문의 사용에 대한 허락을 얻었다"(본문 p.120). 번역위원회 검토 후 역번역 절차를 거쳤다. 대상은 우울장애 외래환자 86명이다. α=0.81. 검사–재검사 r=0.89 (n=30, 5~6일 간격, 문항별 r 0.64~0.93). 논문 부록에 한글 문항 전문이 실려 있다. | https://koreascience.kr/article/JAKO201025247234261.do , PDF: https://koreascience.or.kr/article/JAKO201025247234261.pdf | [원문 확인] |
| K-PHQ-9 (Park 2010) 부록의 응답 선택지는 "없음 / 2,3일 이상 / 7일 이상 / 거의 매일"이다. 문항 1과 2의 순서도 원판과 다르다: 1번이 기분 가라앉음, 2번이 흥미 저하. 현재 surveys.yaml의 anchors("전혀 방해받지 않았다 / 며칠 동안 / 7일 이상 / 거의 매일")와 문항 순서(1번 흥미)는 이 판과 일치하지 않는다. | 같은 논문 부록 | [원문 확인] |
| 다른 한국어 PHQ-9 타당화 연구: Han C 외 2008 (노인 1,060명, 절단점 5, α=0.88, 재검사 r=0.60), *Compr Psychiatry* 49(2):218–223, doi:10.1016/j.comppsych.2007.08.006 / Kim M 외 2023 (일반인 6,022명, 절단점 5, 민감도 89.9%, 특이도 84.1%), *Psychiatry Investig* 20(9):853–860, doi:10.30773/pi.2023.0100 / Shin C 외 2020 (전국 규준 10,759명, α=0.79), *BMC Psychiatry* 20:194, doi:10.1186/s12888-020-02613-0 | Europe PMC 초록 | [초록 확인] |
| 박승진 외 2010 번역본의 저작권과 재배포 조건을 명시한 문서는 찾지 못했다. Pfizer가 원판의 번역 자유를 허락했으므로 번역 자체는 허용된다. 그러나 특정 번역문(논문 부록)을 앱에 복제할 때의 조건은 저자나 학회 확인이 필요하다. | 검색: "한글판 PHQ-9 저작권", koreascience 원문 | [미확인] → 근거 탐색 실패 |
| **K-GAD-7 (Ahn 외 2019):** Ahn JK, Kim Y, Choi KH. The psychometric properties and clinical utility of the Korean version of GAD-7 and GAD-2. *Frontiers in Psychiatry* 2019;10:127. doi:10.3389/fpsyt.2019.00127. 대상은 지역사회 성인 1,157명이다. α=0.93. GAD 진단 기준(MINI) 최적 절단점은 **≥8**이다(민감도 .811, 특이도 .845). 사용한 번역본은 phqscreeners.com의 한국어 GAD-7(Pfizer)이며, 논문은 이 번역이 Seo & Park 2015에서 처음 만들어졌다고 기술한다. 검사–재검사 신뢰도와 심각도 구간 제시는 없다. | https://www.frontiersin.org/articles/10.3389/fpsyt.2019.00127/full | [원문 확인] |
| Seo JG, Park SP. Validation of the GAD-7 and GAD-2 in patients with migraine. *J Headache Pain* 2015;16:97. doi:10.1186/s10194-015-0583-8. 편두통 환자 146명, α=0.915, 절단점 5 (민감도 78.1%, 특이도 74.6%). | Europe PMC 초록 | [초록 확인] |

### 1.2 ASRM과 경조증 선별 대안

| 주장 | 근거 | 수준 |
|---|---|---|
| **ASRM 원판:** Altman EG, Hedeker D, Peterson JL, Davis JM. The Altman Self-Rating Mania Scale. *Biological Psychiatry* 1997;42(10):948–955. doi:10.1016/S0006-3223(96)00548-3 | Europe PMC 초록 | [초록 확인] |
| 저작권: 1997년 Elsevier 저작권 표기가 있다. DSM-5 Level 2—Mania—Adult(=ASRM) 양식에는 "researchers and clinicians for use with their patients"에 한해 허락 없이 복제할 수 있다는 문구가 있고, 그 밖의 용도는 Elsevier 허가가 필요하다고 안내한다. | APA 양식 PDF(https://www.psychiatry.org/File%20Library/Psychiatrists/Practice/DSM/APA_DSM5_Level-2-Mania-Adult.pdf)를 직접 열려 했으나 404였다. 검색 스니펫과 사본(Scribd)으로만 확인함 | [2차 확인] |
| 해석: 연구용 캡스톤은 "researchers" 범위에 해당할 가능성이 있다. 그러나 문항을 앱에 넣어 **배포**하면 범위를 벗어날 수 있다. 원문 문항을 넣으려면 Elsevier(또는 APA 경유) 확인이 필요하다. 현재처럼 영역명만 쓰는 방식이 안전하다. | 위 내용에서 해석 | 해석 |
| **K-ASRM (비임상):** Kim BN, Kwon SM. Initial psychometric properties of the Korean Altman Self-Rating Mania Scale: preliminary validation study in a non-clinical sample. *Psychiatry Investig* 2017;14(5):562–567. doi:10.4306/pi.2017.14.5.562. 원저자 Altman에게 타당화 허락을 받았고(2015-03-24, 개인 서신), 번역 후 이중언어자가 검토했다. 대학생 1,091명, α=0.73, 단일요인. 평균 6.16, SD 3.37 (N=555). 절단점 분석은 없고 "임상 표본에서 추후 분석"이라고 적었다. CC BY-NC 4.0 공개 논문이며, 문항은 온라인 부록에 있다. | 논문 PDF 본문 | [원문 확인] |
| 주의: 한국 대학생 평균(6.16)이 원판 절단점 6과 거의 같다. 따라서 원판 ≥6을 한국 비임상 표본에 그대로 쓰면 특이도가 낮을 수 있다. | 위 수치에서 해석 | 해석 |
| **K-ASRM (임상):** Kim BN, Shin Y, Park J, Baek JH. Is longer always better? Clinical validation of the Korean Altman Self-Rating Mania Scale with a comparison of 5-item versus 11-item versions. *Psychiatry Investig* 2026;23(4):460–467. doi:10.30773/pi.2025.0241. 양극성·우울장애 환자 122명. K-ASRM-5는 ω=0.81, AUC 0.78이고, Youden 기준 최적 절단점은 **≥3**이다(민감도 .82, 특이도 .63). 검사–재검사는 보고되지 않았다. | 학술지 웹 본문 | [원문 확인] (웹 본문 요약 추출) |
| **대안: HCL-32.** Angst J 외 2005, *J Affect Disord* 88:217–233. 저작권은 취리히대학교에 있으며 무료라고 알려져 있다. 한 배포본은 연구·교육용으로 한정하고 상업적 사용을 금지한다. 한국판으로는 HCL-32-R2 (Yoon BH 외 2017, *Clin Psychopharmacol Neurosci* 15(4):352–360, doi:10.9758/cpn.2017.15.4.352; BD 대 MDD 절단점 ≥16, 민감도와 특이도 각 70%, α=0.91)와 2009년 *한국심리학회지: 임상* 판(절단점 12)이 있다. **한계:** HCL-32는 "평생 중 들뜬 시기"를 묻는 평생형 체크리스트라서 **현재 상태** 점검에는 맞지 않는다. | 저작권: Wikipedia, UNC 배포본 / 한국판: 대학 리포지토리 초록 | 저작권 [2차 확인], 한국판 [초록 확인] |
| 결론: 무료이면서 한국어로 타당화되었고 **현재 상태**를 재는 경조증 척도는 찾지 못했다. ASRM이 사실상 유일한 후보이며, APA 양식의 연구자·임상가 복제 허용과 Kim & Kwon 2017의 원저자 허가가 있다. 앱에 문항 원문을 넣으려면 별도 확인이 필요하다. | 검색: ASRM copyright, HCL-32 license, Korean hypomania scale | 근거 탐색 부분 실패 |

---

## 2. 공식 채점과 심각도 구간

| 척도 | 구간 / 절단점 | 1차 출처 | 수준 |
|---|---|---|---|
| PHQ-9 | 5·10·15·20 = mild·moderate·moderately severe·severe. 총점 범위 0–27. ≥10일 때 주요우울증에 대해 민감도 88%, 특이도 88% (MHP 재면접 580명 기준). | Kroenke K, Spitzer RL, Williams JBW. The PHQ-9: validity of a brief depression severity measure. *J Gen Intern Med* 2001;16(9):606–613. doi:10.1046/j.1525-1497.2001.016009606.x | [초록 확인] (NCBI efetch 초록) |
| PHQ-9 | 0–4 None-minimal / 5–9 Mild / 10–14 Moderate / 15–19 Moderately severe / 20–27 Severe 표. 이 표의 원출처는 Kroenke & Spitzer, *Psychiatric Annals* 2002;32:509–521이다. | PHQ 매뉴얼 Table 4 | [원문 확인] |
| GAD-7 | 5·10·15 = mild·moderate·severe ("might be interpreted as"라는 표현). ≥10일 때 민감도 89%, 특이도 82%. α=0.92. 검사–재검사 ICC=0.83 (1주 이내 회송, n=236). | Spitzer RL, Kroenke K, Williams JBW, Löwe B. A brief measure for assessing generalized anxiety disorder: the GAD-7. *Arch Intern Med* 2006;166(10):1092–1097. doi:10.1001/archinte.166.10.1092 | [원문 확인] (JAMA 본문) |
| ASRM | 하위척도 점수 ">5"(즉 ≥6)일 때 민감도 85.5%, 특이도 87.3%. 재검사는 우울 20명, 조증 10명으로 "significant"라고만 적혀 있고 계수는 초록에 없다. | Altman 외 1997 | [초록 확인] (계수 [미확인]) |
| 한국판 PHQ-9 | 절단점은 표본마다 다르다: 일반인·노인 ≥5 (Kim 2023, Han 2008), 원판 ≥10 인용 (Park 2010). **한국에서 5/10/15/20 심각도 구간을 따로 검증한 연구는 찾지 못했다.** | 위 표 1.1 | [초록 확인] / 구간 검증은 근거 탐색 실패 (검색: 국가건강검진 PHQ-9 판정, 국립정신건강센터 지침) |
| 한국판 GAD-7 | 진단 절단점 ≥8 (Ahn 2019). 한국 심각도 구간 연구는 없다. 참고로 NHS IAPT의 GAD-7 caseness 기준도 ≥8이다(아래 3절). | Ahn 2019 | [원문 확인] |
| 한국판 ASRM | 임상 표본 ≥3 (Kim 2026). 비임상 표본에서는 절단점 미제시 (Kim & Kwon 2017). | 위 표 1.2 | [원문 확인] |

**결론:** 현재 surveys.yaml의 구간(PHQ-9 0-4/5-9/10-14/15-19/20-27, GAD-7 0-4/5-9/10-14/15-21, ASRM ≥6)은 원판 1차 출처와 정확히 일치한다. 한국판 구간이 따로 검증되었다고 말할 수는 없다. 교수님 답변은 "원판 구간을 쓰고, 한국판은 신뢰도와 절단점만 타당화되었다"로 하는 것이 정확하다.

---

## 3. 반복 실시에서 점수 차이가 얼마면 의미 있는가

### 3.1 문헌 수치

| 지표 | 값 | 출처 | 수준 |
|---|---|---|---|
| PHQ-9 재검사 | 자기보고와 MHP 전화면접 간 r=0.84. 흔히 "48시간 이내, 평균 5.08 대 5.03"으로 인용되지만, 48시간과 평균값은 원문으로 확인하지 못했다(PMC 접근 차단). | Kroenke 2001 | [2차 확인] (Wikipedia 등) |
| PHQ-9 α | 0.89 (1차 진료), 0.86 (산부인과) | Kroenke 2001 | [2차 확인] |
| PHQ-9 재검사 (7일), MCID | "excellent" 재검사 신뢰도. 개인 변화의 MCID를 **2×SEM = 5점**으로 추정. 대상은 IMPACT 노인우울 434명. | Löwe B, Unützer J, Callahan CM, Perkins AJ, Kroenke K. Monitoring depression treatment outcomes with the PHQ-9. *Med Care* 2004;42(12):1194–1201. doi:10.1097/00005650-200412000-00006 | [초록 확인] (재검사 계수 [미확인]) |
| **PHQ-9 MDC (최신 개인자료 메타분석)** | 94개 연구, 42,548명. 통합 α=0.84. **MDC95=5.72** (95% CI 5.54–5.90, 95% PI 4.00–7.44), MDC90=4.79, MDC67=2.92. 공식은 MDC95=1.96×√2×SEM, SEM=SD×√(1−α). 실무 기준으로 "6점"을 제안했고, 전문 정신건강 환경에서는 더 높게(7점) 잡을 수 있다고 했다. | Wang Y, Wu Y, … Thombs BD (DEPRESSD). Minimal detectable change of the PHQ-9, PHQ-8, and PHQ-2: individual patient data meta-analysis. *BMJ* 2026;394:e100119. doi:10.1136/bmj-2026-100119 | [원문 확인] |
| PHQ-9 SEM | 5.72 / (1.96×√2) ≈ **2.06점** | 위 BMJ 2026에서 | [계산] |
| **PHQ-9·GAD-7 신뢰할 만한 변화 지수(RCI)** | 표 "Clinical cut-offs and reliable change index": **PHQ-9 caseness ≥10, RCI ≥6**, **GAD-7 caseness ≥8, RCI ≥4** | National Collaborating Centre for Mental Health. *The Improving Access to Psychological Therapies Manual — Appendices and helpful resources*, Version 2, Dec 2019 (초판 2018). NHS England. 사본: https://wp.ufpel.edu.br/ipab/files/2022/06/iapt-manual-appendices-and-helpful-resources-v3.pdf | [원문 확인] (PDF 표를 좌표 기준으로 추출) |
| 같은 RCI를 현재 매뉴얼(NHS Talking Therapies manual v7, 2024)도 쓴다. BMJ 2026은 이 6점 기준에 "no supporting analyses have been published"라고 지적한 뒤 자신들의 MDC95 5.72가 이와 일치한다고 보고했다. | BMJ 2026 본문 / v7 원문은 404 | [원문 확인] (BMJ) / v7 원문 [미확인] |
| GAD-7 MCID | **4점** (만성우울 다기관 시험 261명, 12주·48주, HRSD-24를 기준으로 한 anchor) | Toussaint A, Hüsing P, Gumz A, Wingenfeld K, Härter M, Schramm E, Löwe B. *J Affect Disord* 2020;265:395–401. doi:10.1016/j.jad.2020.01.032 | [초록 확인] |
| GAD-7 SEM | 방법 ①: NHS RCI 4를 1.96√2로 나누면 ≈ **1.44점**. 방법 ②: 일반인 표본(Löwe 외 2008, *Med Care* 46(3):266–274, doi:10.1097/MLR.0b013e318160d093; α=0.89, SD≈3.2–3.5)에서 SEM ≈ 3.4×√0.11 ≈ 1.13점. | NHS IAPT / Löwe 2008 초록 | [계산] |
| K-ASRM SEM | Kim & Kwon 2017 (α=0.73, SD 3.37)에서 SEM ≈ 1.75, MDC95 ≈ 4.85. 비임상 대학생 자료이고 내적일관성 기반이라 약한 근거다. ASRM의 RCI나 MCID 문헌은 찾지 못했다. | Kim & Kwon 2017 | [계산] / RCI는 근거 탐색 실패 |
| 한국판 재검사 | K-PHQ-9: r=0.89 (5~6일, n=30). 노인판: r=0.60. K-GAD-7: 보고 없음. | Park 2010, Han 2008 | [원문 확인] / [초록 확인] |

### 3.2 "3회 중 max−min" 판정으로 옮기기

같은 사람에게 측정만 반복할 때 점수는 오차 SD=SEM으로 흔들린다고 가정한다(고전검사이론). 이때 다음이 성립한다.

- 두 번 측정한 차이의 95% 상한은 1.96×√2×SEM이다. 이것이 MDC95이고 RCI와 같은 개념이다.
- k번 측정한 범위(max−min)의 95% 상한은 q(0.95; k, ∞)×SEM이다. q는 스튜던트화 범위 분포의 분위수다. scipy로 계산한 값: k=2는 2.772(=1.96√2), k=3은 **3.314**, k=4는 3.633, k=5는 3.858.

| 척도 | SEM | 2회 차이 95% | **3회 범위 95%** | 5회 범위 95% |
|---|---|---|---|---|
| PHQ-9 | 2.06 (BMJ 2026) | 5.72 → 6 | **6.8 → max−min ≤6** | 7.9 |
| GAD-7 | 1.44 (NHS RCI 역산) | 4.0 | **4.8 → max−min ≤4** | 5.6 |
| ASRM | 1.75 (K-ASRM, 약함) | 4.85 | **5.8 → max−min ≤5** | 6.8 |

모든 값은 [계산]이다. 이 계산은 사람 수준의 측정오차만 있을 때 허용되는 흔들림이다.

**해석:** 현재 "≤4"는 GAD-7에서는 사람의 측정오차 수준과 맞고, PHQ-9에서는 사람보다 엄격하다. 관찰된 1/6/11(범위 10)은 어떤 기준으로도 사람의 재검사 오차를 크게 넘는다. 이는 페르소나 상태가 실행마다 다르게 표현되고 있다는 뜻이다.

### 3.3 반복 횟수 k의 근거

- k회 평균의 표준오차는 SEM/√k이다(고전검사이론, Spearman–Brown 계열의 표준 결과).
- 목표 구간 폭은 5점이다(PHQ-9 5–9, 10–14, 15–19; GAD-7 5–9, 10–14). 평균의 95% 신뢰구간 반폭을 구간 반폭 2.5 이하로 두려면 k ≥ (1.96·σ/2.5)²가 필요하다.
  - σ = PHQ-9 SEM 2.06이면 k ≥ 2.6 → **3회**.
  - σ = GAD-7 SEM 1.44이면 k ≥ 1.3 → 2회.

  [계산] 즉 **LLM의 실행 간 흔들림이 사람의 재검사 오차 수준이라면 3회로 충분하다**. 실측 실행 간 SD가 그보다 크면 같은 식으로 k를 늘려야 한다. 예를 들어 σ=3이면 k=6이다.
- LLM 실행 횟수에 대한 표준 규범은 찾지 못했다. 선행연구는 1회(PersonaLLM, 페르소나당), 10회(PsychoBench), 30회(PsychBench)로 제각각이다(4절). → **근거 탐색 실패**. 위 공식으로 정하는 수밖에 없다.

---

## 4. LLM이나 LLM 페르소나에 설문을 실시한 선행연구

| 연구 | 반복 | 샘플링 | 제시 방식 | 신뢰도 지표 | "목표와 일치" 판정 기준 | 수준 |
|---|---|---|---|---|---|---|
| Serapio-García G, Safdari M, Crepy C, Sun L, Fitz S, Romero P, Abdulhai M, Faust A, Matarić M. A psychometric framework for evaluating and shaping personality traits in large language models. *Nature Machine Intelligence* 2025;7:1954–1968. doi:10.1038/s42256-025-01115-6 (arXiv:2307.00184) | 프롬프트 변형 1,250개 = 인물묘사 50 × 지시문 5 × 후문 5 | 생성하지 않고, 선택지별 **로그확률**로 최고 선택지를 채택(결정적) | **문항별 단독 제시.** 순서효과와 맥락길이 영향을 막기 위해서다. | Cronbach α, Guttman λ6, McDonald ω. 수렴·변별 타당도(MTMM, 변별 Δ≥0.40), 준거 타당도 | 특성 강도를 9단계로 조작하고 점수와의 Spearman ρ를 봄(11/12 모델에서 평균 ρ≥0.80). 최저·최고 단계 중앙값 차이 Δ도 봄. | [원문 확인] (ar5iv 본문 앞 1/3), DOI는 Crossref로 확인 |
| Jiang H, Zhang X, Cao X, Breazeal C, Roy D, Kabbara J. PersonaLLM. *Findings of NAACL 2024*, 3605–3627. doi:10.18653/v1/2024.findings-naacl.229 | 유형 32개 × 페르소나 10개 = 320개. 페르소나당 1회. | temperature **0.7** | BFI-44 **전체를 한 프롬프트**에 넣고 "(a) 5" 형식으로 응답받음 | 없음(집단 비교) | 고·저 특성 집단 평균을 t검정과 Cohen's d로 비교(GPT-4 d=4.22–6.30). **개별 페르소나 수준의 일치 판정은 없다.** | [원문 확인] |
| Wang J, Xiao Y, Li Y, Song C, Xu C, Tan C, Li W. Towards a client-centered assessment of LLM therapists by client simulation (ClientCAST). arXiv:2406.12266, 2024 | 대상 세션 수십~수백 개(평균 300·10 세션). 반복 횟수 명시는 찾지 못함. | 내담자 시뮬레이션 0.7, 정보 추출 0 | 프로필 증상 목록을 PHQ-9·GAD-7·OQ-45 문항으로 정의 | 세션 간 평가 상관(안정성) | **설문 자기보고로 판정하지 않는다.** 세션에서 다시 추출한 증상과 원래 프로필을 비교(recall, F1)했고, 결과는 "generally consistent … though not perfectly"였다. | [원문 확인] |
| Huang J 외. Who is ChatGPT? Benchmarking LLMs' psychological portrayal using PsychoBench. *ICLR 2024* (arXiv:2310.01386) | 척도마다 **10회 독립 실행**, 평균±SD 보고 | temperature 0 (LLaMA는 0.01) | 전체 문항을 한 프롬프트에 넣되 **문항 순서를 섞음** | 평균·SD | 사람 규범과 F검정·t검정으로 비교 | [원문 확인] |
| Keough P. PsychBench: Auditing epidemiological fidelity in LLM mental health simulations. arXiv:2604.17359, 2026 (단독 저자 프리프린트, 동료심사 전) | 집단·모델·조건마다 30회 | temperature 0.95–1.0 | 명시 없음(문항 수준 자료는 있음) | 실행 간 r=0.91, 평균절대편차 1.83점 | PHQ-8을 3.6–6.1점 **과대추정**. 절단점(≥10) 분류가 실행 사이에 바뀐 비율이 12–33%(PHQ-8 전체 34.2%, GAD-7 33.3%). 분산 압축(SD 비 0.38–0.86). | [원문 확인] (HTML 앞 86%) |
| Liu S 외. Eeyore: realistic depression simulation. arXiv:2503.00018, 2025 | – | – | – | – | 초록에는 설문 자기보고 검증이 없다(전문가 평가와 프로필 준수도). | [초록 확인] |
| Lee J, Lim K, Jung YC, Kim BH. PSYCHE. arXiv:2501.01594, 2025 | – | – | – | – | 평가 대상은 면담 에이전트이고, 시뮬레이션 환자에게 설문을 실시하지 않는다. | [2차 확인] |

### 4.1 알려진 응답 편향

| 편향 | 근거 | 수준 |
|---|---|---|
| 선택지 순서나 라벨 편향("A" 쪽으로 기움). 순서를 무작위화하면 응답이 균등분포 쪽으로 간다. | Dominguez-Olmedo R, Hardt M, Mendler-Dünner C. Questioning the survey responses of large language models. *NeurIPS 2024* | [2차 확인] (초록 스니펫) |
| 선택지 순서를 뒤집으면 성격검사 점수가 통계적으로 유의하게 달라진다(option-order symmetry 위반). | Gupta A, Song X, Anumanchipalli G. Self-assessment tests are unreliable measures of LLM personality. *BlackboxNLP 2024*, 301–314. doi:10.18653/v1/2024.blackboxnlp-1.20 | [2차 확인] |
| 지시문, 바꿔쓰기, 언어, 라벨, 순서 등 2,500개 설정에서 BFI 응답은 대체로 일관됐다(반대 방향의 증거). | Huang J 외. On the reliability of psychological scales on LLMs. *EMNLP 2024*, 6152–6173 | [2차 확인] |
| RLHF 모델은 사람의 설문 반응편향(문항 표현 변화에 대한 반응)을 재현하지 못하고, 사람이 무시하는 사소한 변화에 민감하다. | Tjuatja L 외. *TACL* 2024;12:1011–1026. doi:10.1162/tacl_a_00685 | [초록 확인] (구체적 편향 종류는 [미확인]) |
| 분산 압축과 최빈값 지향("textbook" 반응). 과제의 "있는 증상은 다 2점"과 같은 양상이다. | PsychBench 2026 (저자의 가설 수준) | [원문 확인], 근거 약함 |
| 묵종(acquiescence)이나 중앙화(central tendency)를 PHQ류 빈도척도에서 직접 측정한 LLM 연구 | 찾지 못함 | 근거 탐색 실패 |

---

## 5. 제안 점검 기준과 각 부분의 근거

| # | 기준 (제안) | 근거 | 수준 |
|---|---|---|---|
| 0 | 구간·절단점은 현행 그대로 둔다(PHQ-9 5/10/15/20, GAD-7 5/10/15, ASRM ≥6). 단, 한국판 ASRM은 ≥3(임상)이고 비임상 평균이 6.16이라는 점을 한계로 명시한다. | Kroenke 2001; Spitzer 2006; Altman 1997; Kim 2026; Kim & Kwon 2017 | [초록]/[원문] |
| 1 | **실행 수 k=3** (temperature 0.7 유지) | k ≥ (1.96·SEM/2.5)²에 PHQ-9 SEM 2.06(BMJ 2026)을 넣으면 2.6 → 3. 단 이 근거는 "LLM 흔들림 ≈ 사람 측정오차"를 전제한다. 파일럿에서 실행 간 SD를 재서, 더 크면 k를 늘린다. | [계산] |
| 2 | **위치 규칙:** 3회 평균이 목표 구간 안에 들어야 한다. | 임상에서는 1회 점수를 구간에 넣어 분류한다(Kroenke 2001; PHQ 매뉴얼 Table 4). k회 평균은 단일 실시보다 오차가 작다(SEM/√k). | [원문]+[계산] |
| 3 | **흔들림 규칙 (기존 "≤4"를 대체):** max−min ≤ q(0.95;3)×SEM. **PHQ-9 ≤6, GAD-7 ≤4, ASRM ≤5.** 더 보수적인 안은 "모든 쌍의 차이 < RCI", 즉 PHQ-9 ≤5, GAD-7 ≤3. | SEM: BMJ 2026 (PHQ-9), NHS IAPT RCI ≥4 (GAD-7), Kim & Kwon 2017 (ASRM, 약함). q=3.314는 스튜던트화 범위 분포. 의미는 "사람이 같은 상태에서 다시 응답했을 때 95%가 들어오는 범위"다. | [원문 확인] 수치 + [계산] |
| 4 | 응답 누락이 있으면 그 실행은 실패로 처리한다(현행 유지). | 매뉴얼은 문항별 점수를 합산해 총점을 정의하므로, 결측이 있으면 총점이 정의되지 않는다. | [원문 확인] (매뉴얼 채점 정의) |
| 5 | **확인 라운드 = 재검사 유추:** 새 시드로 3회를 더 돌려 규칙 2·3을 다시 적용한다. 추가로 두 라운드 평균의 차이가 1.96·√(2/3)·SEM 이하여야 한다(PHQ-9 ≤3.3, GAD-7 ≤2.3). | 재검사 개념(Spitzer 2006 1주, Löwe 2004 7일, Park 2010 5~6일)을 시드 재추출에 유추해 적용함. 시간 간격이 없다는 점에서 진짜 재검사가 아니다. 여러 번 다시 뽑다가 통과한 시도만 고르면 우연한 통과가 섞이므로 독립 반복으로 확인한다는 일반 통계 원리. | 유추·[계산]. 확인 라운드를 직접 지지하는 LLM 문헌은 **근거 탐색 실패** |
| 6 | **재생성 최대 5회** | 문헌 근거 없음 → **근거 탐색 실패** (검색: LLM persona questionnaire retry/reroll, simulated patient regeneration). 계산 예산으로 명시한다. 한 시도의 통과확률이 p일 때 n회 모두 실패할 확률은 (1−p)ⁿ이다. p=0.5면 n=5에서 3%다. 실제 p는 로그로 보고한다. | [계산] |
| 7 | 문항 수준 일치율(현재 약 60%)은 **보고만 하고 판정에는 쓰지 않는다.** | 사람 문항별 재검사 r=0.64–0.93(Park 2010)은 있지만, 문항 정확일치율의 사람 규범은 찾지 못했다 → 근거 탐색 실패. | [원문]/탐색 실패 |
| 8 | 제시 방식: 문항을 하나씩 제시하거나(Serapio-García 2025) 문항 순서를 섞는다(PsychoBench). 선택지 순서나 라벨 효과도 점검한다(Gupta 2024; Dominguez-Olmedo 2024). | 4절 | [원문]/[2차] |
| 9 | 문항 표현: 앱에 원문을 넣는다면 PHQ-9·GAD-7은 허가 불필요(Pfizer 문구). 한국어는 phqscreeners 한국어판(K-GAD-7은 Ahn 2019에서 타당화) 또는 Park 2010 판을 쓰되, 선택지와 문항 순서를 그 판과 일치시킨다. ASRM은 영역명 유지를 권장한다. | 1절 | [원문]/[2차] |

### 남은 위험 (과제 관찰과의 연결)

- "증상이 있으면 빈도와 무관하게 2점"이라는 양상은 PHQ 채점 정의상 "7일 이상(more than half the days)"에 해당한다. 증상 수에 따라 총점이 기계적으로 정해져 경도 사례를 과대평가하게 된다. PsychBench의 +3.6~6.1점 과대추정과 같은 방향이다. 흔들림 규칙만으로는 이 편향(평균 이동)을 잡지 못하므로 규칙 2(평균이 구간 안)가 필수다.
- 결과 1/6/11은 규칙 3의 어느 안으로도 탈락한다. 정상 동작이다.

## 검색했지만 실패한 항목 요약

1. 한국 PHQ-9·GAD-7 **심각도 구간**의 공식 한국 기준 (국가건강검진, 국립정신건강센터)
2. 박승진 외 2010 번역문의 재배포 조건
3. ASRM RCI/MCID와 원판 재검사 계수
4. Kroenke 2001의 "48시간·평균 5.08/5.03" 원문 (PMC 접근 차단)
5. LLM 설문 반복 횟수나 재생성 횟수의 규범
6. PHQ 빈도척도에서 LLM의 묵종·중앙화 편향을 직접 측정한 연구
7. NHS Talking Therapies manual v7 원문 (404). 대신 NCCMH 부록 v2(2019)와 BMJ 2026 인용으로 확인함.
