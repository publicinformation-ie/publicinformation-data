import requests

from src.lib import llm_verify


def _capture(monkeypatch):
    seen = []

    class _Response:
        ok = True

        def json(self):
            return {"choices": [{"message": {"content": "correct | yes"}}]}

    def fake_post(url, **kwargs):
        seen.append(kwargs)
        return _Response()

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setenv("VERIFY_API_KEY", "k")
    for name in ("VERIFY_PROVIDER", "VERIFY_MODEL", "VERIFY_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    assert llm_verify.verify_website_url("A Body", "https://a.example") == "correct"
    assert llm_verify.verify_website_url("B Body", "https://b.example") == "correct"
    return seen


def test_default_model_is_one_the_go_plan_includes(monkeypatch):
    assert _capture(monkeypatch)[0]["json"]["model"] == "deepseek-v4.1-flash"


def test_sends_one_session_id_for_the_whole_process(monkeypatch):
    first, second = _capture(monkeypatch)
    session = first["headers"]["x-opencode-session"]
    assert session and second["headers"]["x-opencode-session"] == session


def test_reasoning_is_off_so_the_short_answer_is_not_cut_off(monkeypatch):
    assert _capture(monkeypatch)[0]["json"]["thinking"] == {"type": "disabled"}
