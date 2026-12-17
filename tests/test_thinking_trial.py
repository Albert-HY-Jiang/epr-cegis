import json
from unittest.mock import Mock
import pytest
from src.cegis import Reply, check_reply
from src.dsl import parse_formula
from src.run_cegis import PROTOCOLS
from src.thinking_trial import trial
from src.vocabulary import swapped


@pytest.mark.parametrize("factory", PROTOCOLS.values())
def test_swap(factory):
    p = factory()
    alt = swapped(p)
    for state in ("pre", "post"):
        for a, b in zip([p.safety(), *p.ground_truth_invariants()],
                        [alt.safety(), *alt.ground_truth_invariants()]):
            assert parse_formula(a, p, state).eq(parse_formula(b, alt, state))
    result = check_reply(alt, Reply(json.dumps(alt.ground_truth_invariants())))
    assert result.status == "verified" and result.result.z3_ms > 0
    assert check_reply(alt, Reply("[]")).status == "failed"


def test_trial(tmp_path):
    def provider(model, thinking, max_tokens):
        assert thinking in ("minimal", "medium") and max_tokens == 4096
        fake = Mock()
        fake.generate.return_value = Reply("bad", 12)
        response = fake.last_response
        response.model_version = model
        response.candidates = []
        usage = response.usage_metadata
        usage.prompt_token_count = 10
        usage.candidates_token_count = 2
        usage.thoughts_token_count = None
        return fake

    requests, runs = trial(tmp_path/"offline", provider=provider)
    assert len(requests) == 30 and len(runs) == 18
    assert runs[2]["request_ids"] == "1 4 5"
    assert runs[2]["prompt_tokens"] == 30 and runs[2]["thinking_tokens"] is None
    assert runs[2]["parse_errors"] == 3 and runs[2]["z3_ms"] == 0


def test_epoch_c1_settings(tmp_path):
    from src.epoch_c1 import MODELS, DecentralizedLock
    for model in MODELS:
        client = Mock()
        client.generate.return_value = Reply("bad", 10)
        response = client.last_response
        response.model_version = model
        response.candidates = []
        response.usage_metadata = None
        factory = Mock(return_value=client)
        calls, runs = trial(tmp_path/model, provider=factory, factories=[DecentralizedLock],
                            limit=5, levels=("medium",), model=model, max_tokens=16384)
        factory.assert_called_once_with(model, thinking="medium", max_tokens=16384)
        assert len(calls) == 9 and len(runs) == 3
        assert all(r["protocol"] == "decentralized_lock" for r in runs)
