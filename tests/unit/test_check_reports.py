"""Classroom report must not mark missing, interrupted or skipped evidence as passed."""

from pathlib import Path
from runpy import run_path
from sys import executable

import pytest

runner = run_path(str(Path(__file__).resolve().parents[2] / "scripts/run_checks.py"))


@pytest.mark.parametrize(
    "payload",
    [
        None,
        "<broken",
        "<testcase/>",
        "<testsuite><testcase><skipped/></testcase></testsuite>",
        "<testsuite><testcase><failure/></testcase></testsuite>",
    ],
)
def test_incomplete_or_failed_junit_cannot_pass(tmp_path, payload):
    if payload is not None:
        (tmp_path / "sample.xml").write_text(payload)
    check = runner["Check"]("sample", "示例", (executable, "-V"))
    status, elapsed = runner["run"](check, tmp_path, {})
    assert status.startswith("失败")
    page = runner["render"](tmp_path, [(check, status, elapsed)], "测试").read_text()
    assert "有未通过或未执行项" in page
    assert "sample.log" in page


def test_report_lists_skips_and_escapes_case_names(tmp_path):
    xml = tmp_path / "suite.xml"
    xml.write_text(
        '<testsuite><testcase name="&lt;ok&gt;"/><testcase name="later"><skipped/></testcase></testsuite>'
    )
    summary = runner["case_table"](xml)
    assert "2 项用例，1 项跳过" in summary and "&lt;ok&gt;" in summary
