#!/usr/bin/env python3
"""工单协议校验器与只读看板生成器。

校验 docs/workflow/tasks/*.yaml 是否符合 docs/workflow/protocol.md：
1. 严格 YAML 解析（禁止重复键）
2. 必填字段与枚举值检查（type / risk / status / independence / verdict）
3. 文件名与 id 一致、无重复 id
4. dependencies 存在性、禁止自指与循环依赖
5. 审批与范围门禁（APPROVED 及之后必须有匹配的 approval.spec_revision）
6. --render-board 自动生成 docs/workflow/board.md；--check-board 校验看板已同步
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import yaml

VALID_TYPES = {"feature", "bug", "spike", "refactor", "content", "docs"}
VALID_RISKS = {"low", "normal", "high"}
VALID_PRIORITIES = {"low", "normal", "high"}
VALID_STATUSES = {
    "DRAFT",
    "APPROVED",
    "READY",
    "RUNNING",
    "REVIEW",
    "CHANGES_REQUESTED",
    "ACCEPTANCE",
    "BLOCKED",
    "DONE",
    "CANCELLED",
}
NEEDS_APPROVAL = {
    "APPROVED",
    "READY",
    "RUNNING",
    "REVIEW",
    "CHANGES_REQUESTED",
    "ACCEPTANCE",
    "DONE",
}
NEEDS_SCOPE = {"READY", "RUNNING", "REVIEW", "CHANGES_REQUESTED", "ACCEPTANCE", "DONE"}
BOARD_GROUPS = [
    ("RUNNING", "进行中（RUNNING）"),
    ("REVIEW", "待审查（REVIEW）"),
    ("ACCEPTANCE", "待人工验收（ACCEPTANCE）"),
    ("CHANGES_REQUESTED", "待返工（CHANGES_REQUESTED）"),
    ("BLOCKED", "阻塞中（BLOCKED）"),
    ("READY", "可领取（READY）"),
    ("APPROVED", "已批准未发布（APPROVED）"),
    ("DRAFT", "草案 / 待拍板（DRAFT）"),
    ("DONE", "已完成（DONE）"),
    ("CANCELLED", "已取消（CANCELLED）"),
]


class _StrictSafeLoader(yaml.SafeLoader):
    """拒绝重复键的 SafeLoader。"""


def _construct_mapping_no_dups(loader: yaml.SafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"duplicate key: {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_StrictSafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping_no_dups,
)


def load_yaml_strict(path: Path) -> Any:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=_StrictSafeLoader)


def _detect_cycles(graph: dict[str, list[str]]) -> list[list[str]]:
    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done
    stack: list[str] = []
    cycles: list[list[str]] = []

    def dfs(u: str) -> None:
        state[u] = 1
        stack.append(u)
        for v in graph.get(u, []):
            if v not in graph:
                continue
            st = state.get(v, 0)
            if st == 1:
                idx = stack.index(v)
                cycles.append(stack[idx:] + [v])
            elif st == 0:
                dfs(v)
        stack.pop()
        state[u] = 2

    for node in sorted(graph):
        if state.get(node, 0) == 0:
            dfs(node)
    return cycles


def validate_tasks(tasks_dir: Path, repo_root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    tasks: list[dict[str, Any]] = []

    if not tasks_dir.exists():
        return tasks, [f"工单目录不存在: {tasks_dir}"]

    files = sorted(tasks_dir.glob("*.yaml"))
    if not files:
        return tasks, [f"工单目录为空: {tasks_dir}"]

    by_id: dict[str, dict[str, Any]] = {}
    for path in files:
        rel = path.relative_to(repo_root).as_posix()
        try:
            data = load_yaml_strict(path)
        except Exception as exc:
            errors.append(f"{rel}: YAML 解析失败（含重复键检查）: {exc}")
            continue
        if not isinstance(data, dict):
            errors.append(f"{rel}: 根节点必须是映射")
            continue

        # 必填顶层字段
        required = [
            "schema_version",
            "id",
            "title",
            "type",
            "risk",
            "priority",
            "status",
            "spec_revision",
            "objective",
            "dependencies",
            "scope",
            "acceptance",
            "verification",
            "approval",
            "history",
        ]
        for key in required:
            if key not in data:
                errors.append(f"{rel}: 缺少必填字段 '{key}'")

        tid = str(data.get("id", "")).strip()
        if not tid:
            errors.append(f"{rel}: id 不能为空")
            continue
        if path.stem != tid:
            errors.append(f"{rel}: 文件名 '{path.stem}' 与 id '{tid}' 不一致")
        if tid in by_id:
            errors.append(f"{rel}: 重复的工单 id '{tid}'")
        by_id[tid] = data
        tasks.append(data)

        if data.get("schema_version") != 1:
            errors.append(f"{rel}: schema_version 必须为 1")
        if data.get("type") not in VALID_TYPES:
            errors.append(f"{rel}: 非法 type={data.get('type')!r}")
        if data.get("risk") not in VALID_RISKS:
            errors.append(f"{rel}: 非法 risk={data.get('risk')!r}")
        if data.get("priority") not in VALID_PRIORITIES:
            errors.append(f"{rel}: 非法 priority={data.get('priority')!r}")

        status = data.get("status")
        if status not in VALID_STATUSES:
            errors.append(f"{rel}: 非法 status={status!r}")

        rev = data.get("spec_revision")
        if not isinstance(rev, int) or rev < 1:
            errors.append(f"{rel}: spec_revision 必须是正整数")

        acc = data.get("acceptance")
        if not isinstance(acc, list) or not acc:
            errors.append(f"{rel}: acceptance 必须为非空列表")

        scope = data.get("scope") or {}
        if status in NEEDS_SCOPE:
            if not scope.get("allowed_paths"):
                errors.append(f"{rel}: 状态 {status} 要求非空 scope.allowed_paths")
            if not scope.get("allowed_actions"):
                errors.append(f"{rel}: 状态 {status} 要求非空 scope.allowed_actions")

        approval = data.get("approval") or {}
        if status in NEEDS_APPROVAL:
            if approval.get("granted") is not True:
                errors.append(f"{rel}: 状态 {status} 要求 approval.granted == true")
            if approval.get("spec_revision") != rev:
                errors.append(
                    f"{rel}: 状态 {status} 要求 approval.spec_revision ({approval.get('spec_revision')}) == spec_revision ({rev})"
                )
            if not approval.get("by") or not approval.get("source"):
                errors.append(f"{rel}: 状态 {status} 要求填写 approval.by 与 approval.source")

        review = data.get("review") or {}
        ind = review.get("independence")
        if ind is not None and ind not in {"INDEPENDENT", "SELF_REVIEW"}:
            errors.append(f"{rel}: 非法 review.independence={ind!r}")
        verdict = review.get("verdict")
        if verdict is not None and verdict not in {"PASS", "FAIL"}:
            errors.append(f"{rel}: 非法 review.verdict={verdict!r}")

        if status == "DONE":
            closure = data.get("closure") or {}
            if not closure.get("accepted_by") or not closure.get("accepted_artifact"):
                errors.append(f"{rel}: DONE 状态必须填写 closure.accepted_by 与 closure.accepted_artifact")

        if status == "BLOCKED" and not data.get("blocker"):
            errors.append(f"{rel}: BLOCKED 状态必须填写 blocker")

        res = data.get("result") or {}
        ev_ref = res.get("evidence_ref")
        if ev_ref:
            ev_path = repo_root / str(ev_ref)
            if not ev_path.exists():
                errors.append(f"{rel}: result.evidence_ref 指向不存在的文件: {ev_ref}")

    # 依赖完整性与环检测
    graph: dict[str, list[str]] = {}
    for t in tasks:
        tid = str(t["id"])
        deps = t.get("dependencies") or []
        if not isinstance(deps, list):
            errors.append(f"{tid}: dependencies 必须是列表")
            continue
        graph[tid] = [str(d) for d in deps]
        for d in graph[tid]:
            if d == tid:
                errors.append(f"{tid}: 依赖指向自身")
            elif d not in by_id:
                errors.append(f"{tid}: 依赖不存在的工单 '{d}'")
            elif t.get("status") == "READY" and by_id[d].get("status") != "DONE":
                errors.append(f"{tid}: 状态为 READY，但依赖 '{d}' 尚未 DONE（当前 {by_id[d].get('status')}）")

    for cyc in _detect_cycles(graph):
        errors.append(f"检测到依赖循环: {' -> '.join(cyc)}")

    tasks.sort(key=lambda x: str(x["id"]))
    return tasks, errors


def render_board(tasks: list[dict[str, Any]]) -> str:
    by_status: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in tasks:
        by_status[str(t.get("status", "DRAFT"))].append(t)

    lines = [
        "# Etera_Game 任务看板（自动派生 · 只读）",
        "",
        "> ⚠ **禁止手改本文件**。唯一权威来源为 `docs/workflow/tasks/TASK-*.yaml`。",
        "> 更新命令：`python tools/check_workflow.py --render-board`。",
        "",
        "## 总览",
        "",
        "| 状态 | 数量 |",
        "|---|---|",
    ]
    for code, label in BOARD_GROUPS:
        cnt = len(by_status.get(code, []))
        if cnt:
            lines.append(f"| {label} | {cnt} |")
    lines.append(f"| **合计** | **{len(tasks)}** |")
    lines.append("")

    for code, label in BOARD_GROUPS:
        group = by_status.get(code, [])
        if not group:
            continue
        lines.append(f"## {label}")
        lines.append("")
        lines.append("| ID | 标题 | 类型 | 风险 | 优先级 | 依赖 | 责任人 / 证据 |")
        lines.append("|---|---|---|---|---|---|---|")
        for t in group:
            deps = ", ".join(t.get("dependencies") or []) or "—"
            owner = (t.get("execution") or {}).get("owner") or "—"
            ev = (t.get("result") or {}).get("evidence_ref")
            tail = f"{owner} / `{ev}`" if ev else str(owner)
            tid = t["id"]
            title = str(t["title"]).replace("|", "\\|")
            lines.append(
                f"| [{tid}](tasks/{tid}.yaml) | {title} | `{t['type']}` | `{t['risk']}` | `{t['priority']}` | {deps} | {tail} |"
            )
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验工单 YAML 协议并生成只读看板")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent, help="仓库根目录")
    parser.add_argument("--render-board", action="store_true", help="重新生成 docs/workflow/board.md")
    parser.add_argument("--check-board", action="store_true", help="校验 docs/workflow/board.md 与工单同步")
    args = parser.parse_args(argv)

    repo_root = args.root.resolve()
    tasks_dir = repo_root / "docs" / "workflow" / "tasks"
    board_path = repo_root / "docs" / "workflow" / "board.md"

    tasks, errors = validate_tasks(tasks_dir, repo_root)
    if errors:
        print(f"工单协议校验失败（{len(errors)} 项）：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    expected_board = render_board(tasks)
    if args.render_board:
        board_path.write_text(expected_board, encoding="utf-8", newline="\n")
        print(f"工单校验通过（{len(tasks)} 个工单），已更新 {board_path.relative_to(repo_root).as_posix()}")
        return 0

    if args.check_board:
        if not board_path.exists():
            print(f"缺少派生看板: {board_path}（请运行 --render-board）", file=sys.stderr)
            return 1
        actual = board_path.read_text(encoding="utf-8").replace("\r\n", "\n")
        if actual != expected_board:
            print("docs/workflow/board.md 与工单不同步（请运行 python tools/check_workflow.py --render-board）", file=sys.stderr)
            return 1

    print(f"工单协议校验通过（{len(tasks)} 个工单）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
