from dataclasses import asdict
from uuid import uuid4

from finagent.agents.contracts import AgentOutputModel
from finagent.agents.providers import _document
from finagent.documents.extraction import extract


def test_conflicting_extracted_values_have_distinct_report_finding_ids():
    evidence_id = str(uuid4())
    extracted = extract(
        "PASSPORT",
        {
            "status": "PARSED",
            "segments": [{"text": "Full Name: Synthetic Alice\nFull Name: Synthetic Bob", "page": 1}],
        },
    )
    fields = [asdict(field) | {"value": field.value_text} for field in extracted]
    result = _document(
        {
            "facts": {
                "documents": [
                    {"document_type": "PASSPORT", "evidence_ref": f"ev:{evidence_id}", "fields": fields}
                ]
            }
        }
    )
    findings = [finding for finding in result["findings"] if "full_name" in finding["claim"]]
    assert len(findings) == 2
    assert len({finding["claim_id"] for finding in findings}) == 2
    assert all(finding["support_status"] == "PARTIAL" for finding in findings)
    AgentOutputModel.model_validate(result)


def test_long_or_unusual_saved_field_names_produce_valid_distinct_ids():
    evidence_id = str(uuid4())
    fields = [
        {"field_key": key, "value_state": "PRESENT", "value": "synthetic", "validation_status": "UNVERIFIED"}
        for key in ["same_long_prefix_" * 3 + "a", "same_long_prefix_" * 3 + "b", "unusual/key"]
    ]
    result = _document(
        {
            "facts": {
                "documents": [
                    {"document_type": "PASSPORT", "evidence_ref": f"ev:{evidence_id}", "fields": fields}
                ]
            }
        }
    )
    assert len({finding["claim_id"] for finding in result["findings"]}) == 3
    AgentOutputModel.model_validate(result)
