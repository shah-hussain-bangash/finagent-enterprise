"""Check the synthetic workspace navigation at a narrow viewport."""

import re

import pytest

from tests.browser.test_ui_journey import sign_in, stack  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.integration]


@pytest.fixture(autouse=True)
def local_web_auth(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("FINAGENT_WEB_AUTH_MODE", "local")
    monkeypatch.setenv("FINAGENT_ENVIRONMENT", "local")


def test_mobile_sidebar_is_hidden_until_opened_and_escape_returns_focus(stack):  # type: ignore[no-untyped-def]  # noqa: F811
    from playwright.sync_api import expect, sync_playwright

    web = stack["web"]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            sign_in(page, web, "a.analyst1@synthetic")
            page.goto(f"{web}/workspace")
            menu = page.get_by_role("button", name="Toggle navigation")
            sidebar = page.locator("#workspace-navigation")
            expect(menu).to_have_attribute("aria-expanded", "false")
            expect(sidebar).to_be_hidden()
            menu.focus()
            page.keyboard.press("Enter")
            expect(sidebar).to_be_visible()
            expect(menu).to_have_attribute("aria-expanded", "true")
            expect(sidebar.get_by_role("button", name="Dashboard")).to_be_focused()
            page.keyboard.press("Escape")
            expect(sidebar).to_be_hidden()
            expect(menu).to_have_attribute("aria-expanded", "false")
            expect(menu).to_be_focused()
        finally:
            browser.close()


def test_mobile_keyboard_opens_case_document_and_approval_previews(stack):  # type: ignore[no-untyped-def]  # noqa: F811
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            sign_in(page, stack["web"], "a.analyst1@synthetic")
            page.goto(f"{stack['web']}/workspace")
            menu = page.get_by_role("button", name="Toggle navigation")
            sidebar = page.locator("#workspace-navigation")
            for name, expected in (
                ("Cases", "Search sample cases"),
                ("Documents", "Document comparison · DEMO-001"),
                ("Approvals", "Independent review · DEMO-001"),
            ):
                menu.focus()
                page.keyboard.press("Enter")
                expect(sidebar).to_be_visible()
                target = sidebar.get_by_role("button", name=re.compile(rf"^{name}(?:\s+1)?$"))
                for _ in range(60):
                    if target.evaluate("el => document.activeElement === el"):
                        break
                    page.keyboard.press("Tab")
                else:
                    pytest.fail(f"{name} was not reached by keyboard")
                page.keyboard.press("Enter")
                expect(sidebar).to_be_hidden()
                expect(menu).to_be_focused()
                if name == "Cases":
                    expect(page.get_by_label(expected)).to_be_visible()
                else:
                    expect(page.get_by_text(expected, exact=False)).to_be_visible()
        finally:
            browser.close()
