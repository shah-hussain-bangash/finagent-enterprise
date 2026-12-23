from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.agents.contracts import AgentOutputModel
from finagent.agents.providers import _aml
from finagent.agents.validation import ValidationContext, validate_output
from finagent.database.models import Alert, EvidenceItem
from finagent.services.evidence_service.snapshots import compute_gaps


def test_new_snapshot_discloses_missing_window_proof():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"])
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": []},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "TRANSACTION_WINDOW_UNVERIFIED"
        and g["severity"] == "REVIEW"
        and g["source_ref"] == "synthetic"
        for g in gaps
    )


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"reported_total": 0, "unique": 0, "fetched": 0, "duplicates_removed": 0},
        {"pages": 1, "cursor_completed": True},
    ],
)
def test_window_bounds_without_complete_coverage_proof_are_disclosed(extra):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    start = datetime(2026, 9, 15, tzinfo=UTC)
    end = datetime(2026, 10, 15, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic"], window_start=start, window_end=end)
    proof = {
        "status": "COMPLETE",
        "reasons": [],
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "window_semantics": "[from, to)",
        **extra,
    }
    item = EvidenceItem(
        source_type="TRANSACTIONS",
        source_ref="synthetic",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"items": [], "completeness": proof},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(g["code"] == "TRANSACTION_WINDOW_UNVERIFIED" and g["severity"] == "REVIEW" for g in gaps)
    assert not any(g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == "TRANSACTIONS" for g in gaps)


@pytest.mark.parametrize("with_bounds", [False, True])
def test_old_snapshot_discloses_missing_window_proof_without_mutation(monkeypatch, with_bounds):
    subject = "synthetic"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    content = {"items": []}
    if with_bounds:
        content["completeness"] = {
            "status": "COMPLETE",
            "reasons": [],
            "window_start": alert.window_start.isoformat(),
            "window_end": alert.window_end.isoformat(),
            "window_semantics": "[from, to)",
        }
    item = SimpleNamespace(
        source_type="TRANSACTIONS", source_ref=subject, completeness="COMPLETE", content=content
    )
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: [item])
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "_checklist", lambda *args: [])
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert any(
        g["code"] == "TRANSACTION_WINDOW_UNVERIFIED" and g["severity"] == "REVIEW" for g in facts.runtime_gaps
    )
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"


def test_aml_discloses_review_level_window_gap_as_partial():
    gap = {
        "code": "TRANSACTION_WINDOW_UNVERIFIED",
        "severity": "REVIEW",
        "source_type": "TRANSACTIONS",
        "source_ref": "synthetic",
        "detail": "Transaction window coverage was not verified.",
    }
    result = _aml(
        {
            "facts": {"calculations": {"values": {}, "disclosures": []}, "indicators": []},
            "evidence": {"known_gaps": [gap]},
        }
    )
    assert result["status"] == "PARTIAL"
    assert gap["detail"] in result["limitations"]["missing_evidence"]
    assert any(
        finding["claim_type"] == "GAP" and "gap:TRANSACTION_WINDOW_UNVERIFIED" in finding["evidence_refs"]
        for finding in result["findings"]
    )
    validation = validate_output(
        AgentOutputModel.model_validate(result),
        ValidationContext(
            evidence={}, calculations={}, citations={}, gap_codes={gap["code"]}, blocking_gaps=False
        ),
    )
    assert validation.status == "PARTIAL" and validation.accepted and not validation.rejected
