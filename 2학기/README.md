# 히어설(Hearsal)

AI 내담자와 대화하며 상담을 연습하는 서비스.

초보 상담자가 로컬 LLM이 연기하는 내담자와 글로 상담을 연습한다. 회기 중에는 IoT 장치가 실시간으로 돕는다.
ESP32 피드백 장치는 위기(빨강)·질문(노랑) 신호를 LED·진동으로 주고, 저항 전등(선택)은 내담자의 저항 정도를 불빛으로 보여 준다. 회기가 끝나면 근거가 붙은 피드백 리포트가 나온다.
11/26: 심박(카메라 rPPG) 기능은 빼기로 했다.
11/26: 난이도 변수 7개, 3~4단계 내담자의 반박·의심·변명·조언 거부, 임상 세부·진단 기준 요약, 의존 수준 음주 내담자(P7), 상담 기법·전후 변화 리포트, 10분 뒤 이어 하기를 넣었다([docs/개선_1126_난이도_임상.md](docs/개선_1126_난이도_임상.md)).
11/26(2차): 문제별 방어 방식(음주 변명·우울 의심·불안 '혹시 몰라서'·청소년 무시)과 무시·딴소리 반응을 넣고, 증상은 신청서에 보이며 감정·생각·사연만 숨기게 나눴다. 신청서 칸을 9개로 늘렸다. 근거: [docs/저항_데이터분석_1126.md](docs/저항_데이터분석_1126.md), DSM-5-TR 쓰임: [docs/DSM5_사용.md](docs/DSM5_사용.md).
11/26(3차): 상담자 역할 AI와 내담자 AI로 전체 회기 5개를 끝까지 돌려, 저항이 내려가며 숨긴 이야기가 나오고 호흡·걱정 적기 같은 기법을 권해 내담자가 해 보는 흐름을 확인했다. 대화록과 찾아 고친 것: [docs/실제회기_검토_1126.md](docs/실제회기_검토_1126.md).
11/26(4차): 마지막 규칙으로 P3·P7을 다시 돌렸다. P3은 저항 53→0, 숨긴 이야기 8/8이다. 숨 쉬기를 같이 하고 오늘 밤 과제로 정했다. P7(4단계 음주)은 73→2, 3/4다. 리포트의 변화 말 세기와 계획 고르기도 고쳤다.
11/26(공유): `히어설_시작.bat` 하나로 켠다. 처음이면 설치까지 하고 AI 내담자(외부 API)로 켠다. API에 연결되지 않으면 켜지 않고, 상담 중 끊기면 그 말을 되돌린다(로컬 모델로 대신하지 않음). 앱 요금 한도는 없앴다. 받은 사람이 바로 쓰게 하려면 `python tools/make_share.py --with-key`로 키를 zip 안 `키.txt`에 넣는다(안내: 먼저_읽기.md 2장). 같은 키를 쓰는 모든 PC의 사용액을 깃허브 비밀 gist 하나에 모아 남은 크레딧을 어림해 화면 위에 보인다(`lab/credit.py`, 설정 `tools/credit_ledger.py`, 어림값).
11/27: 화면의 '저항값'을 **교감도**(= 마음 열림 = 100 − 저항값, 계산은 같음)로 바꿨다. 상담 화면은 왼쪽 채팅, 오른쪽 흰 무대에 큰 내담자 캐릭터(둥근 몸, 내담자마다 다른 눈·눈썹, 여성은 속눈썹, 나이대별 새싹·머리 한 가닥·안경·흰머리와 주름)다. 몸 색은 교감도를 따라 빨강→초록, 표정은 마음 단계를 따른다(`web/js/face.js`). 첫 화면 예시 대화 위와 내담자 카드에도 얼굴이 보이고, 말풍선 옆 프로필 사진도 그 말을 할 때의 얼굴이다. 편지는 넓은 줄 노트에 손글씨 글씨체(Google Fonts 나눔손글씨 펜, 인터넷이 없으면 기본 글씨체)로 보인다. 회기가 끝나면 내담자가 오늘 대화만 근거로 쓴 긴 편지가 리포트 맨 위에 나온다(`ClientGenerator.letter`, 외부 API 한 번 약 0.02달러, 안 되면 짧은 규칙 편지).
12/03: 젯슨 음성 상담을 최적화하고 공유 구성을 정리했다. 연습 모드에서 웹 채팅으로 입력한 턴의 내담자 답변도 젯슨 스피커로 자동 재생된다(`lab/api/dialogue.py`). 젯슨 TTS는 Supertonic 모델을 프로세스 내에 사전 로드하고 문장 단위 스트리밍 재생(`tts_steps: 4`)과 PipeWire+SoX 2단 컴팬딩(`volume: 0.72`)을 적용해 응답 속도와 음질을 개선했다(`iot/jetson/voice.py`, `asr_zipformer.py`, `install_desktop_launcher.sh`, 안내: [docs/젯슨_음성_상담.md](docs/젯슨_음성_상담.md)). Windows 실행 파일은 `설치.bat`과 `히어설_시작.bat` 2개로 단순화했고, IoT 기기 몸체·최신 슬림 커버 3D 모델을 `3d_모델/`에 함께 묶었다.

- **평가(`counsel_eval/`)는 완전 오프라인**이다. 판정은 규칙 코더와 학습형 분류기(scikit-learn)만 한다.
- **로컬 LLM(Ollama, localhost)은 내담자 역할에만** 쓴다(대사, 카드 서술, 설문 응답, 소감). 점수에는 쓰지 않는다.
- 평가 기준은 MITI 4.2.1·WHO/UNICEF EQUIP ENACT v1.0·PFA·C-SSRS·Stanley–Brown 안전 계획·상담 윤리강령을 **참고하여 구성**했다. WHO 인증이 아니다.
- 피드백은 형성 목적이다. 자격 판정이나 수퍼비전을 대신하지 않는다.

## 빠른 시작

**처음 받았으면 [먼저_읽기.md](먼저_읽기.md)부터 본다**(실행, API 키 받는 법, 지금 상태). 파트별로 고칠 파일과 테스트는 [docs/팀_시작가이드.md](docs/팀_시작가이드.md).

Windows: `히어설_시작.bat` 더블클릭(처음이면 `설치.bat` 자동 실행 → Claude API + 채팅·젯슨 음성 연동). 초기 설치·복구만 따로 하려면 `설치.bat`. 테스트는 `.venv\Scripts\python -m pytest -q tests`.

최근 결과와 한계: [docs/결과_1121_밤샘.md](docs/결과_1121_밤샘.md)

직접 실행할 때:

```bash
pip install -r requirements.txt
```

```bash
python -m lab.server --scripted
```

브라우저에서 http://127.0.0.1:8000 을 연다. `--scripted`는 Ollama 없이 미리 정한 대사로 돈다.
실제 내담자 대사를 쓰려면 Ollama에서 `exaone3.5:7.8b`(또는 `2.4b`)를 받아 두고 `--scripted` 없이 실행한다.
프리셋 카드를 다시 만들 때만 `python tools/make_presets.py`를 돌린다(`personas/*.json`을 덮어씀).

## 장치

| 장치 | 실행 |
|---|---|
| ESP32 피드백 장치 | `iot/esp32/feedback_device/feedback_device.ino`를 올리고 처음 켤 때 `LAB-FEEDBACK` Wi-Fi 포털에서 브로커·책상 ID 입력 |
| 저항 전등(선택) | `iot/esp32/state_lamp/state_lamp.ino`(포털 `LAB-LAMP`) 또는 `python -m iot.lamp.virtual_lamp [--neopixel]`. 장치가 없으면 화면에만 표시(`히어설_시작.bat`으로 켬). 자세한 안내: `docs/IoT_안내.md` |
| 젯슨 음성·캐릭터 | `iot/jetson/` (`viewer.py`, `voice.py`, `asr_zipformer.py`, `install_desktop_launcher.sh`). 자세한 안내: `docs/젯슨_음성_상담.md` |
| MQTT 브로커 | `config/desk.yaml`의 `broker.host`. 비밀번호는 환경 변수 `LAB_MQTT_PASSWORD` |

## 검증 도구

| 도구 | 무엇을 | 합격선 |
|---|---|---|
| `python tools/eval_rules.py --verbose` | 골든 문장 70개 규칙 점검(규칙을 만들 때 본 자료라 검증 근거는 아님) | 코드 ≥ .95, 오탐 0 |
| `python tools/validate_coder.py data/gold.csv --write` | 사람 이중 코딩 보유셋과 기계 일치도 → 코드별 표시 등급 A/B/C | κ ≥ .60, 세션 ICC ≥ .75, 위기 태그 재현율 ≥ .90 |
| `python tools/gauge_sim.py` | 회기 유형 5가지의 저항값 곡선(docs/저항값_기준.md) | 15칸 모두 통과 |
| `python tools/persona_eval.py` | AI 내담자 현실성 자동 지표(오증상, 무단 공개, 길이, 존댓말, 역할 이탈) | docs/research/04 §9.2 |
| `python -m counsel_eval.classifier train data/train.csv models/sentence.joblib` | 문장 분류기 학습(글자 n-그램 TF-IDF + 로지스틱 회귀 + 확률 보정) | 홀드아웃 κ, ECE ≤ .05 |
| `python tools/make_rubric_doc.py` | `rules/criteria.yaml` → `docs/평가기준서.md` | — |
| `python -m pytest -q tests` | 단위·통합 시험(서버 전체 흐름 포함) | 모두 통과 |

## 폴더

| 경로 | 내용 |
|---|---|
| `counsel_eval/` | 오프라인 평가: 형태소(segment), 규칙 코더(coder), 분류기(classifier), 지표·ENACT 추정·위기 체크리스트(metrics), 리포트(report), 조사(korean) |
| `rules/` | 평가 기준(criteria), 규칙 패턴(coder_rules), 위기 어휘, 감정어 사전, ENACT 문항 대응 |
| `config/` | 임계값 `constants/`(파트별: common·persona·dialogue·feedback·iot), 책상 설정(desk) |
| `content/` | 설문 영역, 나이대별 주호소, 상태별 표현, 대화 스타일, 대안 예시, 막힐 때 힌트(hints: 방향만, 예문 없음) |
| `personas/` | 내담자 카드. 화면에는 P1·P3·P6·P2·P4 다섯만 보임(`presets_shown`, 난이도는 사용자 단계와 같은 1~4). 나머지는 평가 도구용 |
| `lab/` | 회기 엔진(session), 서버 상태·실행(server), 파트별 API(`api/`: common·persona·dialogue·feedback), 내담자 생성(client), 페르소나 생성·검증(persona), 회기 규칙(rules), MQTT 버스, SQLite |
| `iot/` | ESP32 펌웨어(피드백 장치, 저항 전등), 화면 밖 전등 노드(`lamp/`), 젯슨 캐릭터·음성 클라이언트(`jetson/`) |
| `3d_모델/` | IoT 기기 3D 프린팅 파일(몸체 3MF·STL, 최신 `HDMI_손목커버_슬림` 3MF·STL·조립 안내) |
| `web/` | 수련생 화면. `index.html`·`style.css` + 파트별 스크립트 `js/`(common·home·persona·dialogue·feedback). 화면 기준은 [docs/디자인_기준.md](docs/디자인_기준.md) |
| `docs/` | 설계서, 평가 기준서, 조사 보고서(research/00~05) |

## 데이터와 개인정보

카메라나 몸에 붙이는 센서로 사람을 재지 않는다. 기록은 서버의 `data/lab.sqlite3`에만 둔다. 회기가 끝난 뒤 리포트 화면에서 받는 전문가 의견 조사(10문항, 문항은 `content/expert_survey.yaml` = `docs/전문가설문` 설문지)는 같은 DB의 `expert_surveys` 표와 엑셀로 여는 `data/설문응답/히어설_설문응답.csv`에 함께 저장된다. 외부 API를 켜면 대화 글과 가상 인물 카드만 보내고, 가명 ID는 보내지 않는다.
가명 ID만 쓰고, 수련생이 자기 회기 기록을 지울 수 있다(`DELETE /api/sessions/{id}`).
