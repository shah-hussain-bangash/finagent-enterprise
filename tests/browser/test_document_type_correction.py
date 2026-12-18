"""Correct an incorrectly classified synthetic upload through the portal."""

import pytest

from tests import doc_fixtures
from tests.browser.test_ui_journey import sign_in, stack, wait_text  # noqa: F401
from tests.helpers import assigned_analyst, ingest

pytestmark = [pytest.mark.browser, pytest.mark.integration]


def test_correct_synthetic_document_type(stack, client, token):  # type: ignore[no-untyped-def] # noqa: F811
    from playwright.sync_api import expect, sync_playwright

    case_id = ingest(client, token)["case_id"]
    analyst = assigned_analyst(client, token, case_id)
    from tests.integration.test_documents_evidence import upload

    response = upload(client, token, analyst, case_id, doc_fixtures.cheque_pdf(), doc_type="PASSPORT")
    assert response.status_code == 201
    doc_id = response.json()["document_id"]
    url = f"{stack['web']}/documents/{doc_id}"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            sign_in(page, stack["web"], analyst)
            wait_text(page, url, "Correct document type")
            page.get_by_label("Correct type").select_option("CHEQUE")
            page.get_by_label("Reason for correction").fill("Correct synthetic cheque classification")
            page.get_by_role("button", name="Correct document type").click()
            expect(page.get_by_text("Document type corrected", exact=False)).to_be_visible(timeout=30000)
            wait_text(page, url, "DEMO-1234")
            expect(page.get_by_role("heading", name="Extracted fields (CHEQUE)")).to_be_visible()
            result = client.get(f"/api/v1/documents/{doc_id}", headers=token(analyst)).json()
            assert result["document_type"] == "CHEQUE" and result["current_version_no"] == 2
            assert result["versions"][0]["sha256"] == result["versions"][1]["sha256"]
        finally:
            browser.close()
