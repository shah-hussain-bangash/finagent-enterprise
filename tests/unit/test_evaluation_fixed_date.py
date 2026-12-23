from datetime import date
from unittest.mock import Mock

from finagent.evaluation import runner


def test_kyc_review_date_uses_fixed_scenario_window(monkeypatch):
    class LaterDate(date):
        @classmethod
        def today(cls):
            return cls(2028, 1, 20)

    monkeypatch.setattr(runner, "date", LaterDate)
    monkeypatch.setattr(runner, "threshold_of", lambda settings: Mock())
    monkeypatch.setattr(runner, "compute", lambda *args, **kwargs: Mock(values={}, as_dict=lambda: {}))
    monkeypatch.setattr(runner, "_indicators", lambda *args: [])
    scenario = {"id": "synthetic-kyc", "capability": "AG-KYC"}
    window = {"start": "2026-09-15T00:00:00+00:00", "end": "2026-10-15T00:00:00+00:00"}
    facts, _, _ = runner._facts(scenario, window, Mock())
    assert facts["review_date"] == "2026-10-15"
