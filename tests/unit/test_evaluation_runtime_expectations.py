from unittest.mock import Mock

import pytest

from finagent.core.errors import AppError
from finagent.evaluation import runner


@pytest.mark.parametrize("expected", [{}, {"invented_check": True}, {"calc_values": {}}])
def test_capability_rejects_unscorable_expectations_before_model_call(expected, monkeypatch):
    invoke = Mock(return_value=(Mock(findings=[]), None))
    monkeypatch.setattr(runner, "ModelGateway", lambda *a, **kw: Mock(invoke=invoke))
    monkeypatch.setattr(runner, "_facts", lambda *a: ({}, {}, {}))
    monkeypatch.setattr(runner, "_input", lambda *a: None)
    monkeypatch.setattr(
        runner,
        "validate_output",
        lambda *a: Mock(status="SUCCEEDED", accepted=[], rejected=[], boundary_violations=[]),
    )
    scenario = {"id": "invalid-check", "kind": "quality", "capability": "AG-AML", "expect": expected}
    with pytest.raises(AppError):
        runner._capability(Mock(), Mock(), Mock(), Mock(), scenario, {})
    invoke.assert_not_called()


def test_run_checks_all_expectations_before_running_any_scenario(monkeypatch):
    document = {
        "_dataset_control": {},
        "capability_scenarios": [
            {"id": "valid", "expect": {"status_in": ["SUCCEEDED"]}},
            {"id": "invalid", "expect": {}},
        ],
    }
    monkeypatch.setattr(runner, "load_dataset", lambda *a, **kw: (document, "hash"))
    invoke = Mock()
    monkeypatch.setattr(runner, "_capability", invoke)
    with pytest.raises(AppError):
        runner.run(Mock(), Mock(), Mock(), "dataset", Mock())
    invoke.assert_not_called()
