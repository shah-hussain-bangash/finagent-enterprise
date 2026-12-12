"""Simulated CSS zoom check; real browser zoom and accessibility review remain necessary."""

import pytest

from tests.browser.test_ui_journey import sign_in, stack  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.integration]


@pytest.mark.parametrize(
    ("identity", "path", "label"),
    [
        ("a.analyst1@synthetic", "/cases", "Case ID"),
        ("a.reviewer1@synthetic", "/approvals", "Status"),
    ],
    ids=["analyst", "reviewer"],
)
def test_filter_at_simulated_200_percent(stack, identity, path, label):  # type: ignore[no-untyped-def]  # noqa: F811
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 640, "height": 900})
            sign_in(page, stack["web"], identity)
            page.goto(stack["web"] + path)
            page.evaluate("document.body.style.zoom = '2'")
            target = page.get_by_label(label, exact=True)
            for _ in range(60):
                page.keyboard.press("Tab")
                if target.evaluate("el => document.activeElement === el"):
                    break
            else:
                pytest.fail(f"{label} was not reachable by Tab")
            rect = target.bounding_box()
            assert rect is not None and rect["x"] >= 0 and rect["x"] + rect["width"] <= 640
            width = page.evaluate(
                "[document.documentElement.scrollWidth, document.documentElement.clientWidth]"
            )
            assert width[0] <= width[1] + 1, f"Page requires horizontal scrolling: {width}"
        finally:
            browser.close()
