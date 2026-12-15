# 프로젝트 분석 및 다음 작업 계획 (Counseling App)

## 1. 프로젝트 개요 (Overview)
**Counseling**은 사용자의 대화, 갤러리 이미지, 건강 데이터, 통화 기록, 앱 사용 패턴 등 멀티모달 데이터를 온디바이스(On-device)에서 분석하여 상담형 응답을 제공하는 모바일 앱입니다. 
단순한 챗봇을 넘어 사용자의 생활 맥락(Phenotype, Health, Image)을 바탕으로 개인화된 상담을 제공하며, 진단이나 치료가 아닌 **상담 보조 도구**로서 기능합니다. 안전(자해, 폭력 등)을 최우선으로 고려합니다.

## 2. 주요 기능 및 데이터 흐름
* **온디바이스 처리**: 민감한 개인정보 보호를 위해 기기 내부에서 LLM 및 데이터 분석 모델이 동작.
* **멀티모달 데이터 소스**:
  * **대화/기억**: 텍스트 기반 대화 및 사용자 설정 "중요 기억".
  * **갤러리(Image)**: 이미지 기반 생활 흐름 및 위험 신호 파악.
  * **건강(Health)**: Health Connect를 활용한 걸음 수, 수면 시간, 칼로리 소모 등 생활 리듬 분석.
  * **생활 패턴(Phenotype)**: 통화 기록(사회적 고립 파악), 앱 사용 시간(과사용 패턴).
* **사용자 통제권**: 권한 관리 및 분석 제외 항목을 설정 가능.

## 3. 로컬 프로젝트 구조 분석
현재 로컬 저장소(`c:\github\2026-1-CECD1-4-TD-01`)에 구성된 주요 디렉토리는 다음과 같습니다:
* `Frontend/`: Android 앱 UI 및 권한(Health Connect, 통화 기록 등) 처리 관련 코드.
* `Analysis/`: 수집된 데이터를 가공하고 해석하는 핵심 모듈 (내부에 `Image`, `Voice`, `Phenotype`, `IntegratedContext` 포함).
* `LLMmodels/`: 온디바이스에서 동작할 LLM 파일들이 위치할 폴더.
* `DesktopApp/`: 로컬/Windows 환경에서 알고리즘 및 모델을 테스트하기 위한 앱.
* 기타: 홈어시스턴트 설정(`ha_configuration.yaml`), 출력 스크립트(`output_health_analysis.py` 등).

## 4. 다음 작업을 위한 권장 단계 (Next Steps)

원격 서버(`mergever`)와의 직접 동기화 전, 로컬 코드를 기준으로 다음 모듈들의 세부 구현 상태를 점검하는 것을 제안합니다.

### Step 4.1. Analysis 모듈 분석
* `Analysis/Image`: 갤러리 이미지에서 생활 맥락 및 위험(자해/폭력) 신호를 추출하는 모델/로직 점검.
* `Analysis/Phenotype`: 통화 기록 및 앱 사용 시간에서 고립/과사용 징후를 산출하는 지표 계산 로직 확인.
* `Analysis/IntegratedContext`: 여러 데이터를 종합하여 LLM에 주입할 프롬프트 컨텍스트 생성 로직 점검.

### Step 4.2. 온디바이스 모델 통합 점검
* `LLMmodels/` 내에 적용된 모델 형식(GGUF, TFLite, ONNX 등) 파악.
* 안드로이드 온디바이스 추론 엔진(예: MediaPipe, llama.cpp 등)과의 연결부 점검.

### Step 4.3. 프론트엔드 연결성 확인
* `Frontend/`의 데이터 수집부(Health Connect API, UsageStatsManager, CallLog)가 `Analysis` 모듈과 어떻게 데이터를 주고받는지(JNI, API, File 등) 검토.

---
**비고**: 원격 서버(10.138.134.134)의 `mergever` 디렉토리 코드는 로컬 환경과 파일(SFTP/Git)을 통해 동기화한 뒤 추가로 분석을 이어가는 것을 권장합니다.
