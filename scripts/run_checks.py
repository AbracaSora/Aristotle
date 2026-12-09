"""Run classroom checks from an IDE or terminal and render their actual results."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path
from uuid import uuid4
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "code/frontend"
OUTPUT = ROOT / ".local/checks"
NPM = shutil.which("npm") or "npm"
PYTEST = (sys.executable, "-m", "pytest", "-q", "--tb=short")
SECURITY = (
    "tests/integration/test_production_guards.py",
    "tests/integration/test_design_flow.py::test_unauthorized_role_action_is_audited_without_request_body",
    "tests/integration/test_provider_boundaries.py",
    "tests/integration/test_deletion_journal.py",
    "tests/integration/test_student_registration.py",
)
LEARNING = (
    "tests/unit/test_policy.py",
    "tests/integration/curriculum/test_progress.py",
    "tests/integration/curriculum/test_private_practice.py",
)


@dataclass(frozen=True)
class Check:
    name: str
    title: str
    command: tuple
    cwd: Path = ROOT


def plan(out, full):
    def suite(name, title, files):
        return Check(name, title, (*PYTEST, "--junitxml", str(out / (name + ".xml")), *files))

    tests = (
        (
            "tests",
            "--cov=aristotle_backend",
            "--cov=aristotle_core",
            "--cov-branch",
            "--cov-report=html:" + str(out / "coverage"),
        )
        if full
        else LEARNING
    )
    yield suite("learning", "后端全量回归与覆盖率" if full else "学习规则、订正解锁与个人加练", tests)
    yield suite("security", "身份、私人资料、模型调用与生产配置", SECURITY)
    yield Check(
        "bandit",
        "Bandit · 后端与规则引擎安全扫描",
        (
            sys.executable,
            "-m",
            "bandit",
            "-r",
            "code/backend/aristotle_backend",
            "code/core_engine/aristotle_core",
            "-f",
            "json",
            "-o",
            str(out / "bandit.json"),
        ),
    )
    yield Check(
        "frontend",
        "前端单测与类型检查",
        (NPM, "test", "--", "--reporter=junit", "--outputFile=" + str(out / "frontend.xml")),
        FRONT,
    )
    yield Check("build", "Vue 生产构建", (NPM, "run", "build"), FRONT)
    yield suite(
        "deploy", "生产模式 · PostgreSQL、页面、账号和三个 worker", ("tools/acceptance/release_smoke.py",)
    )
    if full:
        yield Check(
            "postgres",
            "独立 PostgreSQL · 全部集成用例",
            (sys.executable, "tools/acceptance/postgres_suite.py", str(out / "postgres.xml")),
        )
        yield Check(
            "browser",
            "Chromium 端到端",
            (NPM, "run", "test:e2e", "--", "--workers=1", "--reporter=junit"),
            FRONT,
        )


def run(check, out, env):
    start = time.monotonic()
    with (out / (check.name + ".log")).open("w", encoding="utf-8") as log:
        try:
            proc = subprocess.run(
                check.command, cwd=check.cwd, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=1200
            )
            # Bandit returns 1 for any finding; evaluate its complete report against the project threshold.
            if proc.returncode == 0 or (check.name == "bandit" and proc.returncode == 1):
                status = evidence_status(check.name, out)
            else:
                status = f"失败（退出码 {proc.returncode}）"
        except (OSError, subprocess.TimeoutExpired) as error:
            print(error, file=log)
            status = "执行失败"
    return status, round(time.monotonic() - start, 1)


def bandit_result(out):
    try:
        data = json.loads((out / "bandit.json").read_text())
        totals = data["metrics"]["_totals"]
        counts = [int(totals["SEVERITY." + level]) for level in ("HIGH", "MEDIUM", "LOW")]
        if totals["loc"] <= 0 or data["errors"] or sum(counts) != len(data["results"]):
            return None
        return counts
    except (OSError, KeyError, TypeError, ValueError):
        return None


def evidence_status(name, out):
    if name == "build":
        return "通过"
    if name == "bandit":
        counts = bandit_result(out)
        return "通过" if counts and not any(counts[:2]) else "失败（扫描不完整或有中高风险发现）"
    cases = read_cases(out / (name + ".xml"))
    if not cases or all(case.find("skipped") is not None for case in cases):
        return "失败（缺少有效用例结果）"
    if any(case.find("failure") is not None or case.find("error") is not None for case in cases):
        return "失败（用例记录含失败或错误）"
    return "通过"


def read_cases(xml):
    try:
        return ElementTree.parse(xml).findall(".//testcase")
    except (OSError, ElementTree.ParseError):
        return []


def case_table(xml):
    cases = read_cases(xml)
    if not cases:
        return ""
    rows = []
    skipped = 0
    for case in cases:
        state = "通过"
        for tag, label in (("failure", "失败"), ("error", "错误"), ("skipped", "跳过")):
            if case.find(tag) is not None:
                state = label
                break
        skipped += state == "跳过"
        rows.append(f"<tr><td>{escape(case.get('name', ''))}</td><td>{state}</td></tr>")
    return (
        f"<details><summary>{len(cases)} 项用例，{skipped} 项跳过</summary><table>{''.join(rows)}</table>"
        f"</details><a href='{xml.name}'>JUnit XML</a>"
    )


def revision():
    try:
        head = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT)
        return head + ("（含未提交改动）" if dirty else "（工作区干净）")
    except (OSError, subprocess.SubprocessError):
        return "无法读取 Git 版本"


def render(out, records, info):
    body = []
    for check, state, seconds in records:
        cases = case_table(out / (check.name + ".xml"))
        if check.name == "bandit" and (counts := bandit_result(out)):
            cases = f"<p>高 {counts[0]} · 中 {counts[1]} · 低 {counts[2]} · <a href='bandit.json'>扫描明细</a></p>"
        body.append(
            f"<section><h2>{escape(check.title)}</h2><b class='{'ok' if state == '通过' else 'bad'}'>"
            f"{escape(state)}</b> · {seconds} 秒 "
            f"· <a href='{check.name}.log'>执行日志</a>{cases}</section>"
        )
    security = os.path.relpath(ROOT / "docs/software/security_baseline.md", out)
    coverage = (
        "<p><a href='coverage/index.html'>分文件、分支覆盖率</a></p>"
        if (out / "coverage/index.html").exists()
        else ""
    )
    outcome = "全部执行项通过" if all(s == "通过" for _, s, _ in records) else "有未通过或未执行项"
    page = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Aristotle 验证报告</title>
<style>*{{box-sizing:border-box}}body{{font:16px/1.55 system-ui,sans-serif;background:#f3f6f7;color:#183249;
max-width:74rem;margin:auto;padding:2rem 1.5rem}}header{{border-top:5px solid #176d65;padding:1.2rem 0}}
h1{{font-size:2.1rem;margin:0}}header p{{margin:.45rem 0}}main{{display:grid;gap:.8rem;
grid-template-columns:repeat(auto-fit,minmax(min(100%,28rem),1fr));align-items:start}}
section{{background:white;border:1px solid #cbd8d8;border-radius:8px;padding:1.15rem;min-width:0}}
h2{{font-size:1.1rem;margin:0 0 .6rem}}details{{margin:.7rem 0 .2rem}}summary{{cursor:pointer}}
td{{padding:.2rem .4rem;overflow-wrap:anywhere}}tr:nth-child(odd){{background:#f5f7f7}}
table{{width:100%;font-size:.9rem}}td:last-child{{white-space:nowrap}}a{{color:#075e76}}
.ok,.bad{{padding:.1rem .5rem;border-radius:4px}}.ok{{color:#105b43;background:#dff1e9}}
.bad{{color:#9e2b22;background:#fce5e1}}</style><header><h1>Aristotle 验证报告</h1><p>{escape(info)}</p>
<h2>{outcome}</h2><p>模型使用测试响应。部署验证使用本机隔离环境。
<a href="{security}">三级等保对照与人工取证</a></p>{coverage}</header><main>{"".join(body)}</main></html>"""
    target = out / "index.html"
    target.write_text(page, encoding="utf-8")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="加跑后端全量、覆盖率及浏览器流程")
    parser.add_argument("--open", action="store_true", help="结束时打开 HTML 报告")
    args = parser.parse_args()
    now = datetime.now().astimezone()
    out = OUTPUT / (now.strftime("%Y%m%d-%H%M%S") + "-" + uuid4().hex[:6])
    out.mkdir(parents=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("ARISTOTLE_")}
    env.update(
        PYTHON_DOTENV_DISABLED="1",
        ARISTOTLE_ENV="test",
        ARISTOTLE_E2E_PREVIEW="1",
        COVERAGE_FILE=str(out / ".coverage"),
        PLAYWRIGHT_JUNIT_OUTPUT_FILE=str(out / "browser.xml"),
        UV_BIN=shutil.which("uv") or "uv",
    )
    info = f"{now.isoformat(timespec='seconds')} · {revision()} · " + (
        "完整模式" if args.full else "课堂模式"
    )
    results = []
    states = {}
    for check in plan(out, args.full):
        print("正在运行", check.title, flush=True)
        if check.name in {"deploy", "browser"} and states["build"] != "通过":
            state, seconds = "未执行（构建失败）", 0
            (out / (check.name + ".log")).write_text(state, encoding="utf-8")
        else:
            state, seconds = run(check, out, env)
        states[check.name] = state
        results.append((check, state, seconds))
        print(f"{state} · {seconds} 秒", flush=True)
    target = render(out, results, info)
    print(target, flush=True)
    if args.open:
        webbrowser.open(target.as_uri())
    return int(any(state != "通过" for state in states.values()))


if __name__ == "__main__":
    sys.exit(main())
