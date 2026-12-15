"""공유 크레딧 장부(lab/credit.py): 가짜 깃허브로 확인한다. 인터넷에 나가지 않는다."""
import json

import pytest

from lab import cloud_llm, credit


class FakeGist:
    """GET·PATCH만 흉내 낸다. 두 PC가 같은 gist를 쓰는 상황을 만들 수 있다."""

    def __init__(self, doc):
        self.content = json.dumps(doc)
        self.sent = []

    class R:
        def __init__(self, data, code=200):
            self.data, self.status_code = data, code

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(self.status_code)

        def json(self):
            return self.data

    def get(self, url, headers, timeout):
        self.sent.append(("GET", url, headers, None))
        return self.R({"files": {credit.GIST_FILE: {"content": self.content}}})

    def patch(self, url, headers, json, timeout):
        self.sent.append(("PATCH", url, headers, json))
        self.content = json["files"][credit.GIST_FILE]["content"]
        return self.R({})


@pytest.fixture
def pc(tmp_path, monkeypatch):
    """PC 하나: 자기 호출 기록·PC 번호·장부 설정을 가진다."""
    def make(name):
        d = tmp_path / name
        d.mkdir()
        (d / "장부.json").write_text(json.dumps({"gist": "g1", "token": "tok-test"}), encoding="utf-8")
        return d

    def use(d):
        monkeypatch.setattr(cloud_llm, "USAGE_LOG", d / "usage.jsonl")
        monkeypatch.setattr(credit, "PC_FILE", d / "pc_id.txt")
        monkeypatch.setattr(credit, "CONF_FILE", d / "장부.json")
        credit._state.update(doc=None, checked=0.0, error="")
    return make, use


def spend(d, usd, ts):
    with (d / "usage.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"usd": usd, "ts": ts}) + "\n")


def test_two_pcs_add_up_and_old_rows_do_not_count(pc):
    make, use = pc
    g = FakeGist({"base_usd": 5.40, "base_ts": 1000, "base_at": "11-26", "pcs": {}})
    a, b = make("a"), make("b")
    spend(a, 9.0, 0)            # 기준 전(ts 없는 옛 기록과 같다): 빼지 않는다
    spend(a, 0.30, 1500)
    spend(b, 0.50, 2000)
    use(a); credit.report(force=True, client=g)
    use(b); st = credit.report(force=True, client=g)
    assert st["remaining"] == pytest.approx(4.60) and st["pcs"] == 2 and not st["low"]
    use(a); assert credit.report(force=True, client=g)["remaining"] == pytest.approx(4.60)   # 다시 보고해도 두 번 빼지 않는다


def test_only_amounts_and_random_pc_id_are_sent(pc):
    make, use = pc
    g = FakeGist({"base_usd": 5.0, "base_ts": 0, "pcs": {}})
    d = make("a"); use(d)
    spend(d, 0.1, 10)
    credit.report(force=True, client=g)
    body = [s[3] for s in g.sent if s[0] == "PATCH"][0]
    doc = json.loads(body["files"][credit.GIST_FILE]["content"])
    (pid, row), = doc["pcs"].items()
    assert pid.startswith("pc-") and set(row) == {"spent", "base_ts", "at"}
    assert "tok-test" not in json.dumps(body)        # 토큰은 머리글로만 가고 장부에 적히지 않는다
    assert g.sent[0][2]["Authorization"] == "Bearer tok-test"


def test_new_base_after_recharge_restarts_the_count(pc):
    make, use = pc
    g = FakeGist({"base_usd": 5.0, "base_ts": 0, "pcs": {}})
    d = make("a"); use(d)
    spend(d, 4.5, 10)
    assert credit.report(force=True, client=g)["low"]           # 0.5달러 남음 → 경고
    st = credit.set_base(20.0, client=g)
    assert st["remaining"] == 20.0 and st["pcs"] == 0
    spend(d, 1.0, json.loads(g.content)["base_ts"] + 1)
    assert credit.report(force=True, client=g)["remaining"] == pytest.approx(19.0)


def test_ledger_failure_never_stops_the_app(pc):
    make, use = pc
    d = make("a"); use(d)

    class Down:
        def get(self, *a, **k):
            raise ConnectionError("offline")
    st = credit.report(force=True, client=Down())
    assert st["enabled"] and st["remaining"] is None and "장부를 읽지 못했습니다" in st["error"]
    assert "아직 모릅니다" in credit.text(st)


def test_no_ledger_file_means_hidden(tmp_path, monkeypatch):
    monkeypatch.setattr(credit, "CONF_FILE", tmp_path / "없음.json")
    assert not credit.enabled() and credit.text() == "" and credit.report()["enabled"] is False


def test_spend_rows_carry_a_timestamp(tmp_path, monkeypatch):
    monkeypatch.setattr(cloud_llm, "USAGE_LOG", tmp_path / "u.jsonl")
    monkeypatch.setattr(cloud_llm, "SPEND_FILE", tmp_path / "s.json")
    cloud_llm._add_spend(0.01, {"usd": 0.01})
    assert json.loads((tmp_path / "u.jsonl").read_text(encoding="utf-8"))["ts"] > 1.7e9


def test_share_zip_never_carries_the_ledger_token_by_accident():
    from tools import make_share
    assert "장부.json" in make_share.SKIP_GLOBS and "data/pc_id.txt" in make_share.SKIP_GLOBS
    assert make_share.KEY_RE.search(b"ghp_" + b"a" * 36)
