"""约会事件（date_*）回归：Hub 门槛、三档分支后果、完成隐藏。

覆盖 5 个约会场景（夜市 / 森林 / 雨 / 自宅 / 后山），每个场景跑一遍三选一，
校验好感增量、物品、地点/时段切换与完成旗标。
"""
import threading
import time
from pathlib import Path

import pytest

from engine.bootstrap import init_engine
from engine.script_runner import UIOutput
from engine.sandbox import LUPA_AVAILABLE
from ws_gateway import _hub_payload

SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "Data" / "scenarios"

pytestmark = pytest.mark.skipif(not LUPA_AVAILABLE, reason="lupa 不可用")


class _Out(UIOutput):
    def __init__(self) -> None:
        self.messages = []

    def send(self, msg):
        self.messages.append(msg)


def _bundle(tmp_path):
    out = _Out()
    bundle = init_engine(
        out,
        scripts_dir=str(SCRIPTS_DIR),
        characters_dir=str(SCRIPTS_DIR.parent / "characters"),
        saves_dir=str(tmp_path),
        debug_mode=True,
    )
    bundle.ctx.set_location("hakurei_shrine")   # 与灵梦同场景
    return bundle, out


def _wait_choice(out, first_option: str, timeout: float = 8.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        for m in out.messages:
            if (m["type"] == "ui.ask_choice"
                    and m["payload"]["options"]
                    and m["payload"]["options"][0] == first_option):
                return m
        time.sleep(0.05)
    return None


def _play(bundle, out, event: str, first_option: str, choice_index: int) -> None:
    bus, sched = bundle.bus, bundle.scheduler
    t = threading.Thread(target=lambda: bus.emit(event), daemon=True)
    t.start()
    m = _wait_choice(out, first_option)
    assert m is not None, f"{event} 未抛出选项"
    sched.resolve_wait(m["requestId"], choice_index=choice_index)
    t.join(timeout=8)
    assert not t.is_alive(), f"{event} 未正常结束"


def _relations(bundle):
    return bundle.ctx.get_character_relation("reimu")


# (事件名, hub 文案, 首个选项, 好感门槛, 前置 flag, 完成 flag, 期望地点, 期望时段, 三个分支好感增量)
CASES = [
    ("story:reimu_date_nightmarket", "带她去夜市", "买一串团子",
     700, "story_02_done", "date_nightmarket_done", "market", "evening", (40, 30, 14)),
    ("story:reimu_date_forest", "陪她去采菌子", "跟紧她走",
     700, "story_02_done", "date_forest_done", "magic_forest", "afternoon", (40, 30, 16)),
    ("story:reimu_date_rain", "雨天去看她", "外套先给她披着",
     1050, "story_03_done", "date_rain_done", "hakurei_shrine", "afternoon", (40, 28, 33)),
    ("story:reimu_date_home", "请她到家坐坐", "进来屋里坐坐吧",
     1050, "story_03_done", "date_home_done", "home", "evening", (40, 14, 35)),
    ("story:reimu_date_stars", "陪她夜巡后山", "这粗线画的是哪条",
     1050, "story_03_done", "date_stars_done", "hakurei_shrine", "night", (40, 36, 22)),
]


class TestDateHubGating:
    """按钮出现条件：好感门槛 + 前置剧情；完成后隐藏。"""

    def test_hidden_before_threshold(self, tmp_path):
        b, _ = _bundle(tmp_path)
        b.ctx.set_character_relation("reimu", 690)
        events = {x["event"] for x in _hub_payload(b)["buttons"]}
        assert "story:reimu_date_nightmarket" not in events

        b.ctx.set_character_relation("reimu", 700)
        b.ctx.set_global_flag("reimu", "story_02_done", True)
        rows = {x["event"]: x for x in _hub_payload(b)["buttons"]}
        assert rows["story:reimu_date_nightmarket"]["available"] is True
        assert rows["story:reimu_date_forest"]["available"] is True
        # 恋爱档的两个场景仍需要 story_03_done
        assert "story:reimu_date_rain" not in rows

    def test_requires_previous_story(self, tmp_path):
        b, _ = _bundle(tmp_path)
        b.ctx.set_character_relation("reimu", 1500)
        b.ctx.set_global_flag("reimu", "story_02_done", True)
        rows = {x["event"] for x in _hub_payload(b)["buttons"]}
        assert "story:reimu_date_nightmarket" in rows
        assert "story:reimu_date_rain" not in rows, "未完成 3/4 不应出现恋爱档约会"

        b.ctx.set_global_flag("reimu", "story_03_done", True)
        rows = {x["event"] for x in _hub_payload(b)["buttons"]}
        assert {"story:reimu_date_rain", "story:reimu_date_home",
                "story:reimu_date_stars"} <= rows

    def test_hidden_after_done(self, tmp_path):
        b, out = _bundle(tmp_path)
        b.ctx.set_character_relation("reimu", 800)
        b.ctx.set_global_flag("reimu", "story_02_done", True)
        _play(b, out, "story:reimu_date_nightmarket", "买一串团子", 1)
        events = {x["event"] for x in _hub_payload(b)["buttons"]}
        assert "story:reimu_date_nightmarket" not in events


class TestDateBranches:
    """三档分支：好感增量、物品、地点时段、完成旗标。"""

    @pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
    def test_all_branches(self, tmp_path, case):
        event, label, first_opt, need_rel, need_flag, done_flag, loc, tod, deltas = case
        for idx, delta in enumerate(deltas, start=1):
            b, out = _bundle(tmp_path)
            b.ctx.set_character_relation("reimu", 1500)
            b.ctx.set_global_flag("reimu", "story_02_done", True)
            b.ctx.set_global_flag("reimu", "story_03_done", True)

            _play(b, out, event, first_opt, idx)

            assert _relations(b) == 1500 + delta, f"{event} 分支 {idx} 好感增量"
            assert b.ctx.get_global_flag("reimu", done_flag) is True
            assert b.ctx.get_location() == loc
            assert b.ctx.get_time_of_day().value == tod

    def test_nightmarket_gives_dango(self, tmp_path):
        b, out = _bundle(tmp_path)
        b.ctx.set_character_relation("reimu", 800)
        b.ctx.set_global_flag("reimu", "story_02_done", True)
        _play(b, out, "story:reimu_date_nightmarket", "买一串团子", 1)
        assert b.ctx.get_item_count("团子") == 1

    def test_forest_gives_mushroom(self, tmp_path):
        b, out = _bundle(tmp_path)
        b.ctx.set_character_relation("reimu", 800)
        b.ctx.set_global_flag("reimu", "story_02_done", True)
        _play(b, out, "story:reimu_date_forest", "跟紧她走", 1)
        assert b.ctx.get_item_count("glowing_mushroom") == 1

    def test_events_log_history(self, tmp_path):
        b, out = _bundle(tmp_path)
        b.ctx.set_character_relation("reimu", 1500)
        b.ctx.set_global_flag("reimu", "story_03_done", True)
        _play(b, out, "story:reimu_date_stars", "这粗线画的是哪条", 1)
        entry = b.ctx.get_character("reimu").history[0]
        assert entry["title"] == "后山的星星"
        assert "好感度" in entry["changes"]
