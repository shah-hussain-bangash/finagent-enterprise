"""Keyboard access to analyst and reviewer filters at a narrow viewport."""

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
def test_narrow_queue_filter_reached_by_keyboard(stack, identity, path, label):  # type: ignore[no-untyped-def]  # noqa: F811
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 320, "height": 800})
            sign_in(page, stack["web"], identity)
            page.goto(stack["web"] + path)
            target = page.get_by_label(label, exact=True)
            for _ in range(60):
                page.keyboard.press("Tab")
                if target.evaluate("el => document.activeElement === el"):
                    break
            else:
                pytest.fail(f"{label} was not reached by keyboard")
            appearance = target.evaluate(
                "el => { const s = getComputedStyle(el); return [s.outlineStyle, s.outlineWidth]; }"
            )
            assert appearance[0] != "none" and appearance[1] != "0px"
            rect = target.bounding_box()
            assert rect is not None and rect["x"] >= 0 and rect["x"] + rect["width"] <= 320
        finally:
            browser.close()
