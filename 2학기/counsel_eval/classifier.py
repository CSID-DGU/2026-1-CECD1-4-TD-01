"""학습형 문장 분류기(오프라인). 규칙 확신도가 낮은 문장에만 쓴다(coder.Coder.RULE_TRUST).

모델 파일은 models/*.joblib 묶음이다.
  {"pipeline": sklearn 추정기(predict_proba, classes_), "label_map": {원 라벨: 내부 코드},
   "version": str, "uses_prev": bool, "metrics": {...}}
기존 KMI 분류기를 쓰려면 같은 묶음 형식으로 저장하고 label_map에 rules/kmi_label_map.yaml을 넣는다.

학습: python -m counsel_eval.classifier train data/train.csv models/sentence.joblib
  CSV 열: text, label, prev(선택: 직전 내담자 발화)
특징: 글자 n-그램 TF-IDF(상담자 문장) + 글자 n-그램 TF-IDF(직전 내담자 발화) → 로지스틱 회귀 → 확률 보정.
보정은 CalibratedClassifierCV(sigmoid, 5겹)로 하고 ECE를 함께 저장한다(docs/research/03 §5.3, 목표 ≤ .05).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

from . import config

SEP = " ‖ "   # 상담자 문장과 직전 내담자 발화를 한 문자열로 묶을 때 쓰는 구분자


def _map_label(label: str, label_map: dict) -> str:
    return label_map.get(label, label)


class KMIClassifier:
    """predict(text, prev) → (내부 코드, 보정 확률) 또는 None."""

    def __init__(self, bundle: dict) -> None:
        self.pipeline = bundle["pipeline"]
        self.label_map = bundle.get("label_map") or config.rules("kmi_label_map")["labels"]
        self.version = bundle.get("version", "unknown")
        self.uses_prev = bundle.get("uses_prev", False)
        self.metrics = bundle.get("metrics", {})

    @classmethod
    def load(cls, path: str | Path) -> "KMIClassifier | None":
        path = Path(path)
        if not path.exists():
            return None
        import joblib
        return cls(joblib.load(path))

    def predict(self, text: str, prev: str = "") -> tuple[str, float] | None:
        x = text + SEP + prev if self.uses_prev else text
        try:
            proba = self.pipeline.predict_proba([x])[0]
        except Exception:
            return None
        i = int(proba.argmax())
        return _map_label(str(self.pipeline.classes_[i]), self.label_map), float(proba[i])


def default_model() -> KMIClassifier | None:
    """models/sentence.joblib이 있으면 불러온다. 없으면 규칙만 쓴다."""
    return KMIClassifier.load(config.ROOT / "models" / "sentence.joblib")


# ---------------------------------------------------------------- 학습


def _read_csv(path: str | Path) -> tuple[list[str], list[str], list[str]]:
    texts, labels, prevs = [], [], []
    with open(path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if not row.get("text") or not row.get("label"):
                continue
            texts.append(row["text"].strip())
            labels.append(row["label"].strip())
            prevs.append((row.get("prev") or "").strip())
    return texts, labels, prevs


def _split_cols(xs):
    """'문장 ‖ 직전 발화' 문자열 목록을 두 열로 나눈다(ColumnTransformer 대신 FunctionTransformer로)."""
    a, b = [], []
    for x in xs:
        t, _, p = x.partition(SEP)
        a.append(t)
        b.append(p)
    return a, b


def _text_part(xs):
    return _split_cols(xs)[0]


def _prev_part(xs):
    return _split_cols(xs)[1]


def build_pipeline(uses_prev: bool = True, C: float = 4.0):
    from sklearn.calibration import CalibratedClassifierCV
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import FeatureUnion, Pipeline, make_pipeline
    from sklearn.preprocessing import FunctionTransformer

    text_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(1, 4), min_df=2, sublinear_tf=True)
    if uses_prev:
        feats = FeatureUnion([
            ("text", make_pipeline(FunctionTransformer(_text_part), text_vec)),
            ("prev", make_pipeline(FunctionTransformer(_prev_part),
                                   TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 3), min_df=2,
                                                   sublinear_tf=True, max_features=20000))),
        ], transformer_weights={"text": 1.0, "prev": 0.4})
    else:
        feats = text_vec
    base = LogisticRegression(C=C, max_iter=2000, class_weight="balanced")
    return Pipeline([("feats", feats), ("clf", CalibratedClassifierCV(base, method="sigmoid", cv=5))])


def expected_calibration_error(conf, correct, bins: int = 10) -> float:
    import numpy as np
    conf = np.asarray(conf, float)
    correct = np.asarray(correct, float)
    edges = np.linspace(0, 1, bins + 1)
    ece = 0.0
    for lo, hi in zip(edges[:-1], edges[1:]):
        m = (conf > lo) & (conf <= hi)
        if m.any():
            ece += m.mean() * abs(correct[m].mean() - conf[m].mean())
    return float(ece)


def train(csv_path: str, out_path: str, uses_prev: bool = True, test_size: float = 0.2, seed: int = 0) -> dict:
    import joblib
    from sklearn.metrics import cohen_kappa_score, f1_score
    from sklearn.model_selection import train_test_split

    texts, labels, prevs = _read_csv(csv_path)
    xs = [t + SEP + p for t, p in zip(texts, prevs)] if uses_prev else texts
    x_tr, x_te, y_tr, y_te = train_test_split(xs, labels, test_size=test_size, random_state=seed, stratify=labels)
    pipe = build_pipeline(uses_prev)
    pipe.fit(x_tr, y_tr)
    proba = pipe.predict_proba(x_te)
    pred = [pipe.classes_[i] for i in proba.argmax(1)]
    conf = proba.max(1)
    metrics = {
        "n_train": len(x_tr), "n_test": len(x_te),
        "kappa": round(float(cohen_kappa_score(y_te, pred)), 3),
        "macro_f1": round(float(f1_score(y_te, pred, average="macro")), 3),
        "ece": round(expected_calibration_error(conf, [p == y for p, y in zip(pred, y_te)]), 3),
        "per_class_f1": {c: round(float(v), 3) for c, v in
                         zip(pipe.classes_, f1_score(y_te, pred, average=None, labels=pipe.classes_))},
    }
    pipe.fit(xs, labels)   # 보고 지표는 홀드아웃에서, 배포 모델은 전체로
    from . import __version__
    bundle = {"pipeline": pipe, "label_map": config.rules("kmi_label_map")["labels"],
              "version": f"tfidf-lr-{__version__}-{Path(csv_path).stem}", "uses_prev": uses_prev,
              "metrics": metrics}
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, out_path)
    return metrics


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "train":
        print(train(sys.argv[2], sys.argv[3], uses_prev="--no-prev" not in sys.argv))
    else:
        print(__doc__)
