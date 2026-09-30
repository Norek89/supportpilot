from pathlib import Path

from scripts.test_report import _cases, render

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="3">
    <testcase classname="tests.integration.test_auth_flow" name="test_ok" time="0.5"/>
    <testcase classname="tests.integration.test_auth_flow" name="test_broken" time="0.1">
      <failure message="assert 401 == 200">Traceback | details</failure>
    </testcase>
    <testcase classname="tests.unit.test_x" name="test_later" time="0">
      <skipped message="not yet"/>
    </testcase>
  </testsuite>
</testsuites>
"""


def test_report_lists_passed_failed_and_skipped(tmp_path: Path) -> None:
    file = tmp_path / "junit.xml"
    file.write_text(JUNIT, encoding="utf-8")

    report = render("Backend", _cases(file))

    assert "❌ Fehler" in report
    assert "| 3 | 1 | 1 | 0 | 1 |" in report
    assert "test_auth_flow | test_ok | ✅ bestanden" in report
    assert "test_auth_flow | test_broken | ❌ fehlgeschlagen" in report
    assert "test_x | test_later | ⏭️ übersprungen" in report
    assert "assert 401 == 200" in report  # failure message is shown


def test_report_all_green(tmp_path: Path) -> None:
    file = tmp_path / "junit.xml"
    file.write_text(
        '<testsuite><testcase classname="a.b" name="t" time="1"/></testsuite>', encoding="utf-8"
    )
    assert "✅ Alle Tests bestanden" in render("X", _cases(file))
