#!/usr/bin/env python3
"""新对话 / 跨会话只读冷恢复工具（TASK-016）。

任何新会话或上下文压缩后，第一步执行：
    python tools/resume.py                # 输出全项目状态、活跃工单与建议下一步
    python tools/resume.py --task TASK-008  # 输出单个工单的完整接力摘要
"""
from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

ACTIVE_ORDER = [
    "RUNNING",
    "BLOCKED",
    "CHANGES_REQUESTED",
    "REVIEW",
    "ACCEPTANCE",
    "READY",
    "APPROVED",
]
PRIO_RANK = {"high": 0, "normal": 1, "low": 2}


def _load_check_workflow():
    path = REPO_ROOT / "tools" / "check_workflow.py"
    spec = importlib.util.spec_from_file_location("check_workflow", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git_info(repo_root: Path) -> dict[str, str]:
    def _run(args: list[str]) -> str:
        try:
            return subprocess.check_output(
                ["git", *args], cwd=repo_root, text=True, encoding="utf-8", errors="replace", stderr=subprocess.DEVNULL
            ).strip()
        except Exception:
            return "unknown"

    branch = _run(["rev-parse", "--abbrev-ref", "HEAD"])
    head = _run(["log", "-1", "--oneline"])
    porcelain = _run(["status", "--porcelain"])
    dirty_lines = [l for l in porcelain.splitlines() if l.strip()] if porcelain != "unknown" else []
    return {
        "branch": branch,
        "head": head,
        "dirty_count": str(len(dirty_lines)),
    }


def format_overview(repo_root: Path) -> tuple[str, int]:
    cw = _load_check_workflow()
    tasks, errors = cw.validate_tasks(repo_root / "docs" / "workflow" / "tasks", repo_root)
    git = _git_info(repo_root)

    lines: list[str] = [
        "================================================================",
        "  Etera_Game 新会话只读恢复简报（默认 DISCUSS 模式，未获授权不改动）",
        "================================================================",
        f"工作区根目录 : {repo_root}",
        f"Git 分支/HEAD: {git['branch']} @ {git['head']}",
        f"工作区变更数 : {git['dirty_count']}（0 = 干净）",
        f"工单协议健康 : {'PASS' if not errors else f'FAIL ({len(errors)} 项错误)'}（共 {len(tasks)} 个工单）",
    ]
    if errors:
        lines.append("⚠ 工单校验错误：")
        for e in errors:
            lines.append(f"  - {e}")

    by_status: dict[str, list[dict[str, Any]]] = {}
    for t in tasks:
        by_status.setdefault(str(t.get("status", "DRAFT")), []).append(t)

    lines.append("")
    lines.append("── 活跃与待处理工单 ──")
    has_active = False
    for st in ACTIVE_ORDER:
        group = by_status.get(st, [])
        if not group:
            continue
        has_active = True
        lines.append(f"[{st}] ({len(group)})")
        for t in sorted(group, key=lambda x: (PRIO_RANK.get(str(x.get("priority")), 9), str(x["id"]))):
            owner = (t.get("execution") or {}).get("owner") or "未认领"
            ev = (t.get("result") or {}).get("evidence_ref") or "—"
            lines.append(
                f"  - {t['id']} [{t['priority']}/{t['risk']}] {t['title']} (owner={owner}, evidence={ev})"
            )
    if not has_active:
        lines.append("  （当前无进行中/待验收工单）")

    drafts = sorted(
        by_status.get("DRAFT", []),
        key=lambda x: (PRIO_RANK.get(str(x.get("priority")), 9), str(x["id"])),
    )
    if drafts:
        lines.append("")
        lines.append(f"── 待拍板草案（DRAFT，共 {len(drafts)} 项，按优先级排序）──")
        for t in drafts[:6]:
            lines.append(f"  - {t['id']} [{t['priority']}/{t['type']}] {t['title']}")
        if len(drafts) > 6:
            lines.append(f"  … 其余 {len(drafts) - 6} 项见 docs/workflow/board.md")

    done_cnt = len(by_status.get("DONE", []))
    lines.extend(
        [
            "",
            f"已归档完成（DONE）: {done_cnt} 个工单",
            "",
            "── 建议下一步（新会话操作指引）──",
            "1. 查看具体工单详情与授权边界: python tools/resume.py --task <TASK-ID>",
            "2. 跑全量工程门禁（只读检查） : python tools/verify.py --profile all",
            "3. 读项目规则与事实来源矩阵   : AGENTS.md",
            "4. 向用户汇报当前状态，待用户明确批准/授权工单后再进入 IMPLEMENT。",
        ]
    )
    return "\n".join(lines), (1 if errors else 0)


def format_task_brief(repo_root: Path, task_id: str) -> tuple[str, int]:
    cw = _load_check_workflow()
    tasks, errors = cw.validate_tasks(repo_root / "docs" / "workflow" / "tasks", repo_root)
    target = next((t for t in tasks if str(t.get("id")) == task_id), None)
    if not target:
        return f"未找到工单: {task_id}（请检查 docs/workflow/tasks/）", 1

    scope = target.get("scope") or {}
    approval = target.get("approval") or {}
    execution = target.get("execution") or {}
    result = target.get("result") or {}
    verification = target.get("verification") or {}

    lines = [
        f"=== 工单接力摘要：{target['id']} ===",
        f"标题       : {target['title']}",
        f"状态/版本  : {target['status']} (spec_revision={target['spec_revision']})",
        f"类型/风险  : {target['type']} / risk={target['risk']} / priority={target['priority']}",
        f"依赖       : {', '.join(target.get('dependencies') or []) or '无'}",
        f"所需 Skill : {', '.join(target.get('required_skills') or []) or '无'}",
        f"审批状态   : granted={approval.get('granted')} by={approval.get('by')} rev={approval.get('spec_revision')}",
        f"执行者/基线: owner={execution.get('owner')} base={execution.get('base_commit')} checkpoint={execution.get('checkpoint')}",
        f"目标       : {target.get('objective')}",
        "允许路径   :",
    ]
    for p in scope.get("allowed_paths") or ["（空：未授权写入）"]:
        lines.append(f"  + {p}")
    lines.append("保护路径   :")
    for p in scope.get("protected_paths") or ["（无）"]:
        lines.append(f"  ! {p}")
    lines.append(f"允许动作   : {', '.join(scope.get('allowed_actions') or []) or '无'}")
    if target.get("context_refs"):
        lines.append("必读上下文 :")
        for c in target["context_refs"]:
            lines.append(f"  - {c}")
    lines.append("验收条件   :")
    for ac in target.get("acceptance") or []:
        lines.append(f"  - [{ac.get('id')}] {ac.get('criterion')}（方法: {ac.get('method')}）")
    lines.append("验证命令   :")
    for cmd in verification.get("commands") or []:
        lines.append(f"  $ {cmd}")
    lines.append(
        f"审查要求   : independent_review={verification.get('independent_review_required')} / human_acceptance={verification.get('human_acceptance_required')}"
    )
    if result.get("summary"):
        lines.append(f"交付摘要   : {result['summary']}")
    if result.get("evidence_ref"):
        lines.append(f"验收证据   : {result['evidence_ref']}")
    if target.get("blocker"):
        lines.append(f"阻塞信息   : {target['blocker']}")
    if errors:
        lines.append(f"⚠ 仓库存在 {len(errors)} 项工单协议错误，请先运行 python tools/check_workflow.py")
    return "\n".join(lines), 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Etera_Game 新会话只读冷恢复工具")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="仓库根目录")
    parser.add_argument("--task", metavar="TASK_ID", help="查看单个工单的详细接力摘要")
    args = parser.parse_args(argv)

    root = args.root.resolve()
    if args.task:
        text, code = format_task_brief(root, args.task.strip())
    else:
        text, code = format_overview(root)
    print(text)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
