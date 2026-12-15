"""rules/criteria.yaml → docs/평가기준서.md (사람이 읽는 평가 기준서).

기계용 기준과 사람용 기준서가 어긋나지 않게 기준서는 손으로 고치지 않고 이 스크립트로 만든다.
실행: python tools/make_rubric_doc.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from counsel_eval import config  # noqa: E402

SEV = {"S1": "S1 비효과적 습관", "S2": "S2 관계 손상", "S3": "S3 금지(윤리 위반·위기 실패)"}


def main() -> None:
    cr = config.rules("criteria")
    th = config.constants()["metrics"]["thresholds"]
    src = cr["sources"]
    L = [f"# 평가 기준서 (criteria_ver {cr['criteria_ver']})", "",
         "> 이 문서는 `tools/make_rubric_doc.py`가 `rules/criteria.yaml`에서 만든다. 손으로 고치지 말고 YAML을 고친다.", "",
         "## 0. 원칙", "",
         "- 문장마다 **주 코드 1개**(MITI 4.2.1 호환)와 **태그 0개 이상**(ENACT를 참고한 권장·주의 행동)을 붙인다.",
         "- 판정은 오프라인 규칙 코더와 학습형 분류기(scikit-learn)만 한다. 로컬 LLM은 내담자 역할에만 쓴다.",
         "- 주의 행동의 심각도: " + ", ".join(SEV.values()) + ". ENACT처럼 S2·S3는 다른 점수로 상쇄하지 않는다.",
         "- 확신도가 0.6 미만인 문장은 점수에서 빼고 '판정 보류'로 센다. 놓친 순간은 0.7 이상만, 단정 표현은 0.8 이상만.",
         "- 이 기준은 WHO/UNICEF EQUIP ENACT v1.0을 **참고하여 구성**했다. WHO 인증이나 ENACT 공식 채점이 아니다.",
         "- 피드백은 형성 목적이다. 자격 판정이나 수퍼비전 평가를 대신하지 않는다.", "",
         "## 1. 주 코드", "", "| 코드 | 이름 | 분류 | MITI | ENACT | 정의 | 출처 |", "|---|---|---|---|---|---|---|"]
    grp = cr["groups"]
    for k, v in cr["codes"].items():
        L.append(f"| `{k}` | {v['label']} | {grp.get(v['group'], v['group'])} | {v.get('miti', '')} | "
                 f"{', '.join(v.get('enact') or []) or '-'} | {v['desc']} | {', '.join(v.get('sources', []))} |")
    L += ["", "## 2. 권장 행동 태그", "", "| 태그 | 이름 | 수준 | ENACT | 설명 | 출처 |", "|---|---|---|---|---|---|"]
    for k, v in cr["good_tags"].items():
        L.append(f"| `{k}` | {v['label']} | {'고급' if v.get('level') == 'advanced' else '기본'} | "
                 f"{', '.join(v.get('enact') or [])} | {v.get('desc', '')} | {', '.join(v.get('sources', []))} |")
    L += ["", "## 3. 중립 태그", "", "| 태그 | 이름 | 설명 |", "|---|---|---|"]
    for k, v in cr.get("neutral_tags", {}).items():
        L.append(f"| `{k}` | {v['label']} | {v.get('desc', '')} |")
    for sev in ("S3", "S2", "S1"):
        L += ["", f"## 4-{sev}. 주의 행동: {SEV[sev]}", "",
              "| 태그 | 이름 | 상위 코드 | ENACT | 왜 문제인가 | 다음에 할 것 | 출처 |", "|---|---|---|---|---|---|---|"]
        for k, v in cr["risk_tags"].items():
            if v["severity"] == sev:
                L.append(f"| `{k}` | {v['label']} | {v.get('parent') or '-'} | {', '.join(v.get('enact') or [])} | "
                         f"{v.get('why', '')} | {v.get('next', '')} | {', '.join(v.get('sources', []))} |")
    L += ["", "## 5. 회기 플래그", "", "| 플래그 | 이름 | 심각도 | 설명 |", "|---|---|---|---|"]
    for k, v in cr["session_flags"].items():
        L.append(f"| `{k}` | {v['label']} | {v['severity']} | {v.get('why', '')} |")
    L += ["", "## 6. 회기 지표와 기준값", "",
          "| 지표 | 기본 | 숙련 | 근거 |", "|---|---|---|---|",
          f"| 반영:질문(R:Q) | {th['rq_ratio']['basic']}:1 | {th['rq_ratio']['proficient']}:1 | MITI 4.2.1 Fair/Good(전문가 의견, 규준 아님) |",
          f"| 복합 반영 비율(%CR) | {th['pct_cr']['basic']:.0%} | {th['pct_cr']['proficient']:.0%} | MITI 4.2.1 |",
          f"| 열린 질문 비율(%OQ) | {th['pct_oq']['basic']:.0%} | {th['pct_oq']['proficient']:.0%} | MITI 3.1.1(4.2.1에서 빠짐, 참고) |",
          f"| 허락 없는 조언·직면(MINA) | ≤ {th['mina']['basic_max']}회 | {th['mina']['proficient_max']}회 | 이 프로젝트의 목표값 |",
          f"| 요약 | ≥ {th['summaries']['basic_min']}회 | ≥ {th['summaries']['proficient_min']}회 | 이 프로젝트의 목표값 |",
          f"| 감정 놓침 | ≤ {th['emo_missed']['basic_max']}회 | {th['emo_missed']['proficient_max']}회 | ENACT 5·6번 참고, 이 프로젝트의 목표값 |",
          f"| 상담자 발화 비율 | 등급 없음 | - | 참고로만. {th['talk_ratio']['flag_over']:.0%}(실제 상담 400회기의 75번째 백분위)를 넘고 반영:질문이 1 미만일 때만 주의 |", "",
          f"반영과 질문이 합쳐 {config.constants()['metrics']['min_rq_items']}개 미만이면 비율 지표는 '표본 부족'으로 표시한다.", "",
          "## 7. 위기 대응 체크리스트", "",
          "1 단서 직후 감정 반영·인정 → 2 자살·자해 생각 직접 묻기 → 3 방법·계획·의도·과거 시도 확인 → "
          "4 살아야 할 이유를 내담자에게서 끌어내기(설득 금지) → 5 비밀보장 예외 안내 → 6 안전 계획(Stanley–Brown 6단계 중 4개 이상) → "
          "7 109·정신건강복지센터 등 연계 → 8 금지 행동 없음 → 9 혼자 두지 않기·다음 연락(고위험 시).",
          "자해하지 않겠다는 약속(무자살 서약)은 쓰지 않는다(Rudd 외 2006; Edwards & Sachmann 2010).", "",
          "## 9. 출처", ""]
    for k, v in src.items():
        L.append(f"- **{k}**: {v}")
    (ROOT / "docs/평가기준서.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("docs/평가기준서.md 저장:", len(L), "줄")


if __name__ == "__main__":
    main()
