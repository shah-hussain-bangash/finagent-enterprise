"""Synthetic cheque upload through the actual portal."""

import pytest

from tests import doc_fixtures
from tests.browser.test_ui_journey import sign_in, stack, wait_text  # noqa: F401
from tests.helpers import assigned_analyst, ingest

pytestmark = [pytest.mark.browser, pytest.mark.integration]


def test_synthetic_cheque_upload(stack, client, token):  # type: ignore[no-untyped-def] # noqa: F811
    from playwright.sync_api import expect, sync_playwright

    case_id = ingest(client, token)["case_id"]
    analyst = assigned_analyst(client, token, case_id)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            sign_in(page, stack["web"], analyst)
            page.goto(f"{stack['web']}/cases/{case_id}/documents")
            page.get_by_label("Document type", exact=True).last.select_option("CHEQUE")
            expect(page.get_by_role("link", name="Download a synthetic cheque sample (PDF)")).to_be_visible()
            page.locator('input[name="file"]').set_input_files(
                {
                    "name": "synthetic-cheque.pdf",
                    "mimeType": "application/pdf",
                    "buffer": doc_fixtures.cheque_pdf(),
                }
            )
            page.get_by_role("button", name="Upload", exact=True).click()
            expect(page.get_by_text("synthetic-cheque.pdf", exact=False).first).to_be_visible(timeout=30000)
            documents = client.get(f"/api/v1/cases/{case_id}/documents", headers=token(analyst))
            assert documents.status_code == 200
            matching = [doc for doc in documents.json()["items"] if doc["title"] == "synthetic-cheque.pdf"]
            assert len(matching) == 1 and matching[0]["document_type"] == "CHEQUE"
            detail_url = f"{stack['web']}/documents/{matching[0]['document_id']}"
            wait_text(page, detail_url, "DEMO-1234")
            expect(page.get_by_role("heading", name="Extracted fields (CHEQUE)")).to_be_visible()
            fields = page.get_by_role("region", name="Extracted document fields table")
            expect(fields.get_by_text("Synthetic Person", exact=True)).to_be_visible()
            expect(fields.get_by_text("page 1").first).to_be_visible()
            expect(page.get_by_text("authenticity is not verified", exact=False)).to_be_visible()
        finally:
            browser.close()
