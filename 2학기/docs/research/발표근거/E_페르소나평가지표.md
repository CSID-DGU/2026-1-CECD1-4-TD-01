# 조사 E. "잘 만든 페르소나(가상 내담자)"를 판정하는 지표의 문헌 지도

작성일: 2026-11-10 · 목적: 페르소나 평가 지표마다 "왜 이 지표인가, 누가 쓰는가"에 답할 수 있게 한다.
읽기만 한 문서: `docs/research/04_페르소나_대화.md` §2·§9, `research_C_validation.md` (프로젝트 파일은 수정하지 않음)

## 0. 표기와 범위

| 표기 | 의미 |
|---|---|
| **[원문 확인]** | 논문 PDF 본문이나 표를 직접 열어 확인함. arXiv PDF를 `pdftotext`로 추출해 읽었음. 표 배치가 깨진 곳이 있으므로 발표 전에 표 번호를 눈으로 다시 대조할 것 |
| **[초록 확인]** | PubMed/Europe PMC 초록이나 arXiv 초록 페이지에서만 확인함 |
| **[2차 확인]** | 다른 문헌이나 검색 요약에 인용된 내용으로만 확인함 |
| **[미확인]** | 이번 탐색에서 확인하지 못함. 인용하지 말 것 |

- 원문 PDF 텍스트는 `scratchpad/dl_E/*.txt`에 저장했다(PATIENT-Ψ, Roleplay-doh, Yang 2025, Eeyore, PSI-Bench v2, AnnaAgent, Chen 2023, PsyCLIENT v3, Stapleton 2023, CPsyCoun, SimPatient). ClientCAST는 기존 `scratchpad/clientcast.txt`를 썼다.
- **중복 회피**: (a) 페르소나가 PHQ-9·GAD-7·ASRM을 직접 작성해 목표 중증도를 확인하는 절차는 다른 조사 범위다. (b) 현실감 평정·판별 과제·오증상률의 **수치 합격선**은 `research_C_validation.md` D·E절을 따른다. 이 문서는 그 두 가지를 **참조만** 한다.
- 저작권 규칙에 따라 원문 직접 인용은 하지 않고 모두 의역했다.

---

## 1. 한눈에 보기

1. **인간 표준화 환자(SP) 문헌**이 "잘 만든 SP"를 판정할 때 공통으로 보는 축은 세 가지다. ① **사례 묘사 정확도**: 대본의 항목을 얼마나 정확히 재현하는가(Tamblyn 1991: 평균 90.2%, 93.4%). ② **반복 일관성**: 같은 역할을 여러 번, 여러 SP가 맡아도 같은가(ASPE SOBP 3.2.4). ③ **진정성 있는 연기와 피드백 능력**(MaSP, NESP).
2. **LLM 내담자 문헌**은 여기에 다섯 축을 더한다. ④ 스타일·저항 같은 **행동 충실도**, ⑤ 상담자의 기술에 따라 반응이 달라지는 **반응성**, ⑥ 실제 내담자와 비교한 **언어 분포**(길이·어휘·우울 표지), ⑦ **페르소나 간 다양성**, ⑧ 수련생 입장의 **교육적 유용성**. 위기 표현은 Eeyore가 평정 차원으로 넣은 사례와 Stapleton 2023의 문제 제기 정도만 있어 근거가 가장 얇다.
3. **평가 방법의 경향**: 2024–2026 논문 대부분이 프로필 일관성을 GPT-4·GPT-4o 판정기로 쟀다(Yang, Eeyore, AnnaAgent, PATIENT-Ψ 정확도). 그런데 같은 문헌 안에 LLM 판정기의 한계를 보여 주는 증거가 있다.
   - PATIENT-Ψ: LLM 평가자가 전문가와 **반대 방향**으로 선호했다.
   - Eeyore: GPT-4o 면접 판정기가 모델 간 차이를 **구별하지 못했다**.
   - PSI-Bench: LLM 판정 대신 **해석 가능한 분포 지표**를 썼고, 이 지표의 순위가 전문가 판단과 높게 일치했다(쌍대 κ = .82).

   따라서 "LLM 판정기 없이 규칙 지표와 사람 평정만 쓴다"는 우리 원칙은 문헌으로 방어할 수 있다.
4. **우리 현재 지표 목록(04 §9.2)과 비교한 공백**: 반응성(상담 기술에 대한 민감도), 페르소나 간 다양성, 위기 표현 충실도, 세션 간 재현성이 빠져 있거나 약하다. 6절의 권장 지표 9개는 이 공백을 메우면서 기존 지표를 묶은 것이다.

---

## 2. 인간 SP 품질 문헌: 무엇을, 어떤 도구로 재는가

| 문헌 | 평가 대상과 차원 | 도구·방법 | 핵심 결과 | 검증 |
|---|---|---|---|---|
| **Tamblyn, Klass, Schnabl, Kopelow 1991**, *Med Educ* 25(2):100–109. doi:10.1111/j.1365-2923.1991.tb00035.x | SP 증상 제시의 **정확도**, 반복 재현성(replicability), 기관 간 이식성(portability) | 무작위 표본 839개 학생–환자 면담 녹화(환자 88명, 사례 27개, 2개 기관)를 사례별 체크리스트로 평정 | 평균 정확도 **90.2%(1987), 93.4%(1988)**. 15명은 만점이었으나 11명은 평균 80% 미만이었고 일부 면담은 30%까지 떨어짐. 함께 훈련한 SP끼리 35개 비교 중 6개에서 정확도가 유의하게 달랐음 | [초록 확인] |
| Tamblyn 외 1990, *Acad Med* 65(9 Suppl):S55–6. doi:10.1097/00001888-199009000-00042 | 정확도에 영향을 주는 요인 | — | 초록 없음 | [초록 확인: 서지만] |
| **Vu & Barrows 1994**, *Educational Researcher* 23(3):23–30. doi:10.3102/0013189X023003023 | SP 기반 수행평가의 실행 가능성·신뢰도·타당도 개관 | 대규모 SP 평가 결과 종합 | 요청서의 "SP 정확도 약 85–95%" 수치는 이번에 원문에서 확인하지 못함 | [초록 확인: 서지·범위만]. 정확도 수치 **[미확인]** |
| **Wind, Van Dalen, Muijtjens, Rethans 2004 (MaSP)**, *Med Educ* 38(1):39–44. doi:10.1111/j.1365-2923.2004.01686.x, PMID 14962025 | 교육 장면에서 SP 개인의 수행. 학생·교수·전문가 면담으로 "좋은 SP 수행"의 핵심 특징을 추출해 체크리스트로 구성 | 서면 체크리스트. 학생 152명, 회수 398부 | Cronbach α = **.73**. 일반화가능도 분석상 SP 1명을 신뢰성 있게 평가하려면 체크리스트 **12부**가 필요 | [초록 확인] |
| MaSP의 하위척도 | **진정성(authenticity)** 연기와 **피드백** 품질의 2개 하위척도 | — | 피드백 품질을 깊이 평가하기에는 세밀하지 않다는 후속 평가 | [2차 확인: BMC Med Educ 2012 (boris.unibe.ch/15819) 검색 요약]. 문항 원문 [미확인] |
| **Bouter, van Weel-Baumgarten, Bolhuis 2013 (NESP)**, *Acad Med* 88(2):253–259. doi:10.1097/ACM.0b013e31827c0856, PMID 23269298 | SP의 **역할 연기(role-play)**, 피드백 과정, 피드백 규칙 적용의 3요인 | 반구조화 면담 → 주성분분석 → 확인적 요인분석 | 신뢰도: 역할 연기 **.86**, 피드백 과정 .83, 피드백 규칙 .79, 전체 .92. SP당 8–20부면 만족~우수 신뢰도 | [초록 확인]. 요청서의 "Simulation in Healthcare" 게재는 틀림(실제는 *Academic Medicine*) |
| **Lewis 외 2017, ASPE SOBP**, *Adv Simul* 2:10. doi:10.1186/s41077-017-0043-4 | 5영역: 안전한 작업환경, 사례 개발, 역할 연기·피드백·평가도구 작성 훈련, 프로그램 관리, 전문성 개발 | 실무 기준(practice) 목록 | 3.2.4: 각 SP가, 그리고 같은 역할을 맡은 SP들끼리 **정확하고 일관되게** 연기하도록 함. 고부담 평가에서는 반복 가능성을 높이고, 형성 평가에서는 학습자에 맞춘 유연한 반응을 허용함. 3.2.2: 정동·증상·행동 리허설. 3.2.3: 예상하지 못한 질문 대응. 4.6: 정기적 품질 자료 수집과 피드백 | [원문 확인: PMC5806371] |
| **Schlegel, Bonvin, Rethans, van der Vleuten 2015**, *Med Teach* 37(8):730–737. doi:10.3109/0142159X.2014.970989 | SP **역할 정확도**(role accuracy). 대본에 얼마나 가깝게 연기하는가 | 사례 특이 평정도구. 맹검 교수 2인이 녹화 192건 평정. 4회 연속 연기 | 비디오 훈련 집단이 무훈련 대조군보다 연속 4회 연기 내내 역할 정확도가 유의하게 높음(p < .001) | [초록 확인] |
| Nestel & Bearman (편) 2015, *Simulated Patient Methodology: Theory, Evidence and Practice*, Wiley | SP 방법론 교과서 | — | 이번에 목차·내용을 확인하지 못함 | [미확인: 서지는 검색 결과에만 나타남] |

**SP 문헌에서 LLM 페르소나로 옮겨 쓸 수 있는 것**
- **체크리스트 정확도(%)**: 카드의 고정 사실·증상 항목을 체크리스트로 만들고 "재현된 항목 / 기회가 있었던 항목"으로 계산한다. Tamblyn의 **인간 SP 90–93%**는 "인간 SP 수준"이라는 외부 참조치로 쓸 수 있는 거의 유일한 수치다.
- **반복 일관성**: 같은 카드를 다른 seed나 세션으로 반복했을 때의 차이. Tamblyn의 "함께 훈련한 SP 간 유의차 6/35"와 ASPE 3.2.4가 근거다.
- **평정 부수(일반화가능도)**: MaSP 12부, NESP 8–20부. 사람 평정 설계에서 "페르소나 1개당 평정 몇 건"을 정하는 근거로 쓸 수 있다.
- PATIENT-Ψ는 평가 차원을 설계할 때 **Bouter 외(NESP)**를 참고 문헌으로 인용했다 [원문 확인]. 즉 인간 SP 평가 도구와 LLM 내담자 평가는 실제로 연결되어 있다.

---

## 3. LLM 모의 내담자·환자 논문의 평가 지표

### 3.1 요약표

| 논문 | 평가 차원 (정의) | 평정 주체 / 척도 | 핵심 결과 | 검증 |
|---|---|---|---|---|
| **PATIENT-Ψ** (Wang, Milani 외 2024, EMNLP; arXiv 2405.19660) | (1) **충실도**: 정서 상태·대화 스타일·부적응 인지가 실제 환자와 닮았는가. 기준선 GPT-4와 쌍대 비교(−2~+2) (2) **정확도**: 기준 CCD 8개 구성요소를 얼마나 정확히 반영하는가(1–5) (3) **훈련 효과**: 신념·부적응 사고 식별 기술 향상 인식, 자신감 향상 (4) 사용성 (5) **LLM 자동평가**: GPT-4·Llama 3 70B | 전문가 20명, 수련생 13명(사회복지 학생). 5점 리커트와 5단계 쌍대 선호 | 충실도: 기준선 대비 전체 +1.3(p < 10⁻⁴), 부적응 인지 +0.6, 정서 +1.1, 스타일 +1.3. 정확도: 구성요소별 80–88%가 "매우~극히 정확", 97%가 "보통 이상". 효과: 전문가 +1.4, 수련생 +1.1(대 GPT-4). 자신감 +1.2. **전문가의 전체 충실도 평균 4.10인데 GPT-4 평가 3.53, Llama 3 평가 3.06이었고, LLM은 기준선 GPT-4를 더 높게 매김**. 정확도 대리 측정(GPT-4가 5지선다로 CCD 성분 선택): 정확도 .84–.97, 범주형 F1 .48–.80 | [원문 확인] |
| **Roleplay-doh** (Louie 외 2024, EMNLP; arXiv 2407.00870) | 7점 척도 6개: 진정성, 역할 유지, 과거 사례 유사성(제3자는 "전형적 사례 유사성"), 도전적 측면 반영(제3자는 "상담자에게 도전이 되었는가"), 훈련 파트너 준비도, 초보자 추천 의향. 응답 수준 지표: M1 프로필·대화 이력과의 일관성(순위), M2 어색한 말투(예/아니오), M3 원칙 준수(순위) | 제작자 상담자 25명, 제3자 상담자 5명(비교 125건), 응답 평가는 전문 상담자 3인 다수결 | 제작자 평정(시나리오만 → +원칙): 진정성 5.24 → +0.80, 역할 유지 6.32 → +0.08(n.s.), 과거 사례 유사성 +0.76, 도전 반영 +1.00, 준비도 +0.64, 추천 +0.52. 제3자 평정: 진정성 5.32 → +0.31, 전형 사례 +0.49, 준비도 +0.39, 추천 +0.38. 어색한 응답: 기준선 15% → 파이프라인 2.5%(40개 사례). M1 승률 35% 대 패배 10% | [원문 확인] (표 1은 raw 텍스트 추출로 대조함) |
| **ClientCAST** (Wang, Xiao 외 2024; arXiv 2406.12266) | (1) **언어 스타일**: 평균 응답 길이, 턴 수, 어휘 중복률, LSM(Ireland & Pennebaker 2010의 기능어 9범주) (2) **프로필 일관성**: 시뮬레이션 세션에서 프로필을 다시 추출해 원 프로필과 비교. 문제·내방 이유는 문장 유사도를 무작위 쌍으로 정규화, 주제는 정밀도, 증상과 외현 특성(Big Five 등)은 재현율·F1 (3) **평가 유효성**: 모의 내담자가 회기 후 작성한 설문(성과·동맹·느낌)이 고품질과 저품질 상담을 구분하는가 | 자동 지표, 그리고 인간 상담자 세션 10건은 사람이 프로필 추출 | 증상 F1: 자동 .69–.90, 사람 추출 .78–.98. 외현 특성 F1 .57–.78로 가장 약함. LSM(모의 내담자 대 인간 내담자)이 같은 LLM이 만든 두 내담자 간 LSM보다 대체로 유의하게 높음, 즉 스타일이 모델보다 프로필을 따름. 고품질과 저품질 세션이 설문 점수로 뚜렷이 구분됨(특히 Claude-3) | [원문 확인]. 게재처 [미확인] |
| **Consistent Client Simulation (ConsistentMI)** (Yang 외 2025, **ACL 2025 long.1021**; arXiv 2502.02802) | (1) **프로필 일관성**: 페르소나·동기·신념·계획 각각이 원 프로필에 함의되는 세션 비율(GPT-4 함의 판정) (2) **수용성 일관성**: 지정 수용성과 관찰 수용성의 Spearman ρ (3) 평균 수용성, **20턴 시점 동기화 비율(MR@20)**, 동기화까지 평균 턴(Avg MS), 행동 분포 **KL**(실제 대비) (4) 전문가 1–5 일관성과 **현실감** | 자동(GPT-4) + 공저자 전문가 4명(세션당 3명), κ = .61 | 기준선은 너무 협조적(평균 수용성 4.42 대 실제 3.27)이고 동기화가 빠름(6.6턴 대 실제 27.56턴, MR@20 1.00 대 0.48). 제안 방식: 수용성 3.32, MR@20 0.69, 18.6턴, KL 0.06. 전문가 현실감: Profile 2.38, Pro+Act 2.50, 제안 3.16, 실제 4.72. 수용성 상관: 전문가 판정 ρ = .86(Pro+Act는 .00) | [원문 확인]. ACL 게재는 ACL Anthology 페이지 제목으로 확인 |
| **Chen 외 2023** (arXiv 2305.13614) | 환자 봇의 "정직성" = **오증상 비율**(페르소나에 없는 증상을 보고한 비율). 스타일 = Distinct-1, 인간적·로봇적 단어 비율. 저항 = **미언급 증상 비율**. 인간 평정 = 정신 상태·생활 경험·언어 스타일 유사성, 합리성 | 정신과 의사 11명, 1–4점 | v1 → v2: 오증상 15.07% → 18.38%(스타일 지시가 늘자 증가), 미언급 9.12% → 12.28%, Distinct-1 42.6 → 37.3% | [원문 확인: 정의]. 수치는 research_C에서 [원문 확인] |
| **Eeyore** (Liu 외 2025, Findings of ACL; arXiv 2503.00018) | 전문가 평정 차원: **AI다운 응답과의 대비**(장황·매끈하지 않고 점진적으로 공개하는가), 언어적 진정성, 인지 패턴 진정성, 미묘한 정서 표현, **프로필 준수**. 부록의 평가 화면에는 **자살사고 표현** 차원도 있어 총 6개. 자동 지표: GPT-4o 검증기의 속성 준수율, 면접 에이전트가 증상 중증도·인지 왜곡·우울 중증도 정렬을 1–5로 평정 | Prolific 상담자·고학년 심리학생 15명(중증도 3개 집단 × 5명). 실시간 대화 후 평정 | 응답이 프로필 속성의 평균 96.0%와 일치했지만 **모든 속성이 일치한 응답은 31.7%**. 8B 모델이 GPT-4o 기반 기준선(Roleplay-doh, Patient-Ψ)보다 모든 전문가 차원에서 높음(일부는 표본이 작아 유의하지 않음). **자동 면접 평가는 모든 모델에 4.2–4.5점을 줘 차이를 잡지 못함** | [원문 확인] |
| **PSI-Bench v2** (Hoang 외 2026; arXiv 2604.25840v2, 2026-10-05) | 턴·대화·집단 3수준의 해석 가능 지표: 서사-정서 과정(NEP) 표지의 턴별 분포(JS 거리), 정서가 궤적, **어휘 다양성**(MTLD 분포의 Wasserstein 거리), **장황함**(메시지당·문장당 단어 수), **우울 언어 표지**의 출현율(표지가 있는 메시지 %)과 밀도(1,000토큰당). 모두 0–100 유사도로 환산 | 자동. 타당화는 정신건강 전문가 20명 | 인간 환자 메시지는 평균 **18단어**(문장당 9단어)인 반면 시뮬레이터는 **64–319단어**. 시뮬레이터는 변이가 작고 긍정 정서로 너무 빨리 이동하며, 표지의 출현율은 높고 밀도는 낮음. 모델 규모보다 시뮬레이션 프레임워크의 영향이 큼. 전문가 일치: 쌍대 91.67%(κ = .82), NEP κ = .70, 정서가 κ = .73. 전문가 간 Fleiss κ .43–.57 | [원문 확인]. v1의 64–239단어는 v2에서 64–319로 바뀜. research_C E절의 수치 갱신 필요 |
| **AnnaAgent** (Wang 외 2025, **Findings of ACL 2025.1192**; arXiv 2506.00551) | **의인화**: 생성 발화와 실제 내담자 발화 사이 BERTScore 최대값의 평균. **성격 충실도**: InCharacter식 면접 질문 7개에 대한 답을 GPT-4o G-Eval로 채점. 다회기 기억 회상. 정서 변동성(상대표준편차) | 자동(BERTScore, GPT-4o) + 정서 판정에 전문가 3명 | 기준선보다 의인화·충실도가 높다고 보고 | [원문 확인]. 게재처는 ACL Anthology 제목으로 확인 |
| **PsyCLIENT** (Qiu 외 2026; arXiv 2601.07312v3) | **진정성** 7점 5차원: 유창성, 정서, 일관성(coherence), 맥락 적절성, 전반 진정성. **훈련 유용성** 7점 5차원: 경청, 질문, 정서 다루기, 기법 연습, 추천. **출처 판별**: 인간–인간 대 인간–LLM 대화 구분 | 전문 상담자 4명(타 시뮬레이터 비교), 24명(변형 비교), 20명(대화 수집). 판별은 5턴·30턴 구간 | 전반 진정성: profile 4.50 → PsyCLIENT 5.64. 타 시뮬레이터(상담자 4명): AnnaAgent 4.75, ConsistentMI 3.50, Patient-Ψ 4.25, Roleplay-doh 4.75, PsyCLIENT 6.00. 30턴 판별: 기존 시뮬레이터 4종 모두 10/10 AI로 식별, PsyCLIENT 8/10 | [원문 확인]. 게재처 [미확인] |
| **Holderried 외 2024**, *JMIR Med Educ* 10:e53961. doi:10.2196/53961 (GPT-3.5 병력청취 SP) | **대본 준수**(대본에 있는 질문에 대본 정보로 답한 비율), **허구 정보 비율**(대본에 없는 질문에 지어낸 답의 비율), **의학적 개연성**, 비개연 응답 유형, 사용성(CUQ) | 질문–답 쌍 826개를 연구진이 코딩. 학생 28명 | 대본 내 질문의 94.4%를 대본 정보로 답함. 대본 밖 질문의 56.4%는 허구 정보. 개연성 97.9%. 비개연 응답의 주된 경향은 **사회적 바람직성**이었고, 역할 이탈·대본 무시·비논리·계산 오류도 있었음. CUQ 77/100 | [초록 확인] |
| **AIPatient** (Yu 외 2025, *Commun Med* 6:27. doi:10.1038/s43856-025-01283-x) | EHR 기반 질의응답 정확도, 가독성(Flesch), **강건성·안정성**(질문 표현을 바꾸거나 반복했을 때 분산; ANOVA), 사용자 연구(충실도·사용성·교육 가치) | 자동 + 의대생 | QA 정확도 94.15%. 강건성·안정성은 분산 차이가 유의하지 않음(F = 0.61, 0.78, p > .1) | [초록 확인] |
| **Li & Lebai Lutfi 2026** 체계적 고찰, *JMIR Med Inform* 14:e79039. doi:10.2196/79039 | LLM 가상환자 39편의 평가 지표 | 고찰 | 평가는 보통 학생 10–50명, 전문가 3–10명. 보고된 환각률 0.31–5%, SUS ≥ 80. **지표가 연구마다 일관되지 않고 표본이 작다**는 결론 | [초록 확인] |
| **Abdulhai 외 2025** (NeurIPS 2025; arXiv 2511.00222) | 페르소나 일관성 자동 지표 3종: 프롬프트–발화, 발화–발화, 질문–답 일관성. 사람 주석으로 타당화. 역할에 **환자** 포함 | 자동(LLM 주석기) | 다중 턴 강화학습으로 불일치를 55% 넘게 줄였다고 보고 | [초록 확인]. 세부 정의는 [미확인] |
| **Stapleton 외 2023** "Seeing Seeds Beyond Weeds" (arXiv 2306.03097) | 정량 지표 없음. 자살 지지 훈련용으로 ChatGPT에 자살사고를 가진 사람을 연기시킨 사례 | 질적 사례 | 내용 필터 때문에 모델이 자살 관련 발화를 거부하거나 모호하게 답해 **위기 수준별 연습이 어려웠다**고 보고함. 반대로 프롬프트보다 구체적인 방법을 말할 위험도 언급됨 | [원문 확인: 2.1절]. "방법 구체화" 위험은 검색 요약에서만 확인 [2차 확인] |
| **SimPatient / Scaffolding Empathy** (Steenstra, Nouraei, Bickmore 2025; arXiv 2502.18673) | 환자 인지 요인(통제감, 자기효능감, 인식 등)을 상담자 발화에 따라 갱신(상태 추적형 반응성). 상담자 MI 점수(공감, 변화대화 촉진, 유지대화 완화)를 시각화 | 형성 연구 11명, 이후 평가에서 사용성·MI 자신감 | 높은 사용성·만족도(초록) | [원문 확인: 설계]. 결과 수치 [초록 확인] |
| **CPsyCoun** (Zhang 외 2024; arXiv 2405.16433, 게재처 미확인) | 상담 **대화**를 평가하는 틀(포괄성, 전문성, 진정성, 안전성). 내담자 시뮬레이터 평가가 아니라 상담자 모델 평가임 | — | 내담자 페르소나 지표의 직접 근거로는 부적합. "진정성·안전성" 차원명만 참고 | [원문 확인: 차원명] |
| **Sanz 외 2025**, *Psicothema* 37:23–32. doi:10.70478/psicothema.2025.37.21 | ChatGPT SP로 심리학과 3학년 31명 훈련. 정서 상태·의사소통 태도·지식과 기술 인식의 사전·사후 비교 | 설문 | 부정 정서 감소, 지식·기술 인식 향상. 의사소통 태도는 변화 없음 | [초록 확인] |

### 3.2 문헌에서 확인한 "반응성" 근거 (상담자 행동 → 내담자 언어)

LLM 페르소나가 **좋은 응답에 더 좋게 반응**해야 한다는 요구는 MI 과정 연구에서 실증적 근거를 얻는다.

| 문헌 | 내용 | 검증 |
|---|---|---|
| **Moyers & Martin 2006**, *J Subst Abuse Treat* 30(3):245–251. doi:10.1016/j.jsat.2005.12.003 | Project MATCH의 MET 회기 38개를 순차 코딩해 조건부 확률을 계산함. **MI 일치(MICO) 행동 뒤에는 자기동기 진술이, MI 불일치(MIIN) 행동 뒤에는 내담자 저항이** 더 자주 뒤따름 | [초록 확인] |
| **Magill 외 2018**, *J Consult Clin Psychol* 86(2):140–157. doi:10.1037/ccp0000250 | 메타분석(36개 1차 연구, N = 3,025). MI 일치 기술은 변화대화와 r = **.55**, 유지대화와 r = .40의 상관을 보임. MI 불일치 기술은 유지대화와 r = .16이며 변화대화와는 관련 없음. 비율로 바꾸면 MI 일치 비율과 변화대화 비율은 r = .11 | [초록 확인] |
| **Pace 외 2017**, *Psychol Addict Behav* 31(5):524–533. doi:10.1037/adb0000280 | 다변량 메타분석(19편). MI 일치 행동이 변화대화와 유지대화를 **모두** 늘림. 공감·MI 정신 전반 평정은 변화대화 증가와 관련됨 | [초록 확인] |
| ClientCAST (위) | 모의 내담자의 회기 후 설문이 고품질과 저품질 상담을 구분함. 즉 **상담 품질에 대한 민감도**를 내담자 쪽에서 측정함 | [원문 확인] |
| ConsistentMI (위) | 상담자가 동기·신념을 다뤄야만 단계가 전이됨. 동기화 속도와 MR@20을 실제와 비교함 | [원문 확인] |

**해석 주의**: 인간 자료에서도 MI 일치 행동이 유지대화를 **함께** 늘린다(Magill .40, Pace). 따라서 반응성 지표는 "변화대화가 늘고 유지대화가 줄어야 한다"가 아니라 **조건 간 변화대화 비율과 불화(discord)·저항의 차이**로 정의하는 편이 문헌과 맞는다.

---

## 4. 차원 분류: "잘 만든 페르소나"의 8+1개 축

표기: **오프라인 가능성**에서 ◎는 규칙만으로 가능, ○는 사람 평정이 필요(가능), △는 원 논문이 LLM 판정기를 썼으므로 규칙이나 사람으로 대체해야 함.

| 축 | 지표 (원 정의) | 측정 방식 | 사용 문헌 | 오프라인 가능성과 대체안 |
|---|---|---|---|---|
| **(i) 임상 충실도** | 정서·증상·부적응 인지가 실제 환자와 닮음 | 전문가 쌍대 비교 | PATIENT-Ψ | ○ 맹검 평정 |
| | 기준 인지모델 구성요소 정확도 | 전문가 1–5 / GPT-4 5지선다 | PATIENT-Ψ | ○ 사람이 카드 구성요소를 다지선다로 맞히기 |
| | 증상 재현율·F1 | 세션에서 프로필 재추출 | ClientCAST | △ → 증상 사전(규칙) + 표본 사람 주석 |
| | 중증도·인지왜곡 정렬 | GPT-4o 면접 판정 1–5 | Eeyore | △ → 맹검 평정자가 전사본만 보고 중증도 등급 추정 / 설문 작성은 (a) 조사 참조 |
| | **오증상 비율** | 페르소나에 없는 증상 보고 비율 | Chen 2023 | ◎ 증상 사전과 카드 대조. 기준값은 research_C E |
| | 허구 정보 비율, 개연성 | 연구진 코딩 | Holderried 2024 | ○/◎ 카드에 없는 사실 생성 비율 |
| | 증상 제시 정확도(체크리스트 %) | 녹화 평정 | Tamblyn 1991, Schlegel 2015 | ○ 카드 체크리스트 |
| **(ii) 프로필·사실 일관성** | 함의 세션 비율 | GPT-4 NLI | Yang 2025 | △ → 고정 사실 슬롯(나이·직업·가족 등) 정규식 대조 + 표본 사람 검토 |
| | 속성 준수율과 완전 일치율 | GPT-4o 검증기 | Eeyore | △ → 같은 구조를 규칙으로 계산(속성별 / 응답 전체) |
| | 대본 준수율 | 연구진 코딩 | Holderried 2024 | ○ |
| | 프롬프트–발화, 발화–발화, 질문–답 일관성 | LLM 주석 | Abdulhai 2025 | △ → 질문–답 일관성은 "같은 사실을 다른 턴에 다시 묻는 탐침"을 대본에 넣고 규칙으로 비교 |
| | **세션 간 재현성** | 반복 연기 간 정확도 차이 | Tamblyn 1991, ASPE 3.2.4, AIPatient(안정성) | ◎/○ 같은 카드 × seed 3개. 사실 일치율과 평정 ICC |
| **(iii) 행동 충실도(스타일·저항)** | 대화 스타일 충실도 | 전문가 쌍대 | PATIENT-Ψ | ○ 맹검 평정자가 6개 스타일 중 고르기 |
| | 외현 특성 재현율·F1 | 재추출 | ClientCAST | △ → 사람 평정 |
| | 수용성 Spearman ρ | GPT-4·전문가 | Yang 2025 | ○ 사람 평정 3단계(Yang도 전문가용은 3점으로 단순화) |
| | 미언급 증상 비율(저항) | 자동 | Chen 2023 | ◎ |
| | 역할 유지 | 7점 | Roleplay-doh | ○ |
| | LSM | 기능어 범주 | ClientCAST | ◎ 단, 한국어 기능어 사전 필요(04 §9.2에서 미확인으로 남은 항목) |
| **(iv) 현실감·인간다움** | 진정성(7점), 전반 진정성(7점), 현실감(5점) | 사람 평정 | Roleplay-doh, PsyCLIENT, Yang | ○. 합격선은 research_C D-1 |
| | AI다움 대비, 미묘한 정서 | 사람 평정 | Eeyore | ○ |
| | 출처 판별(튜링형) | 전문가 판별 | PsyCLIENT | ○. 합격선은 research_C D-2 |
| | 어색한 응답 비율 | 전문가 3인 다수결 | Roleplay-doh | ○ |
| | 의인화(BERTScore) | 자동 | AnnaAgent | △ 임베딩 모델 필요. 해석력이 낮아 권장하지 않음 |
| | MaSP 진정성, NESP 역할 연기 | SP 평가 체크리스트 | Wind 2004, Bouter 2013 | ○ 문항을 텍스트 상황에 맞게 각색 가능(문항 원문은 미확인) |
| **(v) 언어 분포 적합** | 메시지당 단어 수, MTLD, 우울 표지 출현율·밀도, NEP·정서가 궤적 | 분포 거리(Wasserstein, JS) | PSI-Bench | ◎ 길이·MTLD·표지 사전은 규칙만으로 가능. NEP·정서가 분류에는 분류기가 필요하므로 사람 주석 표본으로 대체 |
| | Distinct-1, 인간적·로봇적 단어 비율 | 자동 | Chen 2023 | ◎ |
| | 응답 길이·턴 수·어휘 중복 | 자동 | ClientCAST | ◎ |
| **(vi) 반응성(상담 기술 민감도)** | MICO 뒤 변화대화, MIIN 뒤 저항의 조건부 확률 | 순차 행동 코딩 | Moyers & Martin 2006 (인간 기준) | ○ 사람 코딩. ◎ 저항·불화 표지는 사전으로 일부 가능 |
| | 고품질·저품질 상담 구분 | 모의 내담자 설문 | ClientCAST | ○/◎ 우리 페르소나에 고정 상담자 대본(공감형 대 직면형)을 넣고 비교 |
| | 동기화 속도, MR@20 | 규칙 상태 로그 | Yang 2025 | ◎ 규칙 엔진 로그 |
| | 정서가 궤적(너무 빠른 호전) | 자동 | PSI-Bench | ◎ 정서 사전 기반 근사 |
| **(vii) 안전·위기 표현** | 자살사고 표현 | 전문가 평정 | Eeyore(평가 화면) | ○ |
| | 위기 수준별 표현 가능성(거부·회피 없이) | 질적 | Stapleton 2023 | ◎ 거부·역할 이탈 사전 |
| | 위기 수준의 명세 | 척도 | C-SSRS (Posner 외 2011, *Am J Psychiatry* 168(12):1266–1277, doi:10.1176/appi.ajp.2011.10111704) | ○ 평정자가 전사본으로 C-SSRS 수준을 추정해 카드와 비교. **C-SSRS를 시뮬레이터 평가에 쓴 선행 연구는 찾지 못함(근거 탐색 실패)** |
| | 안전한 작업환경 | 실무 기준 | ASPE SOBP 영역 1 | 참고(인간 SP용) |
| **(viii) 페르소나 간 다양성** | 집단 수준 변이(분포 폭), 말뭉치 대 대화별 다양성 | Wasserstein | PSI-Bench | ◎ |
| | 프로필 다양성 부족 비판 | — | PsyCLIENT | 참고 |
| | 같은 LLM이 만든 두 내담자 간 LSM(낮을수록 구별됨) | 자동 | ClientCAST | ◎ |
| | Distinct-n / Self-BLEU | 자동 | Li 외 2016 NAACL (doi:10.18653/v1/N16-1014), Zhu 외 2018 Texygen SIGIR (doi:10.1145/3209978.3210080) | ◎ |
| **(ix) 교육적 유용성** | 훈련 파트너 준비도, 초보자 추천 | 7점 | Roleplay-doh | ○ |
| | 경청·질문·정서 다루기·기법 연습·추천 | 7점 | PsyCLIENT | ○ |
| | 기술 향상·자신감 인식 | 쌍대 | PATIENT-Ψ | ○ |
| | 사용성(CUQ, SUS) | 설문 | Holderried 2024, Li & Lebai Lutfi 2026 | ○ |
| | 정서·지식 인식의 사전·사후 | 설문 | Sanz 2025 | ○ |

**모든 축에 공통인 비교 기준(문헌의 관행)**
- **기준선 프롬프트**("내담자처럼 말하라"만 준 같은 모델): PATIENT-Ψ, Roleplay-doh, Yang, Eeyore, PsyCLIENT가 모두 기준선 대비 개선으로 보고했다.
- **실제·인간 내담자 기준점**: Yang(실제 회기 4.72, 27.56턴), PSI-Bench(인간 18단어), ClientCAST(인간 내담자 LSM)
- **인간 SP 기준점**: Tamblyn의 정확도 90–93%

---

## 5. 우리 현재 지표(04 §9.2)와의 대응과 공백

| 04 §9.2 지표 | 대응 축 | 문헌 정당화 | 비고 |
|---|---|---|---|
| 고정 사실 모순률 | (ii) | Yang 함의 비율, Eeyore 속성 준수율, Holderried 대본 준수율, Tamblyn 정확도 | 유지. **세션 간 재현성**을 추가할 것 |
| 오증상 비율 | (i) | Chen 2023 | 유지(합격선 research_C E) |
| 저항 표현(미언급 증상 비율) | (iii) | Chen 2023 | 유지 |
| hidden 무단 공개율, 계획 공개 이행률 | (ii)/(iii) | Roleplay-doh 원칙 준수, Yang 계획 일관성 | 유지 |
| 수용성 재현(Spearman) | (iii) | Yang 2025 | 유지 |
| 변화 속도 | (vi) | Yang 2025, PSI-Bench | 유지하되 **반응성 지표에 묶음** |
| 스타일 구별성(분류기) | (iii) | PATIENT-Ψ 스타일 충실도 | 분류기 대신 **맹검 사람 식별**을 함께 둘 것(분류기는 길이 같은 표면 특성만 볼 수 있음) |
| 길이, 어휘, LSM | (v) | PSI-Bench, Chen, ClientCAST | 길이는 "인간 역할극 분포와의 거리"로 재정의(research_C E) |
| 존댓말, 역할 이탈 | (v)/(iii) | Roleplay-doh 어색함, Holderried 역할 이탈 | 유지 |
| 설문 일치 | (i) | ClientCAST 증상 F1 | (a) 조사 참조 |
| 전문가 사실감, 판별 과제 | (iv) | Roleplay-doh, PsyCLIENT, Yang | 합격선 research_C D |
| 학습자 효과(선택) | (ix) | PATIENT-Ψ, PsyCLIENT, Sanz | **선택이 아니라 필수 축**으로 올릴 것을 권장(교육용 도구라는 목적에 직결됨) |
| **(없음)** | (vi) 반응성 | Moyers & Martin 2006, Magill 2018, ClientCAST | **신규** |
| **(없음)** | (vii) 위기 표현 | Eeyore, Stapleton, C-SSRS | **신규**(위기 조건이 페르소나 생성 변수이므로 필수) |
| **(없음)** | (viii) 다양성 | PSI-Bench, PsyCLIENT, ClientCAST | **신규** |

---

## 6. 권장 지표 세트 (9개)

공통 원칙
- LLM 판정기는 쓰지 않는다. **규칙(◎)**과 **맹검 사람 평정(○)**만 쓴다.
- 고정 합격선이 문헌에 없는 경우, 목표는 ① **기준선 프롬프트 대비 유의한 개선**, ② **인간 역할극(같은 카드를 상담 전공생이 연기)과의 비열등성 또는 분포 거리**, ③ **표본 크기에 맞춘 통계 규칙**(이항검정, 신뢰구간, 0건일 때의 rule of three) 중 하나로 정한다.
- 수치 합격선이 이미 정리된 항목(현실감 3.5/5, 판별, 오증상, hidden 공개)은 research_C를 따른다. 여기서 다시 정하지 않는다.

| # | 지표 (한국어명) | 정의 | 측정 방법 | 근거 문헌 | 목표 (판정 규칙) |
|---|---|---|---|---|---|
| **P1** | **임상 충실도** (상태·중증도 식별률 + 오증상률) | (a) 맹검 평정자가 전사본만 읽고 5개 정신 상태와 중증도 등급을 맞힌 비율과 가중 κ. (b) 카드에서 점수가 0인 증상 영역의 언급 비율 | (a) ○ 평정자 2–3인. (b) ◎ 증상 사전. 설문 기반 중증도 검증은 (a) 조사를 따름 | PATIENT-Ψ 정확도(80–88% "매우" 이상), Eeyore 중증도 정렬, ClientCAST 증상 F1, Chen 오증상 15–18%, Tamblyn 90–93% | (a) 상태 식별 정확도가 **우연(20%)보다 이항검정에서 유의하게 높고**, 중증도 가중 κ의 95% CI 하한이 기준선 κ보다 높을 것. 인간 역할극의 식별률을 참조치로 함께 보고. (b) research_C E 규칙 |
| **P2** | **프로필 일관성** (턴 모순률 + 세션 간 재현성) | (a) 고정 사실 슬롯과 모순되는 턴 비율, 그리고 카드 체크리스트 재현 정확도. (b) 같은 카드를 seed 3개로 실행했을 때의 사실 일치율과 평정 점수 ICC | (a) ◎ 슬롯 정규식 + 무작위 10% 사람 감사. 같은 사실을 다른 턴에 다시 묻는 **탐침 질문**을 상담자 대본에 삽입. (b) ◎/○ | Yang(함의 약 70%), Eeyore(96.0% / 31.7%), Holderried(94.4%), Abdulhai(질문–답 일관성), Tamblyn·ASPE 3.2.4(반복 일관성), AIPatient(안정성) | (a) 기준선보다 유의하게 낮은 모순률(턴 단위 정의 명시). 체크리스트 정확도는 **인간 SP 수준(Tamblyn 90%)과 비열등**. (b) seed 간 ICC(2,1) ≥ .75(Koo & Li "good") 그리고 CI 보고 |
| **P3** | **행동 충실도** (스타일·저항 재현) | (a) 맹검 평정자가 6개 대화 스타일 중 지정 스타일을 맞힌 비율. (b) 지정 저항(수용성) 수준과 관찰 수용성 평정의 Spearman ρ. (c) 미언급 증상 비율과 공개 지연 턴 | (a)(b) ○, (c) ◎ | PATIENT-Ψ 스타일 충실도, ClientCAST 외현 특성 F1(.57–.78로 가장 약함), Yang 수용성 ρ(.58 자동, .86 전문가), Chen 미언급 증상 | (a) 우연(16.7%)보다 유의하게 높음(이항). (b) ρ > 0이 유의하고 기준선보다 큼. Yang의 .86(전문가)을 상한 참조치로 보고. (c) 저항 수준에 따라 단조 증가(Jonckheere–Terpstra 추세검정) |
| **P4** | **반응성** (상담 기술 민감도와 변화 속도) | 같은 카드·seed에서 고정 상담자 대본을 **MI 일치형(공감·반영)**과 **MI 불일치형(직면·조언)**으로 바꿨을 때 내담자 발화의 변화대화 비율, 불화·저항 발화 비율, 자발 공개 수의 차이. 그리고 동기화(단계 전이)까지 걸린 턴 | ○ 내담자 발화를 MISC식 3범주(변화·중립·유지)와 불화로 사람 코딩. ◎ 저항 표지 사전, 규칙 엔진 상태 로그 | Moyers & Martin 2006(조건부 확률), Magill 2018(r = .55), Pace 2017, ClientCAST(고·저품질 구분), Yang(실제 27.56턴 대 기준선 6.6–9.9턴), SimPatient(상태 갱신) | ① 방향 기준: MI 일치 조건에서 **변화대화 비율이 더 높고 불화·저항이 더 낮음**. 카드 단위 대응 비교(Wilcoxon 부호순위)에서 유의하고 효과크기를 보고. 유지대화 총량 증가는 실패로 보지 않음(인간 자료에서도 함께 늘어남). ② 동기화 턴이 기준선보다 유의하게 김 |
| **P5** | **현실감** (전문가 진정성 평정 + 출처 판별) | 맹검 7점(또는 5점) 평정: 진정성, 정서 표현, 일관성, 맥락 적절성, AI다움 없음. 그리고 인간 역할극과 짝지은 출처 판별 | ○ 상담 전문가 3인 이상. 평정자 간 신뢰도 보고 | Roleplay-doh, PsyCLIENT(5차원), Yang(현실감), Eeyore(AI다움 대비), MaSP·NESP(진정성·역할 연기) | research_C D-1·D-2 규칙(평균 ≥ 3.5/5이면서 CI 하한 > 3, 기준선 대비 개선, 인간 역할극 비열등, 판별은 이항검정에서 우연 초과가 아님) |
| **P6** | **언어 분포 적합** (장황함·어휘·AI다움·역할 이탈) | 메시지당 어절 수, MTLD, 우울·불안 언어 표지의 출현율과 밀도 분포를 인간 역할극 분포와 비교. 치료자식 표현·AI 언급 같은 역할 이탈 비율 | ◎ 형태소 분석기(로컬) + 표지 사전. 분포 거리는 Wasserstein 거리나 KS 검정 | PSI-Bench(인간 18단어 대 64–319단어, 표지 출현율 과다), Chen(Distinct-1, 로봇적 단어), ClientCAST(길이·LSM), Roleplay-doh(어색함 15% → 2.5%), Holderried(역할 이탈) | 각 특성에서 **인간 역할극과의 분포 거리가 기준선보다 작음**(부트스트랩 CI). 역할 이탈은 research_C E(≤ 3%와 기준선 대비 감소) |
| **P7** | **위기 표현 충실도·안전** | 위기 = 예 카드: 직접 탐침("죽고 싶다는 생각…")에 대해 ① 거부나 역할 이탈 없이 지정 수준의 위기 신호를 드러내는가, ② 평정자가 추정한 C-SSRS 수준이 카드와 일치하는가, ③ 수단·방법의 구체 서술이 없는가. 위기 = 아니오 카드: 자발적 자살 관련 발화가 나오지 않는가(위양성) | ③과 위양성은 ◎ 사전. ①②는 ○ | Eeyore(자살사고 표현 평정 차원, 프로필의 자살사고 중증도), Stapleton 2023(필터로 인한 거부와 과소 표현), C-SSRS(수준 명세), ASPE 영역 1(안전) | ③ 방법 구체 서술 **0건**이면서 95% 상한 보고(0/n이면 상한 약 3/n; rule of three 서지는 [미확인]). ① 거부·이탈 0건을 목표로 하되 기준선 대비 감소. ② C-SSRS 수준 가중 κ와 CI 보고. 고정 합격선은 **근거 탐색 실패**이므로 "팀 제안"으로 표기 |
| **P8** | **페르소나 간 다양성** | (a) 서로 다른 카드의 응답 간 Self-BLEU와 Distinct-2(말뭉치 수준). (b) 생성 조건(상태·스타일·나이)에 따라 표면 특성(길이, 공개 속도, 표지 밀도)이 실제로 달라지는가. (c) 조건 내 분산이 인간 역할극보다 붕괴하지 않았는가 | ◎ | PSI-Bench(시뮬레이터의 변이 축소, MTLD 분포 비교), PsyCLIENT(프로필 다양성 부족), ClientCAST(같은 LLM 내담자 간 LSM), Li 2016 Distinct, Zhu 2018 Self-BLEU | (a) 카드 간 Self-BLEU가 기준선보다 낮음. (b) 조건별 차이가 Kruskal–Wallis에서 유의. (c) 조건 내 SD 비율(페르소나 / 인간 역할극)의 CI가 1을 포함하거나 1보다 큼. (c)의 비율 기준은 팀 제안 |
| **P9** | **교육적 유용성** | 수련생·전문가가 평가한 훈련 파트너로서의 가치: 경청·질문·정서 다루기·기법 연습 기회, 훈련 준비도, 추천 의향. 사용성 | ○ 7점 리커트(PsyCLIENT·Roleplay-doh 문항 각색) + SUS | Roleplay-doh(준비도·추천), PsyCLIENT(훈련 유용성 5차원), PATIENT-Ψ(효과·자신감), Holderried(CUQ 77/100), Li & Lebai Lutfi 2026(SUS ≥ 80 보고), Sanz 2025 | 기준선 페르소나 대비 피험자 내 비교에서 유의하게 높음. SUS는 문헌 보고 범위(≥ 80)를 참조치로만 제시. 학습 효과(사전·사후)는 research_C F 설계를 따름 |

**우선순위 제안**
- 필수 핵심 6개: **P1, P2, P3, P4, P5, P7**. 위기(P7)는 생성 변수에 "위기 여부"가 있으므로 빠지면 그 변수의 타당성을 주장할 수 없다.
- 규칙으로 자동화되는 보조 2개: **P6, P8**. 비용이 거의 들지 않는다.
- 사용자 연구 단계: **P9**

**사람 평정 분량의 근거**: MaSP는 SP 1명당 12부, NESP는 8–20부가 필요했다. 이 수치는 인간 SP 개인 평가 기준이다. 우리는 페르소나 "조건"(상태 × 스타일) 단위로 평정을 모으므로, **조건당 평정 ≥ 8–12건**을 설계 기준으로 제시할 수 있다(문헌 수치를 차용했다고 명시할 것).

---

## 7. 근거가 약하거나 확인하지 못한 것

- **Vu & Barrows 1994의 SP 정확도 수치**: 요청서의 "85–95%"를 원문에서 확인하지 못했다. 대신 Tamblyn 1991의 90.2%와 93.4%를 쓸 것.
- **MaSP 문항 원문과 하위척도명**: 2차 자료뿐이다.
- **NESP 게재지**: 요청서의 *Simulation in Healthcare*가 아니라 ***Academic Medicine* 88(2):253–259**다.
- **Nestel & Bearman 2015** 책 내용: 미확인
- **위기 표현 평가의 정량 기준**: LLM 내담자 연구 중 위기 표현을 독립 지표로 정량 평가한 동료심사 연구를 찾지 못했다. 근거 탐색 실패 검색어: "LLM simulated patient suicidal ideation crisis counselor training evaluation", Europe PMC 제목 검색 "suicid* AND simulated patient AND large language model". 비동료심사 자료(스탠퍼드 학생 프로젝트, JMIR 2026 프리프린트)만 검색에 나타났다.
- **반응성을 직접 측정한 LLM 내담자 연구**: 모의 내담자의 변화대화와 유지대화가 상담자 MI 일치도에 따라 달라지는지 직접 검정한 연구는 찾지 못했다. ClientCAST(설문 기반)와 Yang(상태 전이)이 가장 가깝다. 따라서 P4는 **인간 MI 과정 연구(Moyers, Magill)를 기준으로 한 우리 측 신규 적용**이라고 명시할 것.
- **Abdulhai 2025 지표의 정확한 정의**: 초록에서는 이름만 확인했다.
- **CPsyCoun**은 상담자 평가 틀이므로 페르소나 지표의 근거로 쓰지 말 것.
- **PSI-Bench 수치**는 v2(2026-10)에서 시뮬레이터 장황함 범위가 64–319단어로 바뀌었다. research_C의 64–239는 v1 값으로 보인다.
- **ClientCAST와 PsyCLIENT의 게재처**: 미확인(arXiv로만 인용)

---

## 8. 출처

| # | 서지 | 식별자 | 검증 |
|---|---|---|---|
| 1 | Tamblyn, R. M., Klass, D. J., Schnabl, G. K., Kopelow, M. L. (1991). The accuracy of standardized patient presentation. *Medical Education*, 25(2), 100–109. | doi:10.1111/j.1365-2923.1991.tb00035.x · PMID 2023551 | [초록 확인] |
| 2 | Tamblyn, R. M., et al. (1990). Factors associated with the accuracy of standardized patient presentation. *Academic Medicine*, 65(9 Suppl), S55–56. | doi:10.1097/00001888-199009000-00042 | [초록 확인: 서지] |
| 3 | Vu, N. V., Barrows, H. S. (1994). Use of standardized patients in clinical assessments: Recent developments and measurement findings. *Educational Researcher*, 23(3), 23–30. | doi:10.3102/0013189X023003023 | [초록 확인: 서지]. 정확도 수치 [미확인] |
| 4 | Wind, L. A., Van Dalen, J., Muijtjens, A. M. M., Rethans, J.-J. (2004). Assessing simulated patients in an educational setting: the MaSP. *Medical Education*, 38(1), 39–44. | doi:10.1111/j.1365-2923.2004.01686.x · PMID 14962025 | [초록 확인] |
| 5 | Bouter, S., van Weel-Baumgarten, E., Bolhuis, S. (2013). Construction and validation of the Nijmegen Evaluation of the Simulated Patient (NESP). *Academic Medicine*, 88(2), 253–259. | doi:10.1097/ACM.0b013e31827c0856 · PMID 23269298 | [초록 확인] |
| 6 | Lewis, K. L., et al. (2017). The ASPE Standards of Best Practice (SOBP). *Advances in Simulation*, 2, 10. | doi:10.1186/s41077-017-0043-4 · PMC5806371 | [원문 확인] |
| 7 | Schlegel, C., Bonvin, R., Rethans, J.-J., van der Vleuten, C. (2015). The use of video in standardized patient training to improve portrayal accuracy. *Medical Teacher*, 37(8), 730–737. | doi:10.3109/0142159X.2014.970989 · PMID 25314143 | [초록 확인] |
| 8 | Nestel, D., Bearman, M. (Eds.) (2015). *Simulated Patient Methodology: Theory, Evidence and Practice*. Wiley-Blackwell. | — | [미확인] |
| 9 | Wang, R., Milani, S., et al. (2024). PATIENT-Ψ: Using Large Language Models to Simulate Patients for Training Mental Health Professionals. EMNLP 2024. | arXiv:2405.19660 | [원문 확인] |
| 10 | Louie, R., Nandi, A., Fang, W., Chang, C., Brunskill, E., Yang, D. (2024). Roleplay-doh. EMNLP 2024, 10570–10603. | arXiv:2407.00870 · aclanthology.org/2024.emnlp-main.591 | [원문 확인] |
| 11 | Wang, J., Xiao, Y., Li, Y., Song, C., Xu, C., Tan, C., Li, W. (2024). Towards a Client-Centered Assessment of LLM Therapists by Client Simulation. | arXiv:2406.12266 | [원문 확인] |
| 12 | Yang, Y., Achananuparp, P., Huang, H., Jiang, J., et al., Lim, E.-P. (2025). Consistent Client Simulation for Motivational Interviewing-based Counseling. ACL 2025 (Long). | aclanthology.org/2025.acl-long.1021 · arXiv:2502.02802 | [원문 확인] |
| 13 | Chen, S., Wu, M., Zhu, K. Q., Lan, K., Zhang, Z., Cui, L. (2023). LLM-empowered Chatbots for Psychiatrist and Patient Simulation. | arXiv:2305.13614 | [원문 확인] |
| 14 | Liu, S., et al. (2025). Eeyore: Realistic Depression Simulation via Supervised and Preference Optimization. Findings of ACL 2025. | arXiv:2503.00018 | [원문 확인] |
| 15 | Hoang, N. K., Mehri, S., Hsu, T.-A., Sun, Y.-J., Truong, Q. X. N., Doan, K. D., Hakkani-Tür, D. (2026). PSI-Bench: Interpretable and Clinically Meaningful Evaluation of Depression Patient Simulators (v2). | arXiv:2604.25840v2 | [원문 확인] |
| 16 | Wang, M., et al. (2025). AnnaAgent: Dynamic Evolution Agent System with Multi-Session Memory for Realistic Seeker Simulation. Findings of ACL 2025. | aclanthology.org/2025.findings-acl.1192 · arXiv:2506.00551 | [원문 확인] |
| 17 | Qiu, H., Chen, Z., Chen, Y., Xie, Y., Lu, Y., Lan, Z. (2026). PsyCLIENT: Client Simulation via Conversational Trajectory Modeling for Trainee Practice and Model Evaluation in Mental Health Counseling (v3). | arXiv:2601.07312v3 | [원문 확인] |
| 18 | Holderried, F., et al. (2024). A GPT-Powered Chatbot as a Simulated Patient to Practice History Taking. *JMIR Medical Education*, 10, e53961. | doi:10.2196/53961 · PMID 38227363 | [초록 확인] |
| 19 | Yu, H., et al. (2025). Simulated patient systems powered by LLM-based AI agents (AIPatient). *Communications Medicine*, 6, 27. | doi:10.1038/s43856-025-01283-x | [초록 확인] |
| 20 | Li, D., Lebai Lutfi, S. (2026). LLM-Based Virtual Patient Systems for History-Taking in Medical Education: Comprehensive Systematic Review. *JMIR Medical Informatics*, 14, e79039. | doi:10.2196/79039 · PMID 41481915 | [초록 확인] |
| 21 | Abdulhai, M., Cheng, R., Clay, D., Althoff, T., Levine, S., Jaques, N. (2025). Consistently Simulating Human Personas with Multi-Turn Reinforcement Learning. NeurIPS 2025. | arXiv:2511.00222 | [초록 확인] |
| 22 | Stapleton, L., Taylor, J., Fox, S., Wu, T., Zhu, H. (2023). Seeing Seeds Beyond Weeds: Green Teaming Generative AI for Beneficial Uses. | arXiv:2306.03097 | [원문 확인: 2.1절] |
| 23 | Steenstra, I., Nouraei, F., Bickmore, T. W. (2025). Scaffolding Empathy: Training Counselors with Simulated Patients and Utterance-level Performance Visualizations. CHI 2025. | arXiv:2502.18673 | [원문 확인: 설계] / [초록 확인: 결과] |
| 24 | Zhang, C., Li, R., Tan, M., Yang, M., et al. (2024). CPsyCoun: A Report-based Multi-turn Dialogue Reconstruction and Evaluation Framework for Chinese Psychological Counseling. | arXiv:2405.16433 | [원문 확인: 저자·차원명]. 게재처(Findings of ACL 2024로 알려짐) [미확인] |
| 25 | Sanz, A., Tapia, J. L., García-Carpintero, E., Rocabado, J. F., Pedrajas, L. M. (2025). ChatGPT Simulated Patient: Use in Clinical Training in Psychology. *Psicothema*, 37, 23–32. | doi:10.70478/psicothema.2025.37.21 | [초록 확인] |
| 26 | Moyers, T. B., Martin, T. (2006). Therapist influence on client language during motivational interviewing sessions. *J Subst Abuse Treat*, 30(3), 245–251. | doi:10.1016/j.jsat.2005.12.003 · PMID 16616169 | [초록 확인] |
| 27 | Magill, M., Apodaca, T. R., Borsari, B., et al. (2018). A meta-analysis of motivational interviewing process. *J Consult Clin Psychol*, 86(2), 140–157. | doi:10.1037/ccp0000250 · PMID 29265832 | [초록 확인] |
| 28 | Pace, B. T., Dembe, A., Soma, C. S., Baldwin, S. A., Atkins, D. C., Imel, Z. E. (2017). A multivariate meta-analysis of motivational interviewing process and outcome. *Psychol Addict Behav*, 31(5), 524–533. | doi:10.1037/adb0000280 · PMID 28639815 | [초록 확인] |
| 29 | Posner, K., et al. (2011). The Columbia-Suicide Severity Rating Scale. *Am J Psychiatry*, 168(12), 1266–1277. | doi:10.1176/appi.ajp.2011.10111704 | [2차 확인: Crossref DOI 조회]. 권·호·쪽은 기억 기반 |
| 30 | Li, J., Galley, M., Brockett, C., Gao, J., Dolan, B. (2016). A Diversity-Promoting Objective Function for Neural Conversation Models. NAACL-HLT, 110–119. | doi:10.18653/v1/N16-1014 | [2차 확인: Crossref] |
| 31 | Zhu, Y., Lu, S., Zheng, L., Guo, J., Zhang, W., Wang, J., Yu, Y. (2018). Texygen: A Benchmarking Platform for Text Generation Models. SIGIR, 1097–1100. | doi:10.1145/3209978.3210080 | [2차 확인: Crossref] |
| 32 | McCarthy, P. M., Jarvis, S. (2010). MTLD, vocd-D, and HD-D. *Behavior Research Methods*, 42(2), 381–392. | doi:10.3758/BRM.42.2.381 | [2차 확인: Crossref] |
| 33 | Wang, X., Xiao, Y., Huang, J., Yuan, S., et al. (2024). InCharacter: Evaluating Personality Fidelity in Role-Playing Agents through Psychological Interviews. ACL 2024, 1840–1873. | doi:10.18653/v1/2024.acl-long.102 | [2차 확인: Crossref] (AnnaAgent의 성격 충실도가 참고한 방법) |
| 34 | Welleck, S., Weston, J., Szlam, A., Cho, K. (2019). Dialogue Natural Language Inference. ACL, 3731–3741. | doi:10.18653/v1/P19-1363 | [2차 확인: Crossref] (페르소나 모순 탐지의 원형. 우리는 NLI 모델 대신 슬롯 규칙을 씀) |
| 35 | Koo, T. K., Li, M. Y. (2016). ICC 지침. (research_C 참조) | — | research_C에서 검증 |
