"""Deterministic preparation of capability inputs from an immutable evidence snapshot.

Everything here is application logic, not a model: the KYC checklist evaluation (AER-006/007), the
AML calculations and indicators (AER-009), document summaries (AER-017) and context minimization per
capability (prompt §11). Checklist and indicator rules are SYNTHETIC v0 (AI-D02 OPEN).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from finagent.core.config import Settings
from finagent.database.models import Alert, Case, EvidenceConflict, EvidenceItem, EvidenceSnapshot
from finagent.domain.aml_calculations import CalcSet, Threshold, compute
from finagent.domain.money import CalculationLimitError
from finagent.services.evidence_service.items import document_fields, evidence_content
from finagent.services.evidence_service.snapshots import (
    required_source_content_available,
    requirement_for,
    snapshot_items,
    transaction_coverage_proof_supplied,
    transaction_window_matches,
)

CHECKLIST_VERSION = "kyc-checklist-0.1-SYNTHETIC"
KYC_SELECTION_VERSION = "kyc-document-selection-0.1-SYNTHETIC"
INDICATOR_VERSION = "aml-indicators-0.1-SYNTHETIC"
POA_MAX_AGE_DAYS = 90  # SYNTHETIC policy pol-kyc-refresh s3; the approved rule is AI-D02
KYC_REVIEW_MAX_DAYS = 365


@dataclass
class CaseFacts:
    tenant_id: uuid.UUID
    case: Case
    alert: Alert
    snapshot: EvidenceSnapshot
    items: list[EvidenceItem]
    calcs: CalcSet
    checklist: list[dict[str, Any]] = field(default_factory=list)
    indicators: list[dict[str, Any]] = field(default_factory=list)
    documents: list[dict[str, Any]] = field(default_factory=list)
    checklist_numbers: set[Decimal] = field(default_factory=set)
    document_selection: dict[str, Any] | None = None
    runtime_gaps: list[dict[str, Any]] = field(default_factory=list)

    def ref(self, item: EvidenceItem) -> str:
        return f"ev:{item.id}"

    @property
    def evidence_map(self) -> dict[str, dict[str, Any]]:
        return {str(i.id): evidence_content(i) for i in self.items}

    @property
    def gaps(self) -> list[dict[str, Any]]:
        return [*self.snapshot.gaps, *self.runtime_gaps]

    @property
    def gap_codes(self) -> set[str]:
        return {g["code"] for g in self.gaps}

    @property
    def blocking(self) -> bool:
        return (
            any(g["severity"] == "BLOCKING" for g in self.gaps)
            or self.snapshot.completeness_status == "INCOMPLETE"
        )

    @property
    def effective_completeness(self) -> str:
        return "INCOMPLETE" if self.blocking else self.snapshot.completeness_status


def _first(items: list[EvidenceItem], source_type: str, ref: str | None = None) -> EvidenceItem | None:
    return next(
        (i for i in items if i.source_type == source_type and (ref is None or i.source_ref == ref)), None
    )


def _marked_incomplete(item: EvidenceItem | None) -> bool:
    return item is not None and getattr(item, "completeness", None) == "INCOMPLETE"


def _parse_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _doc_field(doc: EvidenceItem, key: str) -> dict[str, Any] | None:
    return next(
        (
            f
            for f in document_fields(evidence_content(doc)) or []
            if f.get("field_key") == key and f.get("value_state") == "PRESENT"
        ),
        None,
    )


def _identity_comparison(profile: EvidenceItem | None, passport: EvidenceItem | None) -> str:
    """Compare present identity fields without asserting document authenticity."""
    if profile is None or passport is None or evidence_content(passport).get("status") != "PARSED":
        return "UNAVAILABLE"
    values = evidence_content(profile).get("profile")
    if not isinstance(values, dict):
        return "UNAVAILABLE"
    fields = document_fields(evidence_content(passport))
    if fields is None:
        return "UNAVAILABLE"
    for key in ("full_name", "date_of_birth"):
        matches = [field for field in fields if field.get("field_key") == key]
        if (
            len(matches) != 1
            or matches[0].get("value_state") != "PRESENT"
            or matches[0].get("validation_status") not in ("VALID", "UNVERIFIED")
        ):
            return "UNAVAILABLE"
        left, right = values.get(key), matches[0].get("value")
        if not isinstance(left, str) or not left.strip() or not isinstance(right, str) or not right.strip():
            return "UNAVAILABLE"
        if key == "date_of_birth" and (_parse_date(left) is None or _parse_date(right) is None):
            return "UNAVAILABLE"
        if " ".join(left.split()).casefold() != " ".join(right.split()).casefold():
            return "DIFFERENT"
    return "MATCH"


def _select_document(
    docs: list[EvidenceItem], kind: str, subject: str | None, *, single_subject: bool, today: date
) -> EvidenceItem | None:
    """Choose usable evidence, never whichever UUID happens to sort first.

    Unscoped case uploads can be considered only for a single-subject case. All
    documents remain in the snapshot and capability inputs, including failures;
    this selection does not resolve conflicts or verify a document's authenticity.
    """
    key = "expiry_date" if kind == "PASSPORT" else "issue_date"

    def rank(doc: EvidenceItem) -> tuple[bool, bool, int, str, str]:
        content = evidence_content(doc)
        parsed = content.get("status") == "PARSED"
        field = _doc_field(doc, key) if parsed else None
        value = _parse_date(field.get("value")) if field else None
        valid = bool(field and field.get("validation_status") == "VALID" and value is not None)
        if kind == "PROOF_OF_ADDRESS" and value is not None and value > today:
            valid = False
        return (
            parsed,
            valid,
            value.toordinal() if valid and value is not None else 0,
            doc.source_ref,
            str(doc.id),
        )

    candidates = []
    for doc in docs:
        content = evidence_content(doc)
        owner = content.get("customer_ref")
        if content.get("document_type") != kind:
            continue
        if subject is None or (owner != subject and not (owner is None and single_subject)):
            continue
        candidates.append(doc)
    return max(candidates, key=rank, default=None)


def _checklist(facts: CaseFacts, conflicts: list[EvidenceConflict], today: date) -> list[dict[str, Any]]:
    items, out = facts.items, []
    subject = facts.alert.subject_refs[0] if facts.alert.subject_refs else None
    profile = _first(items, "CUSTOMER_PROFILE", subject)
    kyc_list = _first(items, "KYC_DOCUMENT_LIST", subject)
    docs = [i for i in items if i.source_type == "DOCUMENT_EXTRACTION"]

    def doc_of(kind: str) -> EvidenceItem | None:
        return _select_document(
            docs, kind, subject, single_subject=len(facts.alert.subject_refs) == 1, today=today
        )

    def add(item: str, state: str, detail: str, refs: list[str]) -> None:
        out.append({"item": item, "state": state, "detail": detail, "refs": refs})

    passport = doc_of("PASSPORT")
    if passport is None:
        add("IDENTITY_DOCUMENT", "MISSING", "no identity document in the snapshot", [])
    elif evidence_content(passport).get("status") != "PARSED":
        add(
            "IDENTITY_DOCUMENT",
            "UNVERIFIED",
            f"identity document not readable ({evidence_content(passport).get('status')})",
            [facts.ref(passport)],
        )
    else:
        expiry = _doc_field(passport, "expiry_date")
        exp_date = _parse_date(expiry["value"]) if expiry else None
        if exp_date is None:
            add(
                "IDENTITY_DOCUMENT",
                "UNVERIFIED",
                "identity document expiry date not extracted",
                [facts.ref(passport)],
            )
        elif expiry is None or expiry.get("validation_status") != "VALID":
            add(
                "IDENTITY_DOCUMENT",
                "UNVERIFIED",
                "identity document expiry date is not validated",
                [facts.ref(passport)],
            )
        elif exp_date < today:
            add(
                "IDENTITY_DOCUMENT",
                "MISSING",
                f"identity document expired on {exp_date.isoformat()}",
                [facts.ref(passport)],
            )
        else:
            add(
                "IDENTITY_DOCUMENT",
                "PRESENT",
                f"identity document valid until {exp_date.isoformat()}",
                [facts.ref(passport)],
            )
    poa = doc_of("PROOF_OF_ADDRESS")
    # Record precisely the candidates used for this checklist. An absent candidate and an
    # unreadable selected candidate remain distinct; selection does not establish validity.
    facts.document_selection = {
        "rule_version": KYC_SELECTION_VERSION,
        "review_date": today.isoformat(),
        "basis": "Subject-scoped candidates ranked by parsed status, valid date and deterministic "
        "tie-breakers.",
        "items": [
            {
                "document_type": kind,
                "selection": "SELECTED" if doc is not None else "NO_CANDIDATE",
                "evidence_ref": facts.ref(doc) if doc is not None else None,
                "source_ref": doc.source_ref if doc is not None else None,
                "processing_status": evidence_content(doc).get("status") if doc is not None else None,
            }
            for kind, doc in (("PASSPORT", passport), ("PROOF_OF_ADDRESS", poa))
        ],
    }
    kyc_documents = evidence_content(kyc_list).get("documents") if kyc_list else None
    source_poa = next(
        (
            d
            for d in (kyc_documents if isinstance(kyc_documents, list) else [])
            if isinstance(d, dict) and d.get("document_type") == "PROOF_OF_ADDRESS"
        ),
        None,
    )
    refs = [facts.ref(x) for x in (poa, kyc_list) if x is not None]
    issue_field = _doc_field(poa, "issue_date") if poa is not None else None
    issued = _parse_date(issue_field["value"]) if issue_field else None
    if poa is None and source_poa is None:
        add("PROOF_OF_ADDRESS", "MISSING", "no proof of address", refs)
    elif source_poa is not None and source_poa.get("status") not in ("VERIFIED", "CURRENT"):
        add(
            "PROOF_OF_ADDRESS",
            "MISSING",
            f"source status {source_poa.get('status')}; a current proof of address is needed",
            refs,
        )
    elif (
        poa is None
        or issued is None
        or evidence_content(poa).get("status") != "PARSED"
        or issue_field is None
        or issue_field.get("validation_status") != "VALID"
    ):
        add("PROOF_OF_ADDRESS", "UNVERIFIED", "issue date not extracted", refs)
    elif issued > today:
        add("PROOF_OF_ADDRESS", "UNVERIFIED", "issue date is after the review date", refs)
    else:
        age = (today - issued).days
        facts.checklist_numbers.add(Decimal(age))
        state = "PRESENT" if age <= POA_MAX_AGE_DAYS else "MISSING"
        add(
            "PROOF_OF_ADDRESS",
            state,
            f"issued {issued.isoformat()} ({age} days before the review date)",
            refs,
        )
    open_c = [c for c in conflicts if c.status == "OPEN"]
    if open_c:
        add(
            "IDENTITY_DATA_CONSISTENCY",
            "CONFLICTING",
            "differing values between sources for: " + ", ".join(sorted({c.field_key for c in open_c})),
            sorted({f"ev:{c.item_a_id}" for c in open_c} | {f"ev:{c.item_b_id}" for c in open_c}),
        )
    elif _identity_comparison(profile, passport) == "MATCH":
        add(
            "IDENTITY_DATA_CONSISTENCY",
            "PRESENT",
            "profile and passport name and date of birth match; authenticity is not verified",
            [facts.ref(item) for item in (profile, passport) if item is not None],
        )
    else:
        refs = [facts.ref(item) for item in (profile, passport) if item is not None]
        add(
            "IDENTITY_DATA_CONSISTENCY",
            "UNVERIFIED",
            "identity fields are unavailable or differ; review recorded conflicts",
            refs,
        )
    p = evidence_content(profile).get("profile") if profile else None
    p = p if isinstance(p, dict) else {}
    last = _parse_date(p.get("kyc_last_review"))
    if profile is None:
        add("KYC_REVIEW_CURRENT", "MISSING", "customer profile not retrieved", [])
    elif p.get("kyc_status") == "CURRENT" and last is not None and last > today:
        add(
            "KYC_REVIEW_CURRENT",
            "UNVERIFIED",
            f"last KYC review date {last.isoformat()} is after the review date",
            [facts.ref(profile)],
        )
    elif p.get("kyc_status") == "CURRENT" and last is not None and (today - last).days <= KYC_REVIEW_MAX_DAYS:
        add(
            "KYC_REVIEW_CURRENT",
            "PRESENT",
            f"KYC status CURRENT, last review {last.isoformat()}",
            [facts.ref(profile)],
        )
    else:
        add(
            "KYC_REVIEW_CURRENT",
            "MISSING",
            f"KYC status {p.get('kyc_status')}, last review {p.get('kyc_last_review')}",
            [facts.ref(profile)],
        )
    sanctions = _first(items, "SANCTIONS_SUMMARY", subject)
    summary = evidence_content(sanctions).get("summary") if sanctions else None
    s_status = summary.get("screening_status") if isinstance(summary, dict) else None
    if sanctions is None:
        add("SANCTIONS_SCREENING", "MISSING", "screening summary not retrieved", [])
    elif s_status == "NO_MATCH":
        add("SANCTIONS_SCREENING", "PRESENT", "screening summary reports no match", [facts.ref(sanctions)])
    else:
        add(
            "SANCTIONS_SCREENING",
            "UNVERIFIED",
            f"screening status {s_status}; resolution is outside platform authority",
            [facts.ref(sanctions)],
        )
    tax_value = p.get("tax_residency") if profile else None
    tax = tax_value if isinstance(tax_value, dict) else {}
    if tax.get("state") == "PRESENT":
        add(
            "TAX_RESIDENCY",
            "PRESENT",
            "tax residency recorded at source",
            [facts.ref(profile)] if profile else [],
        )
    else:
        add(
            "TAX_RESIDENCY",
            "UNVERIFIED",
            f"tax residency {str(tax.get('state', 'UNKNOWN')).lower()} at source",
            [facts.ref(profile)] if profile else [],
        )
    return out


def _indicators(calcs: CalcSet, threshold: Threshold, settings: Settings) -> list[dict[str, Any]]:
    v = calcs.values
    out = []
    count = int(v["cash_below_threshold_count"].value) if "cash_below_threshold_count" in v else 0
    days = int(v["cash_below_threshold_days"].value) if "cash_below_threshold_days" in v else 0
    out.append(
        {
            "indicator_id": "STRUCTURING_PATTERN",
            "label": "Repeated cash deposits just below the SYNTHETIC reporting threshold",
            "observed": count >= 3 and days >= 3,
            "calc_refs": [
                "cash_below_threshold_count",
                f"cash_below_threshold_total_{threshold.currency}",
                "cash_below_threshold_days",
            ],
        }
    )
    ratio = v.get(f"credit_to_expected_ratio_{threshold.currency}")
    out.append(
        {
            "indicator_id": "TURNOVER_ABOVE_EXPECTED",
            "label": "Posted credits well above the expected monthly turnover",
            "observed": ratio is not None and Decimal(ratio.value) > Decimal("1.5"),
            "calc_refs": [f"credit_to_expected_ratio_{threshold.currency}"] if ratio else [],
        }
    )
    largest = v.get(f"largest_posted_debit_{threshold.currency}")
    out.append(
        {
            "indicator_id": "LARGE_OUTGOING_TRANSFER",
            "label": "A posted debit at or above the SYNTHETIC threshold (source-signed)",
            "observed": largest is not None and Decimal(largest.value) >= threshold.amount,
            "calc_refs": [f"largest_posted_debit_{threshold.currency}"] if largest else [],
        }
    )
    return out


def threshold_of(settings: Settings) -> Threshold:
    return Threshold(
        Decimal(settings.aml_threshold_amount),
        settings.aml_threshold_currency,
        Decimal(settings.aml_threshold_band_pct),
    )


def prepare(
    session: Session, tenant_id: uuid.UUID, case_id: uuid.UUID, snapshot_id: uuid.UUID, settings: Settings
) -> CaseFacts:
    row = session.execute(
        select(Case, Alert)
        .join(Alert, and_(Alert.tenant_id == Case.tenant_id, Alert.id == Case.alert_id))
        .where(Case.tenant_id == tenant_id, Case.id == case_id)
    ).one()
    case, alert = row
    snapshot = session.scalar(
        select(EvidenceSnapshot).where(
            EvidenceSnapshot.tenant_id == tenant_id,
            EvidenceSnapshot.case_id == case_id,
            EvidenceSnapshot.id == snapshot_id,
        )
    )
    if snapshot is None:
        raise ValueError("snapshot does not belong to this case")
    items = snapshot_items(session, tenant_id, snapshot_id)
    subject = alert.subject_refs[0] if alert.subject_refs else None
    txn = _first(items, "TRANSACTIONS", subject)
    profile = _first(items, "CUSTOMER_PROFILE", subject)
    threshold = threshold_of(settings)
    profile_data = evidence_content(profile).get("profile") if profile else None
    txn_items = evidence_content(txn).get("items") if txn is not None else None
    multi_subject = len(alert.subject_refs) > 1
    calculation_limited = False
    if multi_subject:
        calcs = CalcSet(disclosures=["Multiple subjects: per-subject analysis is not yet supported."])
    elif txn is None:
        calcs = CalcSet(disclosures=["No transaction evidence in the snapshot: totals are not computed."])
    elif (
        _marked_incomplete(txn)
        or not required_source_content_available("TRANSACTIONS", evidence_content(txn))
        or not transaction_window_matches(evidence_content(txn), alert.window_start, alert.window_end)
    ):
        calcs = CalcSet(disclosures=["Transaction evidence content is unavailable: totals are not computed."])
    elif profile is not None and (
        _marked_incomplete(profile)
        or not required_source_content_available("CUSTOMER_PROFILE", evidence_content(profile))
    ):
        calcs = CalcSet(disclosures=["Customer profile content is unavailable: totals are not computed."])
    else:
        try:
            calcs = compute(
                cast(list[dict[str, Any]], txn_items),
                threshold=threshold,
                window_start=alert.window_start,
                window_end=alert.window_end,
                expected_turnover=profile_data.get("expected_monthly_turnover")
                if isinstance(profile_data, dict)
                else None,
            )
        except CalculationLimitError:
            calculation_limited = True
            calcs = CalcSet(disclosures=["Calculations exceed supported precision and were not computed."])
    facts = CaseFacts(tenant_id, case, alert, snapshot, items, calcs)
    if calculation_limited:
        facts.runtime_gaps.append(
            {
                "code": "CALCULATION_UNAVAILABLE",
                "severity": "BLOCKING",
                "source_type": "CALCULATION",
                "source_ref": subject,
                "detail": "Calculations exceed supported precision and require review.",
            }
        )
    if multi_subject and not any(
        g.get("code") == "MULTI_SUBJECT_ANALYSIS_UNSUPPORTED" and g.get("severity") == "BLOCKING"
        for g in snapshot.gaps
    ):
        facts.runtime_gaps.append(
            {
                "code": "MULTI_SUBJECT_ANALYSIS_UNSUPPORTED",
                "severity": "BLOCKING",
                "source_type": "TRANSACTIONS",
                "source_ref": None,
                "detail": "Multiple subjects require per-subject analysis, which is not yet supported.",
            }
        )
    required_sources = requirement_for(alert.alert_type).sources
    for subject_ref in alert.subject_refs:
        for source_type in required_sources:
            if _first(items, source_type, subject_ref) is not None:
                continue
            if any(
                gap.get("code") == "SOURCE_MISSING"
                and gap.get("source_type") == source_type
                and gap.get("source_ref") == subject_ref
                and gap.get("severity") == "BLOCKING"
                for gap in snapshot.gaps
            ):
                continue
            facts.runtime_gaps.append(
                {
                    "code": "SOURCE_MISSING",
                    "severity": "BLOCKING",
                    "source_type": source_type,
                    "source_ref": subject_ref,
                    "detail": "required source is unavailable during agent preparation",
                }
            )
    for item in items:
        if item.source_type not in required_sources or (
            alert.subject_refs and item.source_ref not in alert.subject_refs
        ):
            continue
        available = not _marked_incomplete(item) and required_source_content_available(
            item.source_type, evidence_content(item)
        )
        if available and item.source_type == "TRANSACTIONS":
            available = transaction_window_matches(
                evidence_content(item), alert.window_start, alert.window_end
            )
        if available:
            if (
                item.source_type == "TRANSACTIONS"
                and not transaction_coverage_proof_supplied(evidence_content(item))
                and not any(
                    g.get("code") == "TRANSACTION_WINDOW_UNVERIFIED"
                    and g.get("source_ref") == item.source_ref
                    for g in snapshot.gaps
                )
            ):
                facts.runtime_gaps.append(
                    {
                        "code": "TRANSACTION_WINDOW_UNVERIFIED",
                        "severity": "REVIEW",
                        "source_type": "TRANSACTIONS",
                        "source_ref": item.source_ref,
                        "detail": "Transaction window coverage is unverified because "
                        "saved coverage proof is incomplete.",
                    }
                )
            continue
        if any(
            g.get("code") == "SOURCE_INCOMPLETE"
            and g.get("source_type") == item.source_type
            and g.get("source_ref") == item.source_ref
            and g.get("severity") == "BLOCKING"
            for g in snapshot.gaps
        ):
            continue
        facts.runtime_gaps.append(
            {
                "code": "SOURCE_INCOMPLETE",
                "severity": "BLOCKING",
                "source_type": item.source_type,
                "source_ref": item.source_ref,
                "detail": f"{item.source_type} source is incomplete or evidence content is unavailable",
            }
        )
    for item in items:
        if item.source_type != "DOCUMENT_EXTRACTION" or document_fields(evidence_content(item)) is not None:
            continue
        if any(
            g.get("code") == "DOCUMENT_FIELDS_UNAVAILABLE" and g.get("source_ref") == item.source_ref
            for g in snapshot.gaps
        ):
            continue
        facts.runtime_gaps.append(
            {
                "code": "DOCUMENT_FIELDS_UNAVAILABLE",
                "severity": "REVIEW",
                "source_type": "DOCUMENT_EXTRACTION",
                "source_ref": item.source_ref,
                "detail": "Saved document field records are unavailable or malformed; review is required.",
            }
        )
    for item in items:
        if item.source_type != "DOCUMENT_EXTRACTION":
            continue
        conflict_fields = document_fields(evidence_content(item)) or []
        if any(field.get("validation_status") == "CONFLICTING" for field in conflict_fields) and not any(
            gap.get("code") == "DOCUMENT_FIELDS_CONFLICTING" and gap.get("source_ref") == item.source_ref
            for gap in snapshot.gaps
        ):
            facts.runtime_gaps.append(
                {
                    "code": "DOCUMENT_FIELDS_CONFLICTING",
                    "severity": "REVIEW",
                    "source_type": "DOCUMENT_EXTRACTION",
                    "source_ref": item.source_ref,
                    "detail": "Conflicting values in saved document fields require human review.",
                }
            )
        if any(field.get("validation_status") == "INVALID_FORMAT" for field in conflict_fields) and not any(
            gap.get("code") == "DOCUMENT_FIELDS_INVALID_FORMAT" and gap.get("source_ref") == item.source_ref
            for gap in snapshot.gaps
        ):
            facts.runtime_gaps.append(
                {
                    "code": "DOCUMENT_FIELDS_INVALID_FORMAT",
                    "severity": "REVIEW",
                    "source_type": "DOCUMENT_EXTRACTION",
                    "source_ref": item.source_ref,
                    "detail": "Invalid formats in saved document fields require human review.",
                }
            )
    conflicts = list(
        session.scalars(
            select(EvidenceConflict).where(
                EvidenceConflict.tenant_id == tenant_id,
                EvidenceConflict.case_id == case_id,
                EvidenceConflict.status != "SUPERSEDED",
            )
        )
    )
    kyc_sources = ("CUSTOMER_PROFILE", "KYC_DOCUMENT_LIST", "SANCTIONS_SUMMARY")
    incomplete_kyc = any(_marked_incomplete(_first(items, source, subject)) for source in kyc_sources)
    if multi_subject:
        facts.checklist = [
            {
                "item": "EVIDENCE_COMPLETENESS",
                "state": "UNVERIFIED",
                "detail": "KYC checklist withheld because per-subject analysis is unsupported",
                "refs": ["gap:MULTI_SUBJECT_ANALYSIS_UNSUPPORTED"],
            }
        ]
    elif incomplete_kyc:
        facts.checklist = [
            {
                "item": "EVIDENCE_COMPLETENESS",
                "state": "UNVERIFIED",
                "detail": "KYC checklist withheld because a required source is incomplete",
                "refs": ["gap:SOURCE_INCOMPLETE"],
            }
        ]
    else:
        facts.checklist = _checklist(facts, conflicts, datetime.now(UTC).date())
    facts.indicators = _indicators(calcs, threshold, settings) if txn is not None and calcs.values else []
    facts.documents = [
        {
            "evidence_ref": facts.ref(d),
            "document_type": evidence_content(d).get("document_type"),
            "kyc_selection": next(
                (
                    "selected for KYC checklist"
                    if item.get("evidence_ref") == facts.ref(d)
                    else "not selected for KYC checklist"
                    for item in (facts.document_selection or {}).get("items", [])
                    if item.get("document_type") == evidence_content(d).get("document_type")
                ),
                None,
            ),
            "status": evidence_content(d).get("status"),
            "fields_available": document_fields(evidence_content(d)) is not None,
            "fields": [
                {
                    k: f.get(k)
                    for k in (
                        "field_key",
                        "value",
                        "value_state",
                        "validation_status",
                        "page",
                        "row",
                        "origin",
                    )
                }
                for f in document_fields(evidence_content(d)) or []
                if not str(f.get("field_key", "")).startswith(
                    "transaction."
                )  # statement rows stay in evidence
            ][:30],
        }
        for d in items
        if d.source_type == "DOCUMENT_EXTRACTION"
    ]
    field_counts = []
    for item in items:
        if item.source_type != "DOCUMENT_EXTRACTION":
            continue
        fields = document_fields(evidence_content(item))
        field_counts.append(
            None if fields is None else sum(not f["field_key"].startswith("transaction.") for f in fields)
        )
    if (
        any(count is not None and count > 30 for count in field_counts)
        or sum(1 if count is None else min(count, 30) for count in field_counts) > 60
    ):
        facts.runtime_gaps.append(
            {
                "code": "DOCUMENT_SUMMARY_TRUNCATED",
                "severity": "REVIEW",
                "source_type": "DOCUMENT_EXTRACTION",
                "source_ref": None,
                "detail": (
                    "Document summary is limited to 30 fields per document and 60 findings; "
                    "review the complete evidence."
                ),
            }
        )
    return facts


def minimized_facts(
    capability_id: str, facts: CaseFacts, extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Context minimization (prompt §11): each capability sees only what its task needs."""
    if capability_id == "AG-KYC":
        return {
            "checklist": facts.checklist,
            "checklist_version": CHECKLIST_VERSION,
            "review_date": datetime.now(UTC).date().isoformat(),
        }
    if capability_id == "AG-AML":
        subject = facts.alert.subject_refs[0] if facts.alert.subject_refs else None
        profile = _first(facts.items, "CUSTOMER_PROFILE", subject)
        p = (
            evidence_content(profile).get("profile")
            if profile
            and len(facts.alert.subject_refs) == 1
            and not _marked_incomplete(profile)
            and required_source_content_available("CUSTOMER_PROFILE", evidence_content(profile))
            else None
        )
        p = p if isinstance(p, dict) else {}
        return {
            "calculations": facts.calcs.as_dict(),
            "indicators": facts.indicators,
            "indicator_version": INDICATOR_VERSION,
            # minimized profile: no name, date of birth, nationality or identifiers
            "customer": {k: p.get(k) for k in ("customer_type", "occupation", "expected_monthly_turnover")},
        }
    if capability_id == "CAP-DOCUMENT":
        return {
            "documents": facts.documents,
            "summary_limitations": [
                str(g["detail"]) for g in facts.gaps if g.get("code") == "DOCUMENT_SUMMARY_TRUNCATED"
            ],
        }
    return dict(extra or {})


def evidence_refs_for(
    capability_id: str, facts: CaseFacts, permitted: frozenset[str]
) -> list[dict[str, Any]]:
    return [
        {
            "ref": facts.ref(i),
            "source_type": i.source_type,
            "source_ref": i.source_ref,
            "version_no": i.version_no,
            "content_hash": i.content_hash,
        }
        for i in facts.items
        if not permitted or i.source_type in permitted
    ]
