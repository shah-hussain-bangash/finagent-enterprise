"""Keyboard access to analyst and reviewer filters at a narrow viewport."""

import re
from pathlib import Path

import pytest

from tests.browser.test_ui_journey import sign_in, stack  # noqa: F401

pytestmark = [pytest.mark.browser, pytest.mark.integration]


def contrast_ratio(first: str, second: str) -> float:
    def luminance(color: str) -> float:
        channels = [int(value) / 255 for value in re.findall(r"\d+", color)[:3]]
        assert len(channels) == 3
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]

    light, dark = sorted((luminance(first), luminance(second)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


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
        tracing = False
        passed = False
        try:
            page = browser.new_page(viewport={"width": 320, "height": 800})
            page.context.tracing.start(screenshots=True, snapshots=True)
            tracing = True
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
            colors = target.evaluate(
                "el => [getComputedStyle(el).outlineColor, "
                "getComputedStyle(el.closest('form')).backgroundColor]"
            )
            assert contrast_ratio(*colors) >= 3.0, f"Focus outline contrast is too low: {colors}"
            rect = target.bounding_box()
            assert rect is not None and rect["x"] >= 0 and rect["x"] + rect["width"] <= 320
            passed = True
        finally:
            try:
                if tracing:
                    if passed:
                        page.context.tracing.stop()
                    else:
                        trace = Path(
                            f"reports/browser-keyboard-{identity.split('.')[1].split('@')[0]}-failure.zip"
                        )
                        trace.parent.mkdir(parents=True, exist_ok=True)
                        page.context.tracing.stop(path=trace)
            finally:
                browser.close()
