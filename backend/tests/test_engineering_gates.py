"""工程门禁自测：check_data.py 与 check_workflow.py 的正反例回归（TASK-003/005）。"""
from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _load_tool(name: str):
    path = REPO_ROOT / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_check_data_passes_on_repo():
    check_data = _load_tool("check_data")
    errors = check_data.check_repo(REPO_ROOT)
    assert errors == [], f"当前仓库应通过 check_data.py，但发现：\n" + "\n".join(errors)


def test_check_data_catches_common_regressions(tmp_path):
    """验证 check_data 能拦截重复 YAML 键、错误 favorite_items、非法 require_time/date_scene 与旧制阈值。"""
    check_data = _load_tool("check_data")

    # 拷贝最小可运行结构到 tmp_path
    shutil.copytree(REPO_ROOT / "Data", tmp_path / "Data")
    shutil.copytree(REPO_ROOT / "protocol", tmp_path / "protocol")
    # 资源只建空占位文件即可（校验存在性）
    for p in (REPO_ROOT / "resources").rglob("*"):
        if p.is_file():
            dst = tmp_path / p.relative_to(REPO_ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(b"")

    # 1. 注入中文显示名到 favorite_items + 死字段 events
    marisa = tmp_path / "Data/characters/marisa.yaml"
    marisa.write_text(
        marisa.read_text(encoding="utf-8").replace("glowing_mushroom", "发光蘑菇")
        + "\nevents: ['story/intro']\n",
        encoding="utf-8",
    )

    # 2. 注入非法 require_time / date_scene / require_scene + 旧制 1→2 阈值
    bad_lua = tmp_path / "Data/scenarios/characters/reimu/daily_bad.lua"
    bad_lua.write_text(
        """-- 1→2 档测试
return {
    on_event = "story:reimu_bad_test",
    hub = {
        char = "reimu",
        label = "坏事件",
        order = 99,
        require_relation = 10,
        require_time = "midnight",
        require_scene = "nowhere",
        date_scene = "nowhere",
    },
    execute = function() end
}
""",
        encoding="utf-8",
    )

    errors = check_data.check_repo(tmp_path)
    joined = "\n".join(errors)
    assert "favorite_items" in joined
    assert "死字段" in joined
    assert "require_time" in joined
    assert "require_scene" in joined
    assert "date_scene" in joined
    assert "旧制" in joined

    # 3. 单独注入重复 YAML 键，确认严格解析报错
    scenes = tmp_path / "Data/config/scenes.yaml"
    scenes.write_text("regions:\n" + scenes.read_text(encoding="utf-8"), encoding="utf-8")
    dup_errors = "\n".join(check_data.check_repo(tmp_path))
    assert "duplicate key" in dup_errors


def test_check_workflow_passes_on_repo():
    check_workflow = _load_tool("check_workflow")
    tasks, errors = check_workflow.validate_tasks(REPO_ROOT / "docs/workflow/tasks", REPO_ROOT)
    assert errors == [], f"工单协议校验失败：\n" + "\n".join(errors)
    assert len(tasks) >= 1


def test_check_workflow_catches_cycle_and_unapproved_ready(tmp_path):
    check_workflow = _load_tool("check_workflow")
    tdir = tmp_path / "docs/workflow/tasks"
    tdir.mkdir(parents=True)

    base = {
        "schema_version": 1,
        "title": "test",
        "type": "bug",
        "risk": "low",
        "priority": "normal",
        "spec_revision": 1,
        "objective": "obj",
        "scope": {"allowed_paths": ["a.py"], "allowed_actions": ["edit"]},
        "acceptance": [{"id": "AC-01", "criterion": "ok", "method": "pytest"}],
        "verification": {"commands": ["pytest"]},
        "approval": {"granted": False, "by": None, "source": None, "spec_revision": None},
        "history": [],
    }
    t1 = dict(base, id="TASK-901", status="READY", dependencies=["TASK-902"])
    t2 = dict(base, id="TASK-902", status="DRAFT", dependencies=["TASK-901"])
    (tdir / "TASK-901.yaml").write_text(yaml.safe_dump(t1, allow_unicode=True), encoding="utf-8")
    (tdir / "TASK-902.yaml").write_text(yaml.safe_dump(t2, allow_unicode=True), encoding="utf-8")

    _, errors = check_workflow.validate_tasks(tdir, tmp_path)
    joined = "\n".join(errors)
    assert "approval.granted" in joined
    assert "依赖循环" in joined


def test_resume_tool_outputs_overview_and_task_brief():
    resume = _load_tool("resume")
    overview, code = resume.format_overview(REPO_ROOT)
    assert code == 0
    assert "Etera_Game 新会话只读恢复简报" in overview
    assert "工单协议健康 : PASS" in overview

    brief, bcode = resume.format_task_brief(REPO_ROOT, "TASK-001")
    assert bcode == 0
    assert "TASK-001" in brief
    assert "允许路径" in brief
