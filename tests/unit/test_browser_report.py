"""The browser evidence gate must not pass missing or incomplete reports."""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from scripts.verify_browser_report import EXPECTED, verify


def report(path: Path, *, missing: bool = False, result: str | None = None) -> None:
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite")
    names = sorted(EXPECTED)
    if missing:
        names.pop()
    for index, (classname, name) in enumerate(names):
        case = ET.SubElement(suite, "testcase", classname=classname, name=name)
        if index == 0 and result:
            ET.SubElement(case, result)
    ET.ElementTree(root).write(path, encoding="utf-8")


def test_complete_passing_report_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "browser.xml"
    report(path)
    verify(path)


def test_alert_inbox_navigation_scenario_is_required(tmp_path: Path) -> None:
    target = ("tests.browser.test_ui_journey", "test_alert_inbox_context_survives_case_sign_in")
    assert target in EXPECTED
    path = tmp_path / "browser.xml"
    report(path)
    tree = ET.parse(path)  # noqa: S314 - test-generated fixture
    suite = tree.getroot().find("testsuite")
    assert suite is not None
    case = next(
        case for case in suite.findall("testcase") if (case.get("classname"), case.get("name")) == target
    )
    suite.remove(case)
    tree.write(path, encoding="utf-8")
    with pytest.raises(ValueError, match="test_alert_inbox_context_survives_case_sign_in"):
        verify(path)


@pytest.mark.parametrize("outcome", ["failure", "error", "skipped"])
def test_unsuccessful_scenarios_are_rejected(tmp_path: Path, outcome: str) -> None:
    path = tmp_path / "browser.xml"
    report(path, result=outcome)
    with pytest.raises(ValueError, match="failures, errors or skipped"):
        verify(path)


def test_missing_or_invalid_report_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "browser.xml"
    with pytest.raises(ValueError, match="missing or invalid"):
        verify(path)
    path.write_text("<invalid", encoding="utf-8")
    with pytest.raises(ValueError, match="missing or invalid"):
        verify(path)
    report(path, missing=True)
    with pytest.raises(ValueError, match="missing scenarios"):
        verify(path)


def test_suite_level_error_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "browser.xml"
    report(path)
    tree = ET.parse(path)  # noqa: S314 - test-generated fixture
    tree.getroot().find("testsuite").set("errors", "1")
    tree.write(path, encoding="utf-8")
    with pytest.raises(ValueError, match="failures, errors or skipped"):
        verify(path)


def test_scenario_from_wrong_module_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "browser.xml"
    report(path)
    tree = ET.parse(path)  # noqa: S314 - test-generated fixture
    tree.getroot().find(".//testcase").set("classname", "tests.browser.unrelated")
    tree.write(path, encoding="utf-8")
    with pytest.raises(ValueError, match="missing scenarios"):
        verify(path)


def test_wrong_scenario_parameter_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "browser.xml"
    report(path)
    tree = ET.parse(path)  # noqa: S314 - test-generated fixture
    case = next(
        case
        for case in tree.getroot().findall(".//testcase")
        if "[drop_case_update_response]" in case.get("name")
    )
    case.set("name", case.get("name").replace("[drop_case_update_response]", "[other]"))
    tree.write(path, encoding="utf-8")
    with pytest.raises(ValueError, match="missing scenarios"):
        verify(path)
