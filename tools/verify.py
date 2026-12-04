#!/usr/bin/env python3
"""Etera_Game 统一工程门禁与证据生成器（TASK-007）。

用法：
    python tools/verify.py --profile all
    python tools/verify.py --profile engine --emit-evidence TASK-001
    python tools/verify.py --profile story  --emit-evidence TASK-002
    python tools/verify.py --profile docs   --emit-evidence TASK-003
"""
from __future__ import annotations

import argparse
import datetime as dt
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent


def _cmd_exe(name: str) -> str:
    if sys.platform == "win32":
        for cand in (f"{name}.cmd", f"{name}.exe", name):
            found = shutil.which(cand)
            if found:
                return found
    return shutil.which(name) or name


def _build_checks(profile: str) -> list[dict[str, Any]]:
    py = sys.executable
    npm = _cmd_exe("npm")
    npx = _cmd_exe("npx")

    catalog: dict[str, dict[str, Any]] = {
        "GATE-PYTEST": {
            "cmd": [py, "-m", "pytest", "-q"],
            "display": "python -m pytest -q",
            "cwd": REPO_ROOT,
        },
        "GATE-PYTEST-STORY": {
            "cmd": [
                py,
                "-m",
                "pytest",
                "backend/tests/test_text_spec.py",
                "backend/tests/test_date_events.py",
                "backend/tests/test_engineering_gates.py",
                "-q",
            ],
            "display": "python -m pytest backend/tests/test_text_spec.py backend/tests/test_date_events.py backend/tests/test_engineering_gates.py -q",
            "cwd": REPO_ROOT,
        },
        "GATE-TEXT": {
            "cmd": [py, "tools/check_text.py"],
            "display": "python tools/check_text.py",
            "cwd": REPO_ROOT,
        },
        "GATE-DATA": {
            "cmd": [py, "tools/check_data.py"],
            "display": "python tools/check_data.py",
            "cwd": REPO_ROOT,
        },
        "GATE-DSL": {
            "cmd": [py, "tools/run_dsl_selftest.py"],
            "display": "python tools/run_dsl_selftest.py",
            "cwd": REPO_ROOT,
        },
        "GATE-WORKFLOW": {
            "cmd": [py, "tools/check_workflow.py", "--check-board"],
            "display": "python tools/check_workflow.py --check-board",
            "cwd": REPO_ROOT,
        },
        "GATE-FE-TSC": {
            "cmd": [npx, "vue-tsc", "--noEmit"],
            "display": "cd frontend && npx vue-tsc --noEmit",
            "cwd": REPO_ROOT / "frontend",
        },
        "GATE-FE-TEST": {
            "cmd": [npm, "test"],
            "display": "cd frontend && npm test",
            "cwd": REPO_ROOT / "frontend",
        },
    }

    profiles: dict[str, list[str]] = {
        "all": [
            "GATE-PYTEST",
            "GATE-TEXT",
            "GATE-DATA",
            "GATE-DSL",
            "GATE-WORKFLOW",
            "GATE-FE-TSC",
            "GATE-FE-TEST",
        ],
        "engine": ["GATE-PYTEST", "GATE-DATA", "GATE-DSL", "GATE-WORKFLOW"],
        "story": ["GATE-TEXT", "GATE-DATA", "GATE-PYTEST-STORY", "GATE-WORKFLOW"],
        "frontend": ["GATE-FE-TSC", "GATE-FE-TEST", "GATE-WORKFLOW"],
        "docs": ["GATE-WORKFLOW", "GATE-DATA"],
    }
    return [{"id": cid, **catalog[cid]} for cid in profiles[profile]]


def _git_artifact_ref() -> str:
    try:
        head = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        dirty = subprocess.check_output(
            ["git", "status", "--porcelain"], cwd=REPO_ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        return f"{head}+working-tree" if dirty else head
    except Exception:
        return "unknown"


def _last_nonempty_line(text: str) -> str:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _read_spec_revision(task_id: str) -> int:
    tpath = REPO_ROOT / "docs" / "workflow" / "tasks" / f"{task_id}.yaml"
    if tpath.exists():
        data = yaml.safe_load(tpath.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("spec_revision"), int):
            return data["spec_revision"]
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Etera_Game 统一工程门禁验证入口")
    parser.add_argument(
        "--profile",
        choices=["all", "engine", "story", "frontend", "docs"],
        default="all",
        help="要执行的门禁档位",
    )
    parser.add_argument(
        "--emit-evidence",
        metavar="TASK_ID",
        help="将实跑结果写入 docs/workflow/evidence/<TASK_ID>.yaml（可逗号分隔多个工单）",
    )
    args = parser.parse_args(argv)

    checks = _build_checks(args.profile)
    results: list[dict[str, Any]] = []
    any_failed = False

    for chk in checks:
        cid = chk["id"]
        print(f"==> [{cid}] {chk['display']}")
        proc = subprocess.run(
            chk["cmd"],
            cwd=chk["cwd"],
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
        )
        out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        # 成功时优先取 stdout 最后一行作为摘要，避免 stderr 里的预期 WARNING 抢占摘要
        summary = _last_nonempty_line(proc.stdout or "") or _last_nonempty_line(proc.stderr or "")
        ok = proc.returncode == 0
        if not ok:
            any_failed = True
            print(out.rstrip(), file=sys.stderr)
        else:
            print(f"    PASS: {summary or 'exit 0'}")

        results.append(
            {
                "acceptance_id": cid,
                "method": "automated",
                "command": chk["display"],
                "exit_code": proc.returncode,
                "result": "PASS" if ok else "FAIL",
                "evidence_ref": None,
                "notes": summary or None,
            }
        )

    if args.emit_evidence:
        ev_dir = REPO_ROOT / "docs" / "workflow" / "evidence"
        ev_dir.mkdir(parents=True, exist_ok=True)
        art_ref = _git_artifact_ref()
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        for tid in [x.strip() for x in args.emit_evidence.split(",") if x.strip()]:
            doc = {
                "task_id": tid,
                "spec_revision": _read_spec_revision(tid),
                "artifact_ref": art_ref,
                "generated_at": now,
                "profile": args.profile,
                "checks": results,
                "limitations": [
                    "前端组件渲染与真实浏览器 E2E 仍需手工/独立浏览器验证（当前自动化覆盖 store 层与契约层）",
                ],
            }
            out_path = ev_dir / f"{tid}.yaml"
            out_path.write_text(
                yaml.safe_dump(doc, allow_unicode=True, sort_keys=False),
                encoding="utf-8",
                newline="\n",
            )
            print(f"已写入验收证据: {out_path.relative_to(REPO_ROOT).as_posix()}")

    if any_failed:
        print("验证失败：存在未通过的门禁项。", file=sys.stderr)
        return 1
    print(f"全部门禁通过（profile={args.profile}，共 {len(results)} 项）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
