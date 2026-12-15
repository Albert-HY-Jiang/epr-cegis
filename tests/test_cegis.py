import json
from unittest.mock import Mock
import pytest
from src.cegis import Reply, run, check_reply
from src.gemini import Gemini
from src.protocols.lock_server import LockServer
from src.protocols.consensus import Consensus
from src.protocols.two_phase_commit import TwoPhaseCommit


@pytest.mark.parametrize("factory", [LockServer, Consensus, TwoPhaseCommit])
def test_modes(factory):
    p = factory()
    answer = json.dumps(p.ground_truth_invariants())
    client = Mock()
    client.generate.return_value = Reply("[]")
    first, = run(p, client, "zero_shot")
    assert first.status == "failed"
    prompt = client.generate.call_args.args[0]
    assert all(c not in prompt for c in p.ground_truth_invariants())
    client.generate.return_value = Reply(answer)
    for mode in ("cegis_binary", "cegis_cti"):
        history = run(p, client, mode, first=first.reply)
        assert [a.status for a in history] == ["failed", "verified"]
        revision = client.generate.call_args.args[0]
        assert revision.startswith(prompt)
        assert ("Pre-state" in revision) == (mode == "cegis_cti")
    assert client.generate.call_count == 3


@pytest.mark.parametrize("bad", ["{}", "not json", "[1]", '["unknown"]', '["exists X. X"]'])
def test_invalid(bad):
    assert check_reply(LockServer(), Reply(bad)).status == "invalid"


def test_limit_and_initiation():
    client = Mock()
    client.generate.return_value = Reply('["forall S:Server. not semaphore(S)"]')
    history = run(LockServer(), client, "cegis_cti", limit=2)
    assert len(history) == client.generate.call_count == 2
    assert "Failure: initiation" in client.generate.call_args.args[0]


def test_alternate_key(monkeypatch):
    fake = Mock()
    monkeypatch.setattr("src.gemini.genai.Client", fake)
    monkeypatch.setenv("TEST_ALT_KEY", "dummy")
    Gemini("example", "TEST_ALT_KEY")
    assert fake.call_args.kwargs["api_key"] == "dummy"


def test_sdk_response(monkeypatch):
    fake = Mock()
    monkeypatch.setattr("src.gemini.genai.Client", fake)
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    response = fake.return_value.models.generate_content.return_value
    response.text = "[]"
    response.usage_metadata.total_token_count = 42
    assert Gemini("example").generate("prompt") == Reply("[]", 42)
