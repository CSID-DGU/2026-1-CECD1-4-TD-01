"""서버 API를 파트별 파일로 나눈 것. 각 파일의 router(lab)가 FastAPI APIRouter를 돌려준다.

| 파일 | 파트 | 주소 |
|---|---|---|
| common.py   | 공통        | /, /api/health, /api/users, /api/options, /api/devices/{desk} |
| persona.py  | 페르소나 생성 | /api/presets, /api/personas/generate, /api/jobs/{jid} |
| dialogue.py | 대화        | /api/sessions…, /ws/{sid} |
| feedback.py | 피드백      | /api/reports/{sid}…, /api/disputes, /api/users/{uid}/dashboard |
| survey.py   | 전문가 설문  | /api/expert-survey (리포트 뒤 10문항. 응답은 DB expert_surveys 표 + data/설문응답/히어설_설문응답.csv) |

자기 파트 파일만 고친다. 파트끼리 쓰는 값은 shared.py에 둔다.
"""
