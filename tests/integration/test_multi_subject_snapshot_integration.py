from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from finagent.agents.prep import prepare
from finagent.database.models import (
    Alert,
    Case,
    EvidenceItem,
    EvidenceItemPayload,
    EvidenceSnapshot,
    EvidenceSnapshotItem,
    Tenant,
)
from finagent.database.session import session_factory, transaction
from finagent.domain.fingerprint import fingerprint
from finagent.services.evidence_service.snapshots import create_snapshot

pytestmark = pytest.mark.integration


def test_multi_subject_snapshot_is_blocked_without_partial_calculations(db_url, make_settings):
    now = datetime.now(UTC)
    tenant_id, case_id, alert_id, snapshot_id = (uuid4() for _ in range(4))
    subjects = ["synthetic-subject-a", "synthetic-subject-b"]
    factory = session_factory(db_url)
    with transaction(factory) as session:
        session.add(
            Tenant(
                id=tenant_id,
                slug=f"multi-subject-{tenant_id}",
                display_name="Synthetic",
                status="ACTIVE",
                is_synthetic=True,
            )
        )
        session.flush()
        session.add(
            Alert(
                id=alert_id,
                tenant_id=tenant_id,
                source_system="synthetic",
                source_alert_id="multi-subject",
                delivery_event_id="multi-subject",
                schema_version="1",
                alert_type="TM_STRUCTURING",
                occurred_at=now,
                source_event_time=now,
                subject_refs=subjects,
                window_start=now - timedelta(days=1),
                window_end=now,
                payload_fingerprint="0" * 64,
            )
        )
        session.flush()
        session.add(
            Case(id=case_id, tenant_id=tenant_id, alert_id=alert_id, status="RECEIVED", queue="synthetic")
        )
        session.flush()
        snapshot = EvidenceSnapshot(
            id=snapshot_id,
            tenant_id=tenant_id,
            case_id=case_id,
            version_no=1,
            content_hash="1" * 64,
            completeness_status="COMPLETE",
            requirements_version="synthetic-v1",
            gaps=[],
            open_conflicts=0,
            created_by="synthetic",
        )
        session.add(snapshot)
        for subject, amount in zip(subjects, ("100.00", "200.00"), strict=True):
            txn = {
                "source_transaction_id": f"txn-{subject}",
                "amount": amount,
                "currency": "AED",
                "direction": "CREDIT",
                "status": "POSTED",
                "channel": "CASH",
                "value_date": now.date().isoformat(),
            }
            payloads = {
                "CUSTOMER_PROFILE": {"profile": {}},
                "TRANSACTIONS": {"items": [txn]},
                "KYC_DOCUMENT_LIST": {"documents": []},
                "SANCTIONS_SUMMARY": {"summary": {"screening_status": "NO_MATCH"}},
            }
            for source, content in payloads.items():
                item = EvidenceItem(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    case_id=case_id,
                    source_type=source,
                    source_ref=subject,
                    version_no=1,
                    status="CURRENT",
                    content=None,
                    content_hash=fingerprint(content),
                    source_system="synthetic",
                    retrieved_at=now,
                    as_of=now,
                    freshness="FRESH",
                    completeness="COMPLETE",
                    classification="CONFIDENTIAL",
                    created_by="synthetic",
                )
                session.add(item)
                session.flush()
                session.add(
                    EvidenceItemPayload(tenant_id=tenant_id, evidence_item_id=item.id, content=content)
                )
                session.add(
                    EvidenceSnapshotItem(
                        tenant_id=tenant_id, snapshot_id=snapshot_id, evidence_item_id=item.id
                    )
                )
        session.flush()
    with transaction(factory) as session:
        facts = prepare(session, tenant_id, case_id, snapshot_id, make_settings())
        assert facts.blocking and facts.effective_completeness == "INCOMPLETE"
        assert facts.calcs.values == {} and facts.indicators == []
        assert facts.checklist[0]["state"] == "UNVERIFIED"
        assert facts.checklist[0]["refs"] == ["gap:MULTI_SUBJECT_ANALYSIS_UNSUPPORTED"]
        assert any(g["code"] == "MULTI_SUBJECT_ANALYSIS_UNSUPPORTED" for g in facts.gaps)
        assert facts.snapshot.completeness_status == "COMPLETE" and facts.snapshot.gaps == []

    with transaction(factory) as session:
        new_snapshot, created = create_snapshot(
            session, tenant_id=tenant_id, case_id=case_id, created_by="synthetic", max_age=timedelta(days=1)
        )
        assert created and new_snapshot.completeness_status == "INCOMPLETE"
        assert any(g["code"] == "MULTI_SUBJECT_ANALYSIS_UNSUPPORTED" for g in new_snapshot.gaps)
