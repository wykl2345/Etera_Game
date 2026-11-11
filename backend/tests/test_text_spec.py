"""文本规范回归：`docs/文本规范.md`（ADR-0010）的机械可判定部分。

跑的是 `tools/check_text.py`，保证 Data/scenarios 下的剧本与话题库始终合规。
文风类规则（语气描写/空动作/陈词比喻）不在自动化范围内，见规范 §6。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = REPO_ROOT / "Data" / "scenarios"


def _load_checker():
    spec = importlib.util.spec_from_file_location("check_text", REPO_ROOT / "tools" / "check_text.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module  # dataclass 需要模块已注册
    spec.loader.exec_module(module)
    return module


check_text = _load_checker()


def test_all_scenarios_follow_text_spec():
    errors, checked = check_text.check_root(SCENARIOS)
    assert checked >= 10, f"只检查到 {checked} 个剧本，目录结构可能变了"
    assert errors == [], "文本规范违规：\n" + "\n".join(errors)


@pytest.mark.parametrize(
    "snippet, expected",
    [
        ('ui.text("", "white")', "空行"),
        ('ui.text("灵梦：你来了。", "white")', "必须是 pink"),
        ('ui.text("魔理沙：哟。", "yellow")', "不能用于台词"),
        ('ui.text("你假装没看见。", "gray")', "gray 只用于结算"),
        ('ui.text("（好感 +3 体力 -5）", "gray")', "全角空格"),
        ('ui.text("夜色从山脊那边漫过来，灯一盏一盏亮起，远处的村子安静得像是睡着了，只有檐下的风铃还在响，一下，又一下。", "white")', "单行"),
    ],
)
def test_checker_catches_known_violations(tmp_path, snippet, expected):
    """反例：检查器必须真的抓得住规范禁止的写法。"""
    script = tmp_path / "story" / "intro_variant.lua"
    script.parent.mkdir(parents=True)
    script.write_text(
        "return {\n    on_event = \"on_game_start\",\n    execute = function()\n"
        f"        {snippet}\n"
        "    end,\n}\n",
        encoding="utf-8",
    )
    errors, _ = check_text.check_root(tmp_path)
    assert any(expected in e for e in errors), f"没有抓到「{expected}」：{errors}"
