"""공유 묶음(11/26): 받은 사람이 키 설정 없이 쓰도록 zip 안 키.txt를 마지막 순서로 읽는다."""
from lab import cloud_llm


def _no_env_key(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    try:
        import winreg

        def _missing(*a, **k):
            raise OSError("없음")
        monkeypatch.setattr(winreg, "OpenKey", _missing)
    except ImportError:
        pass
    monkeypatch.setattr(cloud_llm, "KEY_FILE", tmp_path / "키.txt")


def test_key_file_is_read_last(monkeypatch, tmp_path):
    _no_env_key(monkeypatch, tmp_path)
    assert cloud_llm.api_key() == ""
    (tmp_path / "키.txt").write_text("\ufeff\n  test-not-a-real-key  \n", encoding="utf-8")
    assert cloud_llm.api_key() == "test-not-a-real-key"
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-env")
    assert cloud_llm.api_key() == "from-env"
