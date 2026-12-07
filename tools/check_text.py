#!/usr/bin/env python3
"""文本规范检查器 —— 校验 `Data/scenarios/` 下剧本与话题库是否符合 docs/文本规范.md。

只做**机械可判定**的规则；文风类（语气描写、空动作、陈词比喻）仍靠人审。

用法：
    python tools/check_text.py            # 检查 Data/scenarios
    python tools/check_text.py --root X   # 检查别的目录
    python tools/check_text.py --quiet    # 只输出违规

规则出处：docs/文本规范.md §1~§9、docs/adr/0010-text-layer-spec.md
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

# ── 规范常量 ────────────────────────────────────────────────
COLORS = {
    "white", "red", "green", "blue", "yellow",
    "pink", "gray", "cyan", "orange", "purple",
}

# 角色色表（docs/文本规范.md §3）
CHAR_COLORS = {
    "灵梦": "pink",
    "魔理沙": "orange",
}

# 功能性颜色：不许当角色色用
FUNCTION_COLORS = {"yellow": "盖章/强调", "gray": "结算", "cyan": "标题"}

MAX_LINE_CHARS = 50
CHOICE_MIN, CHOICE_MAX = 2, 12

# 篇幅分档：叙事行数（含对白，不含选项）与选项点个数
TIERS = {
    "主线": {"lines": (20, 28), "menus": (2, 2)},
    "日常": {"lines": (6, 14), "menus": (0, 2)},
    "话题库": {"lines": None, "menus": (1, 3)},
}
# 话题库单条 2~9 行；分支/多场景文件按分支计（上限 ×2）
TOPIC_LINES = (2, 9)
CHOICE_MENU = (2, 4)  # 单个选项点 2~4 个选项（4 只用于序章这类保留小游戏入口的事件）

# 不受本规范约束的工具剧本/演示
EXEMPT = {
    "system/dsl_selftest.lua": "自检工具剧本，不对玩家播放（文本规范 §8）",
    "daily/minigame_demo.lua": "小游戏演示剧本，调试用",
}

DIALOGUE_RE = re.compile(r"^([^：:]{1,6})[：:](.*)$")
SETTLE_RE = re.compile(r"^（.*(?:[+-]\d|×\d).*）$")
TITLE_RE = re.compile(r"^――.*――$")


@dataclass
class Line:
    file: str
    lineno: int
    text: str
    color: str | None
    bold: bool


def _str_literals(src: str, start: int) -> list[tuple[str, int]]:
    """从 start 起解析连续的字符串字面量（支持单/双引号），返回 [(值, 结束位置)]。"""
    out: list[tuple[str, int]] = []
    i = start
    n = len(src)
    while i < n:
        ch = src[i]
        if ch in " \t\r\n,":
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            i += 1
            buf: list[str] = []
            while i < n and src[i] != quote:
                if src[i] == "\\" and i + 1 < n:
                    buf.append(src[i:i + 2])
                    i += 2
                    continue
                buf.append(src[i])
                i += 1
            i += 1  # 跳过结尾引号
            out.append(("".join(buf), i))
            # 跨行字符串没见过，遇到换行就停
            continue
        if out:
            break
        i += 1
        if ch == "\n":
            break
    return out


def iter_ui_text(src: str) -> Iterator[tuple[int, str, str | None, bool]]:
    """产出 (行号, 文本, 颜色, bold)。"""
    for m in re.finditer(r"\bui\.text\s*\(", src):
        lineno = src.count("\n", 0, m.start()) + 1
        lits = _str_literals(src, m.end())
        if not lits:
            continue
        # 动态拼接（"灵梦：" .. line[2]）交给 display() 处理，不按字面量校验
        tail = src[lits[0][1]:lits[0][1] + 4].lstrip()
        if tail.startswith(".."):
            continue
        text = lits[0][0]
        color = None
        bold = False
        for value, _ in lits[1:]:
            if value in COLORS:
                color = value
            elif value in ("true", "false"):
                bold = value == "true"
        yield lineno, text, color, bold


def iter_bank_lines(src: str) -> Iterator[tuple[int, str, str]]:
    """话题表行：{"R"|"M"|"N"|"H", "..."} → (行号, 代码, 文本)。"""
    for m in re.finditer(r"\{\s*\"([RMNH])\"\s*,\s*\"", src):
        lineno = src.count("\n", 0, m.start()) + 1
        code = m.group(1)
        lits = _str_literals(src, m.end() - 1)
        if not lits:
            continue
        yield lineno, code, lits[0][0]


def topic_line_counts(src: str) -> list[tuple[int, int]]:
    """话题库：每个 topic 的 (起始行, 行数)。"""
    counts: list[tuple[int, int]] = []
    for m in re.finditer(r"lines\s*=\s*\{", src):
        start_line = src.count("\n", 0, m.start()) + 1
        depth = 1
        i = m.end()
        while i < len(src) and depth:
            if src[i] == "{":
                depth += 1
            elif src[i] == "}":
                depth -= 1
            i += 1
        block = src[m.end():i]
        n = len(re.findall(r"\{\s*\"[RMNH]\"", block))
        counts.append((start_line, n))
    return counts


def classify(path: Path, root: Path) -> str | None:
    rel = path.relative_to(root).as_posix()
    if rel in EXEMPT:
        return None
    if re.match(r"characters/[^/]+/story_\d+_", rel):
        return "主线"
    if re.match(r"characters/[^/]+/dialogue\.lua$", rel):
        return "话题库"
    if rel.startswith("system/"):
        return None
    return "日常"


def check_file(path: Path, root: Path) -> list[str]:
    rel = path.relative_to(root).as_posix()
    tier = classify(path, root)
    if tier is None:
        return []
    src = path.read_text(encoding="utf-8")
    errors: list[str] = []
    lines: list[Line] = []

    for lineno, text, color, bold in iter_ui_text(src):
        lines.append(Line(rel, lineno, text, color, bold))

    for lineno, code, text in iter_bank_lines(src):
        lines.append(Line(rel, lineno, text, None if code == "H" else _bank_color(code), bold=False))

    def err(lineno: int, msg: str) -> None:
        errors.append(f"{rel}:{lineno}: {msg}")

    yellow: list[Line] = []

    for line in lines:
        text = line.text.strip()
        color = line.color
        # 空行
        if text == "":
            err(line.lineno, "空行（禁 ui.text(\"\")，留白靠分段与切分）")
            continue
        # 颜色白名单
        if color is not None and color not in COLORS:
            err(line.lineno, f"未知颜色 {color!r}（白名单 {sorted(COLORS)}）")
            color = None
        # 单行长度
        if len(text) > MAX_LINE_CHARS:
            err(line.lineno, f"单行 {len(text)} 字 > {MAX_LINE_CHARS}：{text[:20]}…")
        # 标题行
        if TITLE_RE.match(text):
            if color != "cyan":
                err(line.lineno, f"标题行必须 cyan（当前 {color}）：{text}")
            elif not line.bold:
                err(line.lineno, f"标题行必须 bold：{text}")
            if not _is_auto_event(src):
                err(line.lineno, "标题行只允许出现在自动事件（on_day_begin）里")
        # cyan 只做标题
        if color == "cyan" and not TITLE_RE.match(text):
            err(line.lineno, f"cyan 只用于标题行（当前：{text[:24]}）")
        # 台词：角色色校验
        m = DIALOGUE_RE.match(text)
        if m:
            name, _ = m.group(1), m.group(2)
            expected = CHAR_COLORS.get(name)
            if expected is not None and color != expected:
                err(line.lineno, f"{name}的台词必须是 {expected}（当前 {color}）")
            if color in FUNCTION_COLORS:
                err(line.lineno, f"功能性颜色 {color} 不能用于台词（{FUNCTION_COLORS[color]}专用）")
        # gray 只做结算
        if color == "gray" and not SETTLE_RE.match(text):
            err(line.lineno, f"gray 只用于结算行（当前：{text[:24]}）")
        if color == "gray" and SETTLE_RE.match(text):
            if "  " in text:
                err(line.lineno, "结算里出现连续半角空格，项之间用全角空格「　」")
            items = re.findall(r"[+-]\d|×\d", text)
            if len(items) >= 2 and "　" not in text:
                err(line.lineno, "多项结算之间用全角空格「　」分隔")
        if color == "yellow":
            yellow.append(line)
        # 话题表 R/M 行不要重复名字前缀
        if tier == "话题库" and color == CHAR_COLORS.get("灵梦") and DIALOGUE_RE.match(text):
            if text.startswith(("灵梦：", "灵梦:")):
                err(line.lineno, "话题表 R 行不要写名字前缀（display() 会自动拼）")
        if tier == "话题库" and color == CHAR_COLORS.get("魔理沙") and DIALOGUE_RE.match(text):
            if text.startswith(("魔理沙：", "魔理沙:")):
                err(line.lineno, "话题表 M 行不要写名字前缀（display() 会自动拼）")

    # 黄线：每文件至多 2 处（盖章 + 收尾强调）
    if len(yellow) > 2:
        err(yellow[2].lineno, f"yellow 每文件最多 2 处（当前 {len(yellow)}）")

    # 选项
    menus = list(re.finditer(r"ui\.ask_choice\s*\(", src))
    tier_rule = TIERS[tier]
    lo_m, hi_m = tier_rule["menus"]
    if not (lo_m <= len(menus) <= hi_m):
        errors.append(f"{rel}: {tier}事件应有 {lo_m}~{hi_m} 个选项点（当前 {len(menus)}）")
    for m in menus:
        lineno = src.count("\n", 0, m.start()) + 1
        opts = _choice_options(src, m.end())
        if not (CHOICE_MENU[0] <= len(opts) <= CHOICE_MENU[1]):
            errors.append(
                f"{rel}:{lineno}: 选项点应有 {CHOICE_MENU[0]}~{CHOICE_MENU[1]} 个选项（当前 {len(opts)}）")
        for opt in opts:
            if not (CHOICE_MIN <= len(opt) <= CHOICE_MAX):
                errors.append(
                    f"{rel}:{lineno}: 选项「{opt}」长度 {len(opt)}，应在 {CHOICE_MIN}~{CHOICE_MAX} 字")

    # 行数与话题条目
    narrative = [ln for ln in lines if ln.color != "gray" or SETTLE_RE.match(ln.text.strip())]
    if tier == "话题库":
        for start, n in topic_line_counts(src):
            if not (TOPIC_LINES[0] <= n <= TOPIC_LINES[1]):
                errors.append(
                    f"{rel}:{start}: 话题条目 {n} 行，应在 {TOPIC_LINES[0]}~{TOPIC_LINES[1]} 行")
    else:
        lo, hi = tier_rule["lines"]
        n = len(narrative)
        # 分支事件按分支计：上限 × 顶层分支数（if/elseif/else 与多场景）
        top_branches = len(re.findall(r"^        (?:elseif\b|else\b)", src, re.MULTILINE))
        scenes = len(re.findall(r"ui\.set_background\(", src))
        branches = max(1, min(4, top_branches + 1), scenes)
        if not (lo <= n <= hi * branches):
            errors.append(
                f"{rel}: {tier}事件 {n} 行叙事，应在 {lo}~{hi * branches} 行（{branches} 个分支/场景）")

    return errors


def _bank_color(code: str) -> str:
    return {"R": "pink", "M": "orange", "N": "white", "H": ""}[code]


def _is_auto_event(src: str) -> bool:
    return bool(re.search(r"on_event\s*=\s*\"on_day_begin\"", src))


def _choice_options(src: str, start: int) -> list[str]:
    """解析 ask_choice({ "a", "b" }) 里的选项文本。"""
    end = src.find("}", start)
    if end < 0:
        return []
    block = src[start:end]
    return [v for v, _ in _str_literals(block, 0)]


def check_root(root: Path) -> tuple[list[str], int]:
    """检查整个目录，返回 (违规列表, 已检查剧本数)。"""
    errors: list[str] = []
    checked = 0
    for path in sorted(root.rglob("*.lua")):
        errors.extend(check_file(path, root))
        if classify(path, root) is not None:
            checked += 1
    return errors, checked


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="文本规范检查（docs/文本规范.md）")
    ap.add_argument("--root", default="Data/scenarios", help="剧本目录")
    ap.add_argument("--quiet", action="store_true", help="只输出违规")
    args = ap.parse_args(argv)

    root = Path(args.root)
    if not root.is_dir():
        print(f"目录不存在：{root}", file=sys.stderr)
        return 2

    all_errors, checked = check_root(root)

    if all_errors:
        for e in all_errors:
            print(e)
        print(f"\n{len(all_errors)} 处违规（检查 {checked} 个剧本）")
        return 1

    if not args.quiet:
        print(f"文本规范检查通过（{checked} 个剧本）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
