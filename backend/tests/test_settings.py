"""全局配置（Data/config/game_settings.yaml）回归。

背景：这份 YAML 曾经没有任何代码读取（写什么都"不生效"），
现在只接 game.start_* 三项，缺省值与旧硬编码一致。见 ADR-0012。
"""
from pathlib import Path

import pytest

from engine.settings import (
    DEFAULT_START_DAY,
    DEFAULT_START_LOCATION,
    DEFAULT_START_TIME_OF_DAY,
    GameSettings,
)

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "Data"
CHARACTERS_DIR = DATA_DIR / "characters"


class FakeOutput:
    def __init__(self) -> None:
        self.messages = []

    def send(self, msg) -> None:
        self.messages.append(msg)


def _write_settings(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "game_settings.yaml"
    path.write_text(text, encoding="utf-8")
    return path


class TestGameSettings:
    def test_missing_file_falls_back_to_defaults(self, tmp_path):
        settings = GameSettings.load(tmp_path / "nope.yaml")
        assert settings.start_day == DEFAULT_START_DAY
        assert settings.start_time_of_day == DEFAULT_START_TIME_OF_DAY
        assert settings.start_location == DEFAULT_START_LOCATION

    def test_none_path_uses_defaults(self):
        settings = GameSettings.load(None)
        assert settings.start_location == "home"

    def test_reads_start_fields(self, tmp_path):
        path = _write_settings(tmp_path, """
game:
  start_day: 3
  start_time_of_day: evening
  start_location: market
""")
        settings = GameSettings.load(path)
        assert (settings.start_day, settings.start_time_of_day, settings.start_location) == (
            3, "evening", "market",
        )

    def test_invalid_values_fall_back(self, tmp_path, caplog):
        path = _write_settings(tmp_path, """
game:
  start_day: 0
  start_time_of_day: midnight
  start_location: ""
""")
        with caplog.at_level("WARNING"):
            settings = GameSettings.load(path)
        assert settings.start_day == DEFAULT_START_DAY
        assert settings.start_time_of_day == DEFAULT_START_TIME_OF_DAY
        assert settings.start_location == DEFAULT_START_LOCATION
        assert "start_day" in caplog.text
        assert "start_time_of_day" in caplog.text

    def test_broken_yaml_does_not_block_startup(self, tmp_path, caplog):
        path = _write_settings(tmp_path, "game: [unclosed\n")
        with caplog.at_level("WARNING"):
            settings = GameSettings.load(path)
        assert settings.start_location == "home"
        assert "解析失败" in caplog.text

    def test_repo_config_is_readable_and_matches_runtime_defaults(self):
        """仓库里真实的 game_settings.yaml 必须能被解析（防止再次变成死配置）。"""
        settings = GameSettings.load(DATA_DIR / "config" / "game_settings.yaml")
        assert settings.start_day == 1
        assert settings.start_time_of_day == "morning"
        assert settings.start_location == "home"   # 与接入前硬编码一致


class TestStartStateAppliedToEngine:
    def _init(self, tmp_path: Path, text: str):
        from engine.bootstrap import init_engine

        settings_path = _write_settings(tmp_path, text)
        return init_engine(
            FakeOutput(),
            scripts_dir=DATA_DIR / "scenarios",
            characters_dir=CHARACTERS_DIR,
            saves_dir=tmp_path / "saves",
            settings_config=settings_path,
        )

    def test_init_engine_applies_start_state(self, tmp_path):
        bundle = self._init(tmp_path, """
game:
  start_day: 5
  start_time_of_day: night
  start_location: hakurei_shrine
""")
        assert bundle.ctx.get_day() == 5
        assert bundle.ctx.get_time_of_day().value == "night"
        assert bundle.ctx.get_location() == "hakurei_shrine"
        assert bundle.settings.start_day == 5

    def test_reset_game_restores_start_state(self, tmp_path):
        from engine.bootstrap import reset_game

        bundle = self._init(tmp_path, """
game:
  start_day: 2
  start_time_of_day: afternoon
  start_location: market
""")
        # 玩家玩了一阵 → 状态被改
        bundle.ctx.set_day(9)
        bundle.ctx.set_time_of_day("night")
        bundle.ctx.set_location("home")
        bundle.ctx.set_global_flag("story", "intro_completed", True)

        reset_game(bundle)

        assert bundle.ctx.get_day() == 2
        assert bundle.ctx.get_time_of_day().value == "afternoon"
        assert bundle.ctx.get_location() == "market"
        assert bundle.ctx.get_global_flag("story", "intro_completed") is None

    def test_unknown_start_location_warns(self, tmp_path, caplog):
        with caplog.at_level("WARNING"):
            self._init(tmp_path, """
game:
  start_location: atlantis
""")
        assert "atlantis" in caplog.text
