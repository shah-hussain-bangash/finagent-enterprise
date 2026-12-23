from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from finagent.agents import prep
from finagent.database.models import Alert, EvidenceItem
from finagent.services.evidence_service.snapshots import compute_gaps


@pytest.mark.parametrize("source", ["CUSTOMER_PROFILE", "KYC_DOCUMENT_LIST", "SANCTIONS_SUMMARY"])
def test_unavailable_required_source_content_creates_blocking_snapshot_gap(source):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type=source,
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == source and g["severity"] == "BLOCKING"
        for g in gaps
    )


@pytest.mark.parametrize("source", ["CUSTOMER_PROFILE", "KYC_DOCUMENT_LIST", "SANCTIONS_SUMMARY"])
def test_unavailable_required_source_blocks_old_complete_snapshot(monkeypatch, source):
    subject = "synthetic-subject"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    item = SimpleNamespace(source_type=source, source_ref=subject, content={})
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
    assert facts.blocking
    assert any(g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == source for g in facts.gaps)
    assert snapshot.gaps == [] and snapshot.completeness_status == "COMPLETE"


@pytest.mark.parametrize(
    ("source", "content"),
    [
        ("CUSTOMER_PROFILE", {"profile": {}}),
        ("KYC_DOCUMENT_LIST", {"documents": []}),
        ("SANCTIONS_SUMMARY", {"summary": {}}),
    ],
)
def test_present_outer_payload_shape_does_not_create_content_unavailable_gap(source, content):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type=source,
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content=content,
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert not any(g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == source for g in gaps)


@pytest.mark.parametrize(
    ("source", "content"),
    [
        ("CUSTOMER_PROFILE", {"profile": None}),
        ("KYC_DOCUMENT_LIST", {"documents": None}),
        ("SANCTIONS_SUMMARY", {"summary": None}),
    ],
)
def test_malformed_required_content_creates_blocking_gap_without_crashing(source, content):
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type=source,
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content=content,
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(
        g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == source and g["severity"] == "BLOCKING"
        for g in gaps
    )


@pytest.mark.parametrize(
    ("source", "content"),
    [
        ("CUSTOMER_PROFILE", {"profile": None}),
        ("KYC_DOCUMENT_LIST", {"documents": None}),
        ("SANCTIONS_SUMMARY", {"summary": None}),
    ],
)
def test_malformed_required_content_stays_blocking_in_real_checklist(monkeypatch, source, content):
    subject = "synthetic-subject"
    alert = SimpleNamespace(
        subject_refs=[subject],
        alert_type="TM_STRUCTURING",
        window_start=datetime(2026, 9, 15, tzinfo=UTC),
        window_end=datetime(2026, 10, 15, tzinfo=UTC),
    )
    snapshot = SimpleNamespace(gaps=[], completeness_status="COMPLETE")
    item = SimpleNamespace(id=uuid4(), source_type=source, source_ref=subject, content=content)
    session = Mock()
    session.execute.return_value.one.return_value = (Mock(), alert)
    session.scalar.return_value = snapshot
    session.scalars.return_value = []
    settings = SimpleNamespace(
        aml_threshold_amount="10000", aml_threshold_currency="AED", aml_threshold_band_pct="10"
    )
    monkeypatch.setattr(prep, "snapshot_items", lambda *args: [item])
    monkeypatch.setattr(prep, "evidence_content", lambda item: item.content)
    facts = prep.prepare(session, uuid4(), uuid4(), uuid4(), settings)
    assert facts.blocking
    assert any(g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == source for g in facts.gaps)


def test_non_object_document_entry_creates_blocking_gap_without_crashing():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    alert = Alert(alert_type="TM_STRUCTURING", subject_refs=["synthetic-subject"])
    item = EvidenceItem(
        source_type="KYC_DOCUMENT_LIST",
        source_ref="synthetic-subject",
        completeness="COMPLETE",
        freshness="FRESH",
        as_of=now,
        content={"documents": [None]},
    )
    gaps = compute_gaps(alert, [item], now, timedelta(hours=1))
    assert any(g["code"] == "SOURCE_INCOMPLETE" and g["source_type"] == "KYC_DOCUMENT_LIST" for g in gaps)
