import json

import pytest

from lib import llm_extract
from lib.llm_extract import extract_json, motions_session_id


def _fake_opencode(system, user, session_id):
    # A fake backend that asserts the x-opencode-session header is threaded
    # through as the injected api_fn's session_id argument.
    assert session_id == "stable-test-session"
    return json.dumps({"motions": [{"motion_text": "That the council…",
                                    "status_label": "carried"}]})


def test_extract_json_returns_parsed_dict():
    result = extract_json("sys", "user", api_fn=lambda s, u, sid: '{"a": 1}')
    assert result == {"a": 1}


def test_extract_json_none_on_unparseable():
    result = extract_json("sys", "user", api_fn=lambda s, u, sid: "not json")
    assert result is None


def test_extract_json_none_on_exception():
    def boom(s, u, sid):
        raise RuntimeError("nope")
    assert extract_json("sys", "user", api_fn=boom) is None


def test_motions_session_id_stable_per_process(monkeypatch):
    monkeypatch.delenv("MOTIONS_LLM_SESSION_ID", raising=False)
    a = motions_session_id()
    b = motions_session_id()
    assert a == b
    import uuid
    uuid.UUID(a)  # is a valid uuid4


def test_motions_session_id_from_env(monkeypatch):
    monkeypatch.setenv("MOTIONS_LLM_SESSION_ID", "stable-test-session")
    assert motions_session_id() == "stable-test-session"


def test_motions_provider_default():
    assert llm_extract.motions_provider() == "opencode"


def test_opencode_sends_session_header_on_request(monkeypatch):
    """The opencode provider must send x-opencode-session on the actual
    HTTP request, asserted against a mocked requests.post."""
    captured = {}

    class FakeResp:
        ok = True

        def json(self):
            return {"choices": [{"message": {"content": '{"motions": []}'}}]}

    import lib.llm_extract as mod

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["headers"] = headers
        return FakeResp()

    monkeypatch.setenv("MOTIONS_LLM_SESSION_ID", "session-abc")
    monkeypatch.setattr(mod, "motions_provider", lambda: "opencode")
    monkeypatch.setattr(mod, "_opencode_api_key", lambda: "test-key")
    monkeypatch.setattr("requests.post", fake_post)

    result = mod.extract_json("sys", "user")
    assert result == {"motions": []}
    assert captured["headers"]["x-opencode-session"] == "session-abc"


def test_opencode_responses_path_for_zen_v1_base(monkeypatch):
    """With MOTIONS_LLM_BASE_URL=https://opencode.ai/zen/v1 the client must
    use the Responses API (instructions/input payload, output_text parsing)
    and still send x-opencode-session (required for the free tier)."""
    captured = {}

    class FakeResp:
        ok = True
        status_code = 200
        text = "{}"

        def json(self):
            return {"status": "completed",
                    "output": [{"type": "message",
                                "content": [{"type": "output_text",
                                             "text": '{"motions": []}'},
                                            {"type": "reasoning",
                                             "text": "ignored"}]}]}

    import lib.llm_extract as mod

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json
        return FakeResp()

    monkeypatch.setenv("MOTIONS_LLM_BASE_URL", "https://opencode.ai/zen/v1")
    monkeypatch.setenv("MOTIONS_LLM_SESSION_ID", "session-abc")
    monkeypatch.setattr(mod, "motions_provider", lambda: "opencode")
    monkeypatch.setattr(mod, "_opencode_api_key", lambda: "test-key")
    monkeypatch.setattr("requests.post", fake_post)

    result = mod.extract_json("sys", "user")
    assert result == {"motions": []}
    assert captured["url"] == "https://opencode.ai/zen/v1/responses"
    assert captured["headers"]["x-opencode-session"] == "session-abc"
    assert captured["payload"]["instructions"] == "sys"
    assert captured["payload"]["input"] == "user"


def test_extract_json_forwards_model_effort_to_backend(monkeypatch):
    import lib.llm_extract as mod
    captured = {}

    def fake_backend(system, user, model, effort=None):
        captured.update(model=model, effort=effort)
        return '{"motions": []}'

    monkeypatch.setattr(mod, "_call_backend_with_effort", fake_backend)
    assert mod.extract_json("s", "u", model="m", effort="none") == {"motions": []}
    assert (captured["model"], captured["effort"]) == ("m", "none")


def test_extract_json_rejects_untransmittable_effort():
    import lib.llm_extract as mod
    with pytest.raises(ValueError):
        mod.extract_json("s", "u", model="m", effort="low")


def _capture_chat_post(monkeypatch, model):
    """Run extract_json against a mocked chat/completions POST; return the
    (url, payload) the client sent for the given model id."""
    import lib.llm_extract as mod
    captured = {}

    class FakeResp:
        ok = True

        def json(self):
            return {"choices": [{"message": {"content": '{"motions": []}'}}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["payload"] = json
        return FakeResp()

    monkeypatch.delenv("MOTIONS_LLM_BASE_URL", raising=False)
    monkeypatch.setattr(mod, "motions_provider", lambda: "opencode")
    monkeypatch.setattr(mod, "_opencode_api_key", lambda: "test-key")
    monkeypatch.setattr("requests.post", fake_post)
    assert mod.extract_json("s", "u", model=model) == {"motions": []}
    return captured


def test_opencode_go_strips_provider_prefix_on_wire(monkeypatch):
    """Provider-qualified opencode-go/<id> must go on the wire as the bare
    id: the /zen/go/v1 gateway rejects the prefixed form with 400
    'Model is unavailable' (observed 2026-10-07)."""
    captured = _capture_chat_post(monkeypatch, "opencode-go/deepseek-v4.1-flash")
    assert captured["url"].endswith("/chat/completions")
    assert captured["payload"]["model"] == "deepseek-v4.1-flash"


def test_opencode_go_bare_and_foreign_ids_pass_through(monkeypatch):
    """Bare ids are sent unchanged; unknown prefixes are NOT rewritten
    (the gateway rejects them and the caller fails closed downstream)."""
    captured = _capture_chat_post(monkeypatch, "deepseek-v4.1-flash")
    assert captured["payload"]["model"] == "deepseek-v4.1-flash"
    captured = _capture_chat_post(monkeypatch, "other-provider/some-model")
    assert captured["payload"]["model"] == "other-provider/some-model"


def _capture_responses_post(monkeypatch, model, effort=None):
    """Run extract_json against a mocked Responses POST; return the captured
    (url, payload) for the given model id."""
    import lib.llm_extract as mod
    captured = {}

    class FakeResp:
        ok = True
        status_code = 200
        text = "{}"

        def json(self):
            return {"status": "completed",
                    "output": [{"type": "message",
                                "content": [{"type": "output_text",
                                             "text": '{"motions": []}'}]}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["payload"] = json
        return FakeResp()

    monkeypatch.delenv("MOTIONS_LLM_BASE_URL", raising=False)
    monkeypatch.setattr(mod, "motions_provider", lambda: "opencode")
    monkeypatch.setattr(mod, "_opencode_api_key", lambda: "test-key")
    monkeypatch.setattr("requests.post", fake_post)
    assert mod.extract_json("s", "u", model=model, effort=effort) == {"motions": []}
    return captured


def test_opencode_go_responses_only_model_routes_to_responses(monkeypatch):
    """gpt-6-luna rejects chat/completions (400 ModelProtocolUnsupported) but
    answers on /zen/go/v1/responses: route it there with the bare id and no
    reasoning param at default effort (observed 2026-10-07)."""
    captured = _capture_responses_post(monkeypatch, "opencode-go/gpt-6-luna")
    assert captured["url"] == "https://opencode.ai/zen/go/v1/responses"
    assert captured["payload"]["model"] == "gpt-6-luna"
    assert captured["payload"]["instructions"] == "s"
    assert captured["payload"]["input"] == "u"
    assert "reasoning" not in captured["payload"]


def test_opencode_go_responses_effort_none_maps_to_reasoning(monkeypatch):
    """Thinking-disabled on the Responses path is reasoning.effort='none';
    the chat/completions 'thinking' param is not accepted there."""
    captured = _capture_responses_post(monkeypatch, "opencode-go/muse-spark-1.3-contributor",
                                       effort="none")
    assert captured["url"] == "https://opencode.ai/zen/go/v1/responses"
    assert captured["payload"]["reasoning"] == {"effort": "none"}
    assert "thinking" not in captured["payload"]


# --- claude-cli provider ------------------------------------------------------

def _fake_cli(monkeypatch, stdout=None, returncode=0, **result):
    """Stand in for the `claude` executable; returns what it was called with."""
    import subprocess
    captured = {}
    body = {"is_error": False, "stop_reason": "end_turn", "result": '{"motions": []}', **result}

    def run(cmd, **kwargs):
        captured.update(kwargs, cmd=cmd)
        return subprocess.CompletedProcess(
            cmd, returncode, json.dumps(body) if stdout is None else stdout, "boom")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setenv("MOTIONS_LLM_PROVIDER", "claude-cli")
    monkeypatch.delenv("MOTIONS_LLM_MODEL", raising=False)
    return captured


def test_claude_cli_defaults_to_haiku_5_5(monkeypatch):
    monkeypatch.setenv("MOTIONS_LLM_PROVIDER", "claude-cli")
    monkeypatch.delenv("MOTIONS_LLM_MODEL", raising=False)
    assert llm_extract.motions_model() == "claude-haiku-5-5"


def test_claude_cli_runs_without_tools_or_local_config(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "must-not-be-used")
    captured = _fake_cli(monkeypatch)

    assert extract_json("SYSTEM", "USER") == {"motions": []}

    cmd = captured["cmd"]
    assert cmd[:2] == ["claude", "-p"]
    assert cmd[cmd.index("--model") + 1] == "claude-haiku-5-5"
    assert cmd[cmd.index("--system-prompt") + 1] == "SYSTEM"
    assert cmd[cmd.index("--tools") + 1] == ""
    assert {"--safe-mode", "--strict-mcp-config", "--no-session-persistence"} <= set(cmd)
    assert captured["input"] == "USER"        # minutes text goes on stdin
    assert "ANTHROPIC_API_KEY" not in captured["env"]
    from pathlib import Path
    assert Path(captured["cwd"]) != Path.cwd()
    assert captured["timeout"]


@pytest.mark.parametrize("failure", [
    {"is_error": True},
    {"stop_reason": "max_tokens"},   # a truncated answer must not be published
    {"returncode": 1},
    {"stdout": "not json"},
])
def test_claude_cli_failures_fail_closed(monkeypatch, failure):
    _fake_cli(monkeypatch, **failure)
    assert extract_json("SYSTEM", "USER") is None


def test_claude_cli_rejects_an_effort_it_cannot_send(monkeypatch):
    _fake_cli(monkeypatch)
    with pytest.raises(ValueError):
        extract_json("SYSTEM", "USER", effort="none")


def _stub_chat_post(monkeypatch, payload):
    bodies = []

    class FakeResp:
        ok = True
        status_code = 200
        text = "{}"

        def json(self):
            return payload

    def fake_post(url, headers=None, json=None, timeout=None):
        bodies.append(json)
        return FakeResp()

    monkeypatch.delenv("MOTIONS_LLM_BASE_URL", raising=False)
    monkeypatch.setattr(llm_extract, "_opencode_api_key", lambda: "test-key")
    monkeypatch.setattr("requests.post", fake_post)
    return bodies


def test_opencode_usage_sink_leaves_request_body_unchanged(monkeypatch):
    usage = {"prompt_tokens": 10, "completion_tokens": 2}
    bodies = _stub_chat_post(monkeypatch, {
        "usage": usage,
        "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}]})
    sink = []
    assert llm_extract._call_opencode("sys", "usr", "claude-haiku-5-5") == "{}"
    assert llm_extract._call_opencode("sys", "usr", "claude-haiku-5-5",
                                      usage_sink=sink) == "{}"
    assert bodies[0] == bodies[1] == {
        "model": "claude-haiku-5-5", "temperature": 0.0,
        "messages": [{"role": "system", "content": "sys"},
                     {"role": "user", "content": "usr"}]}
    assert sink == [{"usage": usage, "cost": None, "finish_reason": "stop"}]


def test_opencode_usage_recorded_even_when_content_is_missing(monkeypatch):
    usage = {"prompt_tokens": 10, "completion_tokens": 2}
    _stub_chat_post(monkeypatch, {"usage": usage, "cost": "0.001",
                                  "choices": [{"finish_reason": "length"}]})
    sink = []
    with pytest.raises(KeyError):
        llm_extract._call_opencode("s", "u", "m", usage_sink=sink)
    assert sink == [{"usage": usage, "cost": "0.001", "finish_reason": "length"}]


def test_opencode_defaults_to_deepseek_v4_1_flash(monkeypatch):
    """The Go plan no longer includes deepseek-v4-flash (HTTP 400), so every
    file failed on the old default."""
    monkeypatch.delenv("MOTIONS_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("MOTIONS_LLM_MODEL", raising=False)
    assert llm_extract.motions_model() == "deepseek-v4.1-flash"


def test_opencode_chat_waits_long_enough_for_a_reasoning_model(monkeypatch):
    """deepseek-v4.1-flash spends minutes reasoning on long minutes; a 180s
    limit failed 8 of 119 Meath files with ReadTimeout (2026-12-08)."""
    import requests
    seen = {}

    def fake_post(url, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("stop here")

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setenv("MOTIONS_LLM_API_KEY", "k")
    monkeypatch.delenv("MOTIONS_LLM_BASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="stop here"):
        llm_extract._call_opencode("s", "u", "deepseek-v4.1-flash")
    assert seen["timeout"] >= 600
