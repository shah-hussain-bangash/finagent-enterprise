"""Completeness, gaps, conflicts and immutable evidence snapshots (FR-015, FR-016, AER-007, AER-010).

Required evidence per alert family is versioned configuration marked SYNTHETIC (the approved
checklist is OPEN, AI-D02). Gaps carry a severity:

* BLOCKING - analysis cannot be presented as complete (missing source, incomplete transaction
  window). The workflow waits for evidence (case BLOCKED, run WAITING_EVIDENCE).
* REVIEW   - disclosed as a limitation (stale source, unreadable or expired document, missing
  required field, pending screening review). Never silently ignored.

Conflicts keep BOTH values with their source references (AER-007). A snapshot is created only when
the evidence set differs from the latest snapshot; snapshot rows are immutable (DB trigger).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from finagent.core.correlation import get_correlation_id
from finagent.database.models import (
    Alert,
    Case,
    EvidenceConflict,
    EvidenceItem,
    EvidenceSnapshot,
    EvidenceSnapshotItem,
    OutboxEvent,
)
from finagent.domain.aml_calculations import fmt
from finagent.domain.fingerprint import fingerprint
from finagent.domain.money import Direction, Money, TxStatus
from finagent.services.audit_service import writer as audit
from finagent.services.evidence_service.items import (
    current_items,
    document_fields,
    evidence_content,
    hydrate_evidence_payloads,
)

BLOCKING, REVIEW = "BLOCKING", "REVIEW"


@dataclass(frozen=True)
class EvidenceRequirement:
    version: str
    sources: tuple[str, ...]
    documents: tuple[str, ...]


_DEFAULT = EvidenceRequirement(
    version="evidence-req-v1-SYNTHETIC",
    sources=("CUSTOMER_PROFILE", "TRANSACTIONS", "KYC_DOCUMENT_LIST", "SANCTIONS_SUMMARY"),
    documents=("PASSPORT", "PROOF_OF_ADDRESS"),
)
REQUIREMENTS: dict[str, EvidenceRequirement] = {"TM_STRUCTURING": _DEFAULT}
COMPARED_FIELDS = ("full_name", "date_of_birth")


def requirement_for(alert_type: str) -> EvidenceRequirement:
    return REQUIREMENTS.get(alert_type, _DEFAULT)


def _gap(code: str, severity: str, source_type: str, source_ref: str | None, detail: str) -> dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "source_type": source_type,
        "source_ref": source_ref,
        "detail": detail,
    }


def _transaction_calculation_fields_available(item: Any) -> bool:
    """Validate fields needed by calculations; this does not verify source truth."""
    if not isinstance(item, dict):
        return False
    try:
        identifier, channel = item["source_transaction_id"], item["channel"]
        amount, currency = item["amount"], item["currency"]
        if not isinstance(identifier, str) or not identifier.strip():
            return False
        if not isinstance(channel, str) or not channel.strip():
            return False
        if isinstance(amount, bool) or not isinstance(amount, (str, int, Decimal)):
            return False
        if not isinstance(currency, str):
            return False
        money = Money(str(amount), currency)
        fmt(money.amount)
        Direction(item["direction"])
        TxStatus(item["status"])
        value_date = item["value_date"]
        if not isinstance(value_date, str):
            return False
        if date.fromisoformat(value_date).isoformat() != value_date:
            return False
    except (KeyError, TypeError, ValueError):
        return False
    return True


def _profile_turnover_available(profile: dict[str, Any]) -> bool:
    """Check a supplied expected turnover without deciding its business meaning."""
    turnover = profile.get("expected_monthly_turnover")
    if turnover is None:
        return True
    if not isinstance(turnover, dict):
        return False
    try:
        amount, currency = turnover["amount"], turnover["currency"]
        if isinstance(amount, bool) or not isinstance(amount, (str, int, Decimal)):
            return False
        if not isinstance(currency, str):
            return False
        money = Money(str(amount), currency)
        fmt(money.amount)
    except (KeyError, TypeError, ValueError):
        return False
    return True


def required_source_content_available(source: str, content: dict[str, Any]) -> bool:
    """Check usable source structure, not the authenticity of source data."""
    shapes = {
        "CUSTOMER_PROFILE": ("profile", dict),
        "TRANSACTIONS": ("items", list),
        "KYC_DOCUMENT_LIST": ("documents", list),
        "SANCTIONS_SUMMARY": ("summary", dict),
    }
    shape = shapes.get(source)
    if shape is None:
        return True
    value = content.get(shape[0])
    if not isinstance(value, shape[1]):
        return False
    if source == "CUSTOMER_PROFILE":
        return isinstance(value, dict) and _profile_turnover_available(value)
    if source == "TRANSACTIONS":
        if "completeness" in content:
            proof = content["completeness"]
            if not isinstance(proof, dict) or proof.get("status") != "COMPLETE":
                return False
            reasons = proof.get("reasons")
            if not isinstance(reasons, list) or reasons:
                return False
            if "pages" in proof or "cursor_completed" in proof:
                if type(proof.get("pages")) is not int or proof["pages"] != 1:
                    return False
                if proof.get("cursor_completed") is not True:
                    return False
            count_fields = ("reported_total", "unique", "fetched", "duplicates_removed")
            if any(field in proof for field in count_fields):
                if any(type(proof.get(field)) is not int or proof[field] < 0 for field in count_fields):
                    return False
                if proof["reported_total"] != len(value) or proof["unique"] != len(value):
                    return False
                if proof["fetched"] != proof["unique"] + proof["duplicates_removed"]:
                    return False
        if not all(_transaction_calculation_fields_available(item) for item in value):
            return False
        transaction_ids = [item["source_transaction_id"] for item in value]
        return len(transaction_ids) == len(set(transaction_ids))
    return not isinstance(value, list) or all(isinstance(item, dict) for item in value)


def _aware_datetime(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None and parsed.utcoffset() is not None else None


def transaction_coverage_proof_supplied(content: dict[str, Any]) -> bool:
    proof = content.get("completeness")
    return isinstance(proof, dict) and all(
        key in proof
        for key in (
            "window_start",
            "window_end",
            "window_semantics",
            "pages",
            "cursor_completed",
            "reported_total",
            "unique",
            "fetched",
            "duplicates_removed",
        )
    )


def transaction_window_matches(content: dict[str, Any], start: datetime, end: datetime) -> bool:
    """Validate supplied window proof against the case; missing legacy proof is not verified."""
    proof = content.get("completeness")
    if not isinstance(proof, dict):
        return True  # outer completeness validation handles malformed supplied metadata
    keys = ("window_start", "window_end", "window_semantics")
    if not any(key in proof for key in keys):
        return True  # compatible legacy evidence; this does not establish coverage
    window_start = _aware_datetime(proof.get("window_start"))
    window_end = _aware_datetime(proof.get("window_end"))
    if (
        window_start is None
        or window_end is None
        or proof.get("window_semantics") != "[from, to)"
        or not isinstance(start, datetime)
        or not isinstance(end, datetime)
        or start.tzinfo is None
        or end.tzinfo is None
        or start.utcoffset() is None
        or end.utcoffset() is None
        or start >= end
        or window_start != start
        or window_end != end
    ):
        return False
    items = content.get("items")
    if not isinstance(items, list):
        return False
    for item in items:
        if not isinstance(item, dict):
            return False
        booking_time = _aware_datetime(item.get("booking_time"))
        if booking_time is None or not start <= booking_time < end:
            return False
    return True


def _incomplete_reasons(content: dict[str, Any]) -> str:
    if "completeness" not in content:
        return "unspecified"
    proof = content["completeness"]
    if not isinstance(proof, dict):
        return "invalid_completeness_metadata"
    reasons = proof.get("reasons", [])
    if not isinstance(reasons, list) or not all(isinstance(reason, str) for reason in reasons):
        return "invalid_completeness_metadata"
    return ",".join(reasons) or "unspecified"


def compute_gaps(
    alert: Alert, items: list[EvidenceItem], now: datetime, max_age: timedelta
) -> list[dict[str, Any]]:
    req = requirement_for(alert.alert_type)
    gaps: list[dict[str, Any]] = []
    if len(alert.subject_refs) > 1:
        gaps.append(
            _gap(
                "MULTI_SUBJECT_ANALYSIS_UNSUPPORTED",
                BLOCKING,
                "TRANSACTIONS",
                None,
                "Multiple subjects require per-subject analysis, which is not yet supported.",
            )
        )
    by_key = {(i.source_type, i.source_ref): i for i in items}
    for subject in alert.subject_refs:
        for source in req.sources:
            item = by_key.get((source, subject))
            if item is None:
                gaps.append(
                    _gap("SOURCE_MISSING", BLOCKING, source, subject, "required source not retrieved")
                )
                continue
            content = evidence_content(item)
            unavailable_content = not required_source_content_available(source, content)
            if not unavailable_content and source == "TRANSACTIONS":
                unavailable_content = not transaction_window_matches(
                    content, alert.window_start, alert.window_end
                )
            if item.completeness == "INCOMPLETE" or unavailable_content:
                reasons = _incomplete_reasons(content)
                if unavailable_content:
                    reasons = f"{reasons},source_content_unavailable"
                gaps.append(
                    _gap("SOURCE_INCOMPLETE", BLOCKING, source, subject, f"incomplete retrieval: {reasons}")
                )
            elif source == "TRANSACTIONS" and not transaction_coverage_proof_supplied(content):
                gaps.append(
                    _gap(
                        "TRANSACTION_WINDOW_UNVERIFIED",
                        REVIEW,
                        source,
                        subject,
                        "Transaction window coverage is unverified because "
                        "saved coverage proof is incomplete.",
                    )
                )
            if item.as_of is not None and item.as_of > now:
                gaps.append(
                    _gap(
                        "SOURCE_FUTURE_TIMESTAMP",
                        REVIEW,
                        source,
                        subject,
                        "source timestamp is later than evidence evaluation time",
                    )
                )
            elif item.freshness == "UNKNOWN":
                gaps.append(
                    _gap("SOURCE_FRESHNESS_UNKNOWN", REVIEW, source, subject, "source freshness is unknown")
                )
            if item.freshness == "STALE" or (item.as_of is not None and now - item.as_of > max_age):
                gaps.append(_gap("SOURCE_STALE", REVIEW, source, subject, "source data older than threshold"))
        kyc = by_key.get(("KYC_DOCUMENT_LIST", subject))
        kyc_documents = evidence_content(kyc).get("documents") if kyc else None
        for doc in kyc_documents if isinstance(kyc_documents, list) else []:
            if not isinstance(doc, dict):
                continue
            if doc.get("status") not in ("VERIFIED", "CURRENT"):
                detail = f"{doc.get('document_type')} status {doc.get('status')}"
                gaps.append(_gap("KYC_DOCUMENT_NOT_CURRENT", REVIEW, "KYC_DOCUMENT_LIST", subject, detail))
        sanctions = by_key.get(("SANCTIONS_SUMMARY", subject))
        summary = evidence_content(sanctions).get("summary") if sanctions else None
        status = summary.get("screening_status") if isinstance(summary, dict) else None
        if sanctions is not None and status != "NO_MATCH":
            display_status = status if isinstance(status, str) and status else "unavailable"
            gaps.append(
                _gap(
                    "SCREENING_NOT_RESOLVED",
                    REVIEW,
                    "SANCTIONS_SUMMARY",
                    subject,
                    f"screening status {display_status}; resolution is outside platform authority",
                )
            )
    docs = [i for i in items if i.source_type == "DOCUMENT_EXTRACTION"]
    for doc_type in req.documents:
        typed = [d for d in docs if evidence_content(d).get("document_type") == doc_type]
        if not typed:
            gaps.append(
                _gap("DOCUMENT_MISSING", REVIEW, "DOCUMENT_EXTRACTION", None, f"no {doc_type} document")
            )
    for d in docs:
        if evidence_content(d).get("status") != "PARSED":
            gaps.append(
                _gap(
                    "DOCUMENT_NOT_READABLE",
                    REVIEW,
                    "DOCUMENT_EXTRACTION",
                    d.source_ref,
                    f"{evidence_content(d).get('document_type')} "
                    f"processing status {evidence_content(d).get('status')}",
                )
            )
        fields = document_fields(evidence_content(d))
        if fields is None:
            gaps.append(
                _gap(
                    "DOCUMENT_FIELDS_UNAVAILABLE",
                    REVIEW,
                    "DOCUMENT_EXTRACTION",
                    d.source_ref,
                    "Saved document field records are unavailable or malformed; review is required.",
                )
            )
        elif any(field.get("validation_status") == "CONFLICTING" for field in fields):
            gaps.append(
                _gap(
                    "DOCUMENT_FIELDS_CONFLICTING",
                    REVIEW,
                    "DOCUMENT_EXTRACTION",
                    d.source_ref,
                    "Conflicting values in saved document fields require human review.",
                )
            )
        if fields is not None and any(field.get("validation_status") == "INVALID_FORMAT" for field in fields):
            gaps.append(
                _gap(
                    "DOCUMENT_FIELDS_INVALID_FORMAT",
                    REVIEW,
                    "DOCUMENT_EXTRACTION",
                    d.source_ref,
                    "Invalid formats in saved document fields require human review.",
                )
            )
        for f in fields or []:
            if f.get("value_state") in ("MISSING", "EXTRACTION_FAILED"):
                gaps.append(
                    _gap(
                        "REQUIRED_FIELD_MISSING",
                        REVIEW,
                        "DOCUMENT_EXTRACTION",
                        d.source_ref,
                        f"{evidence_content(d).get('document_type')}.{f.get('field_key')} "
                        f"{f.get('value_state')}",
                    )
                )
    return gaps


def _norm(value: Any) -> str:
    return " ".join(str(value or "").split()).casefold()


def detect_conflicts(
    session: Session, tenant_id: uuid.UUID, case_id: uuid.UUID, items: list[EvidenceItem]
) -> None:
    """Create OPEN conflicts for differing values; retire conflicts whose items were superseded.
    A resolution carries over when the same values reappear in re-versioned items."""
    current_ids = {i.id for i in items}
    for old in session.scalars(
        select(EvidenceConflict).where(
            EvidenceConflict.tenant_id == tenant_id,
            EvidenceConflict.case_id == case_id,
            EvidenceConflict.status != "SUPERSEDED",
        )
    ):
        if old.item_a_id not in current_ids or old.item_b_id not in current_ids:
            old.status = "SUPERSEDED"
    session.flush()
    profiles = {i.source_ref: i for i in items if i.source_type == "CUSTOMER_PROFILE"}
    for doc in (i for i in items if i.source_type == "DOCUMENT_EXTRACTION"):
        owner = evidence_content(doc).get("customer_ref")
        profile = (
            profiles.get(owner) if owner else (next(iter(profiles.values())) if len(profiles) == 1 else None)
        )
        if profile is None:
            continue
        values = evidence_content(profile).get("profile")
        values = values if isinstance(values, dict) else {}
        for f in document_fields(evidence_content(doc)) or []:
            key = f.get("field_key")
            if key not in COMPARED_FIELDS or f.get("value_state") != "PRESENT" or values.get(key) is None:
                continue
            if _norm(values.get(key)) == _norm(f.get("value")):
                continue
            exists = session.scalar(
                select(EvidenceConflict.id).where(
                    EvidenceConflict.tenant_id == tenant_id,
                    EvidenceConflict.case_id == case_id,
                    EvidenceConflict.field_key == key,
                    EvidenceConflict.item_a_id == profile.id,
                    EvidenceConflict.item_b_id == doc.id,
                )
            )
            if exists is not None:
                continue
            value_a, value_b = str(values.get(key))[:300], str(f.get("value"))[:300]
            prior = session.scalar(
                select(EvidenceConflict)
                .where(
                    EvidenceConflict.tenant_id == tenant_id,
                    EvidenceConflict.case_id == case_id,
                    EvidenceConflict.field_key == key,
                    EvidenceConflict.value_a == value_a,
                    EvidenceConflict.value_b == value_b,
                    EvidenceConflict.resolution.is_not(None),
                )
                .order_by(EvidenceConflict.created_at.desc())
                .limit(1)
            )
            conflict = EvidenceConflict(
                tenant_id=tenant_id,
                case_id=case_id,
                field_key=key,
                item_a_id=profile.id,
                item_b_id=doc.id,
                value_a=value_a,
                value_b=value_b,
                status="OPEN",
            )
            if prior is not None:  # same values already resolved: keep the analyst's recorded reason
                conflict.status, conflict.resolution = "RESOLVED", prior.resolution
                conflict.rationale = f"carried over from conflict {prior.id}: {prior.rationale}"[:1000]
                conflict.resolved_by, conflict.resolved_at = prior.resolved_by, prior.resolved_at
            session.add(conflict)
    session.flush()


def latest_snapshot(session: Session, tenant_id: uuid.UUID, case_id: uuid.UUID) -> EvidenceSnapshot | None:
    return session.scalar(
        select(EvidenceSnapshot)
        .where(EvidenceSnapshot.tenant_id == tenant_id, EvidenceSnapshot.case_id == case_id)
        .order_by(EvidenceSnapshot.version_no.desc())
        .limit(1)
    )


def conflicts_for(session: Session, tenant_id: uuid.UUID, case_id: uuid.UUID) -> list[EvidenceConflict]:
    return list(
        session.scalars(
            select(EvidenceConflict)
            .where(
                EvidenceConflict.tenant_id == tenant_id,
                EvidenceConflict.case_id == case_id,
                EvidenceConflict.status != "SUPERSEDED",
            )
            .order_by(EvidenceConflict.created_at)
        )
    )


def create_snapshot(
    session: Session,
    *,
    tenant_id: uuid.UUID,
    case_id: uuid.UUID,
    created_by: str,
    max_age: timedelta,
    run_id: uuid.UUID | None = None,
    actor_principal_id: uuid.UUID | None = None,
    actor_kind: str = "SYSTEM",
) -> tuple[EvidenceSnapshot, bool]:
    """Freeze the current evidence set. Returns (snapshot, created)."""
    row = session.execute(
        select(Case, Alert)
        .join(Alert, and_(Alert.tenant_id == Case.tenant_id, Alert.id == Case.alert_id))
        .where(Case.tenant_id == tenant_id, Case.id == case_id)
        .with_for_update(of=Case)
    ).one()
    _case, alert = row
    items = current_items(session, tenant_id, case_id)
    detect_conflicts(session, tenant_id, case_id, items)
    conflicts = conflicts_for(session, tenant_id, case_id)
    open_conflicts = sum(1 for c in conflicts if c.status == "OPEN")
    gaps = compute_gaps(alert, items, datetime.now(UTC), max_age)
    req = requirement_for(alert.alert_type)
    if open_conflicts:
        status = "CONFLICTED"
    elif any(g["severity"] == BLOCKING for g in gaps):
        status = "INCOMPLETE"
    else:
        status = "COMPLETE"
    digest = fingerprint(
        {
            "items": sorted([str(i.id), i.content_hash] for i in items),
            "conflicts": sorted([str(c.id), c.status, c.resolution or ""] for c in conflicts),
            "gaps": sorted(g["code"] + "|" + str(g["source_ref"]) + "|" + g["detail"] for g in gaps),
            "requirements": req.version,
        }
    )
    latest = latest_snapshot(session, tenant_id, case_id)
    if latest is not None and latest.content_hash == digest:
        return latest, False
    snapshot = EvidenceSnapshot(
        tenant_id=tenant_id,
        case_id=case_id,
        version_no=(latest.version_no + 1) if latest else 1,
        content_hash=digest,
        completeness_status=status,
        requirements_version=req.version,
        gaps=gaps,
        open_conflicts=open_conflicts,
        run_id=run_id,
        created_by=created_by,
    )
    session.add(snapshot)
    session.flush()
    for item in items:
        session.add(
            EvidenceSnapshotItem(tenant_id=tenant_id, snapshot_id=snapshot.id, evidence_item_id=item.id)
        )
    audit.record(
        session,
        tenant_id=tenant_id,
        action="EVIDENCE_SNAPSHOT_CREATED",
        object_type="evidence_snapshot",
        object_id=str(snapshot.id),
        outcome="SUCCESS",
        actor_principal_id=actor_principal_id,
        actor_kind=actor_kind,
        case_id=case_id,
        details={
            "version_no": snapshot.version_no,
            "items": len(items),
            "completeness": status,
            "gaps": len(gaps),
            "open_conflicts": open_conflicts,
            "content_hash": digest,
        },
    )
    session.add(
        OutboxEvent(
            tenant_id=tenant_id,
            event_type="evidence.snapshot_created.v1",
            schema_version="1",
            resource_id=str(snapshot.id),
            correlation_id=get_correlation_id(),
            payload={"case_id": str(case_id), "snapshot_id": str(snapshot.id), "completeness": status},
        )
    )
    session.flush()
    return snapshot, True


def snapshot_items(session: Session, tenant_id: uuid.UUID, snapshot_id: uuid.UUID) -> list[EvidenceItem]:
    items = list(
        session.scalars(
            select(EvidenceItem)
            .join(
                EvidenceSnapshotItem,
                and_(
                    EvidenceSnapshotItem.tenant_id == EvidenceItem.tenant_id,
                    EvidenceSnapshotItem.evidence_item_id == EvidenceItem.id,
                ),
            )
            .where(
                EvidenceSnapshotItem.tenant_id == tenant_id, EvidenceSnapshotItem.snapshot_id == snapshot_id
            )
            .order_by(EvidenceItem.source_type, EvidenceItem.source_ref)
        )
    )
    return hydrate_evidence_payloads(session, items)


def snapshot_count(session: Session, tenant_id: uuid.UUID, case_id: uuid.UUID) -> int:
    return int(
        session.scalar(
            select(func.count()).where(
                EvidenceSnapshot.tenant_id == tenant_id, EvidenceSnapshot.case_id == case_id
            )
        )
        or 0
    )
