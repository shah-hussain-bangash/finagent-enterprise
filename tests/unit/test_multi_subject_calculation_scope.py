from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from finagent.agents import prep


def test_multi_subject_case_never_reports_first_subject_as_complete(monkeypatch):
    subjects = ["synthetic-a", "synthetic-b"]
    alert = SimpleNamespace(
        subject_refs=subjects,
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    items = []
    for subject, amount in zip(subjects, ("100.00", "200.00"), strict=True):
        tx = {
            "source_transaction_id": f"txn-{subject}",
            "amount": amount,
            "currency": "AED",
            "direction": "CREDIT",
            "status": "POSTED",
            "channel": "CASH",
            "value_date": "2026-10-01",
        }
        payloads = {
            "CUSTOMER_PROFILE": {
                "profile": {"customer_type": f"type-{subject}", "occupation": f"job-{subject}"}
            },
            "TRANSACTIONS": {"items": [tx]},
            "KYC_DOCUMENT_LIST": {"documents": []},
            "SANCTIONS_SUMMARY": {"summary": {"screening_status": "NO_MATCH"}},
        }
        items.extend(
            SimpleNamespace(source_type=kind, source_ref=subject, content=content)
            for kind, content in payloads.items()
        )
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: items)
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    monkeypatch.setattr(prep, "_checklist", lambda *args: [{"item": "first-subject-only"}])
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert facts.blocking
    assert facts.effective_completeness == "INCOMPLETE"
    assert facts.calcs.values == {}
    assert facts.checklist[0]["state"] == "UNVERIFIED"
    assert facts.checklist[0]["refs"] == ["gap:MULTI_SUBJECT_ANALYSIS_UNSUPPORTED"]
    assert facts.indicators == []
    assert any("multiple subjects" in disclosure.lower() for disclosure in facts.calcs.disclosures)
    assert any(g["code"] == "MULTI_SUBJECT_ANALYSIS_UNSUPPORTED" for g in facts.gaps)
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"
    from finagent.agents.contracts import AgentOutputModel
    from finagent.agents.providers import _aml, _kyc
    from finagent.agents.validation import ValidationContext, validate_output

    minimized = prep.minimized_facts("AG-AML", facts)
    assert all(value is None for value in minimized["customer"].values())
    result = _aml({"facts": minimized, "evidence": {"known_gaps": facts.gaps}})
    assert result["status"] == "PARTIAL"
    kyc_output = _kyc({"facts": prep.minimized_facts("AG-KYC", facts)})
    assert kyc_output["status"] == "PARTIAL"
    report = validate_output(
        AgentOutputModel.model_validate(kyc_output),
        ValidationContext(
            evidence={}, calculations={}, citations={}, gap_codes=facts.gap_codes, blocking_gaps=True
        ),
    )
    assert report.status == "PARTIAL" and report.accepted and not report.rejected
    assert not any(finding["claim_type"] == "DETERMINISTIC_RESULT" for finding in result["findings"])


def test_multi_subject_snapshot_assessment_creates_blocking_gap():
    from datetime import timedelta

    from finagent.database.models import Alert
    from finagent.services.evidence_service.snapshots import compute_gaps

    now = datetime(2026, 12, 1, tzinfo=UTC)
    multi = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-a", "synthetic-b"])
    single = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-a"])
    multi_gaps = compute_gaps(multi, [], now, timedelta(hours=1))
    single_gaps = compute_gaps(single, [], now, timedelta(hours=1))
    assert any(
        g["code"] == "MULTI_SUBJECT_ANALYSIS_UNSUPPORTED" and g["severity"] == "BLOCKING" for g in multi_gaps
    )
    assert not any(g["code"] == "MULTI_SUBJECT_ANALYSIS_UNSUPPORTED" for g in single_gaps)
