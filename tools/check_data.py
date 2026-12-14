#!/usr/bin/env python3
"""数据、配置与剧本交叉完整性检查器（TASK-005 / T-08 / ADR-0011 / ADR-0012）。

检查项：
1. 严格 YAML 解析（禁止重复键，如 scenes.yaml 重复 regions:）
2. ADR-0012 死字段门禁（各 YAML 顶层/字段白名单校验）
3. 跨表引用完整性：
   - characters/*.yaml 的 favorite_items 必须存在于 Data/items/items.yaml
   - characters/*.yaml 的 base_location 必须存在于 Data/config/scenes.yaml
   - shops.yaml 的商品必须存在于 items.yaml
   - scenes.yaml 的 region / shop / background / music 引用合法且资源存在
   - game_settings.yaml 的 start_location / start_time_of_day 合法
4. 剧本 Hub & 资产 & 数值档位检查（T-08）：
   - hub.char / hub.date_scene / hub.require_time / stamina_cost / daily_limit 合法
   - 非系统钩子（非 on_*）的 on_event 全局唯一；hide_flag 全局唯一
   - 非自检剧本的 ui.set_background / ui.cg / ui.show_character 资源文件真实存在
   - ADR-0011 档位守卫（标明 1→2 / 2→3 / 3→4 档或含 story_01/02/03_done 的剧本不得使用旧制 0~100 阈值）
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

import yaml


class _StrictSafeLoader(yaml.SafeLoader):
    """拒绝重复键的 YAML SafeLoader。"""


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


# ADR-0012 允许字段白名单（未接入加载器的字段禁止滞留 YAML）
ALLOWED_CHAR_KEYS = {
    "id",
    "name",
    "title",
    "description",
    "age",
    "gender",
    "base_stats",
    "stats",
    "base_relation",
    "relation",
    "base_location",
    "location",
    "tags",
    "default_flags",
    "favorite_items",
}
ALLOWED_GAME_SETTINGS_ROOT = {"engine_version", "game"}
ALLOWED_GAME_SETTINGS_GAME = {"title", "description", "start_day", "start_time_of_day", "start_location"}
ALLOWED_SCENES_ROOT = {"default_music", "regions", "scenes"}
ALLOWED_SCENE_KEYS = {"name", "region", "desc", "sleep", "sleep_require_flag", "can_rest", "shop", "background", "music", "music_night"}
VALID_HUB_CATEGORIES = {
    "main_story", "arc_story", "daily_story", "date", "dialogue",
    "action", "system", "rest", "warning", "danger", "mystery", "economy",
}
ALLOWED_ITEM_KEYS = {"name", "price", "gift_value", "desc", "category", "giftable", "usable", "use_event", "use_effects"}
ALLOWED_SHOP_KEYS = {"name", "items", "markup"}
ALLOWED_COMPANION_ROOT = {"greet", "sleep_parting"}

EXEMPT_SCENARIOS = {
    "system/dsl_selftest.lua",
}

AUDIO_EXTS = (".mp3", ".wav", ".ogg")


def _extract_lua_block(src: str, field: str) -> str | None:
    m = re.search(rf"\b{field}\s*=\s*\{{", src)
    if not m:
        return None
    depth = 1
    i = m.end()
    while i < len(src) and depth > 0:
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
        i += 1
    return src[m.end() : i - 1]


def _audio_exists(music_dir: Path, track_id: str) -> bool:
    return any((music_dir / f"{track_id}{ext}").exists() for ext in AUDIO_EXTS)


def check_repo(repo_root: Path) -> list[str]:
    errors: list[str] = []
    data_dir = repo_root / "Data"
    res_dir = repo_root / "resources"
    schema_path = repo_root / "protocol" / "ws_schema.json"

    if schema_path.exists():
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        valid_times = set(schema["constants"]["valid_times"])
    else:
        valid_times = {"morning", "afternoon", "evening", "night", "dawn"}

    # 1. 严格解析全部 Data/**/*.yaml
    parsed_yaml: dict[str, Any] = {}
    for yp in sorted(data_dir.rglob("*.yaml")):
        rel = yp.relative_to(repo_root).as_posix()
        try:
            parsed_yaml[rel] = load_yaml_strict(yp)
        except Exception as exc:
            errors.append(f"{rel}: 严格 YAML 校验失败: {exc}")

    # 2. items.yaml
    items_data = parsed_yaml.get("Data/items/items.yaml") or {}
    items_map: dict[str, Any] = items_data.get("items") if isinstance(items_data, dict) else {}
    if not isinstance(items_map, dict):
        errors.append("Data/items/items.yaml: 缺少 items 映射")
        items_map = {}
    for item_id, spec in items_map.items():
        if not isinstance(spec, dict):
            errors.append(f"Data/items/items.yaml: 物品 '{item_id}' 必须是映射")
            continue
        extra = set(spec.keys()) - ALLOWED_ITEM_KEYS
        if extra:
            errors.append(f"Data/items/items.yaml: 物品 '{item_id}' 存在未登记字段 {sorted(extra)}")
        if "use_event" in spec and not str(spec.get("use_event") or "").strip():
            errors.append(f"Data/items/items.yaml: 物品 '{item_id}' 的 use_event 不能为空字符串")

    # 3. shops.yaml
    shops_data = parsed_yaml.get("Data/shops/shops.yaml") or {}
    shops_map: dict[str, Any] = shops_data.get("shops") if isinstance(shops_data, dict) else {}
    if not isinstance(shops_map, dict):
        errors.append("Data/shops/shops.yaml: 缺少 shops 映射")
        shops_map = {}
    for shop_id, spec in shops_map.items():
        if not isinstance(spec, dict):
            errors.append(f"Data/shops/shops.yaml: 商店 '{shop_id}' 必须是映射")
            continue
        extra = set(spec.keys()) - ALLOWED_SHOP_KEYS
        if extra:
            errors.append(f"Data/shops/shops.yaml: 商店 '{shop_id}' 存在未登记字段 {sorted(extra)}")
        for item_id in spec.get("items") or []:
            if item_id not in items_map:
                errors.append(f"Data/shops/shops.yaml: 商店 '{shop_id}' 引用了不存在的物品 ID '{item_id}'")

    # 4. scenes.yaml
    scenes_data = parsed_yaml.get("Data/config/scenes.yaml") or {}
    regions_map: dict[str, Any] = {}
    scenes_map: dict[str, Any] = {}
    bg_dir = res_dir / "images" / "backgrounds"
    cg_dir = res_dir / "images" / "cg"
    char_img_dir = res_dir / "images" / "characters"
    music_dir = res_dir / "audio" / "music"

    if isinstance(scenes_data, dict):
        extra_root = set(scenes_data.keys()) - ALLOWED_SCENES_ROOT
        if extra_root:
            errors.append(f"Data/config/scenes.yaml: 存在未登记顶层字段 {sorted(extra_root)}")
        default_music = scenes_data.get("default_music")
        if default_music and not _audio_exists(music_dir, str(default_music)):
            errors.append(f"Data/config/scenes.yaml: default_music '{default_music}' 找不到音频文件")
        regions_map = scenes_data.get("regions") or {}
        scenes_map = scenes_data.get("scenes") or {}
        for rid, rspec in regions_map.items():
            if not isinstance(rspec, dict):
                continue
            for adj in rspec.get("adjacent") or []:
                if adj not in regions_map:
                    errors.append(f"Data/config/scenes.yaml: 区域 '{rid}' 引用了不存在的相邻区域 '{adj}'")
            ent = rspec.get("entrance")
            if ent and ent not in scenes_map:
                errors.append(f"Data/config/scenes.yaml: 区域 '{rid}' 的 entrance '{ent}' 不在 scenes 中")
        for sid, sspec in scenes_map.items():
            if not isinstance(sspec, dict):
                continue
            extra = set(sspec.keys()) - ALLOWED_SCENE_KEYS
            if extra:
                errors.append(f"Data/config/scenes.yaml: 地点 '{sid}' 存在未登记字段 {sorted(extra)}")
            reg = sspec.get("region")
            if reg and reg not in regions_map:
                errors.append(f"Data/config/scenes.yaml: 地点 '{sid}' 引用了不存在的区域 '{reg}'")
            shop = sspec.get("shop")
            if shop and shop not in shops_map:
                errors.append(f"Data/config/scenes.yaml: 地点 '{sid}' 引用了不存在的商店 '{shop}'")
            bg = sspec.get("background") or sid
            if not (bg_dir / f"{bg}.png").exists():
                errors.append(f"Data/config/scenes.yaml: 地点 '{sid}' 的背景 '{bg}' 不存在于 resources/images/backgrounds/")
            for mfield in ("music", "music_night"):
                mus = sspec.get(mfield)
                if mus and not _audio_exists(music_dir, str(mus)):
                    errors.append(f"Data/config/scenes.yaml: 地点 '{sid}' 的 {mfield} '{mus}' 找不到音频文件")

    # 5. game_settings.yaml（ADR-0012）
    gs_data = parsed_yaml.get("Data/config/game_settings.yaml")
    if isinstance(gs_data, dict):
        extra_root = set(gs_data.keys()) - ALLOWED_GAME_SETTINGS_ROOT
        if extra_root:
            errors.append(f"Data/config/game_settings.yaml: 违反 ADR-0012，存在未接入顶层字段 {sorted(extra_root)}")
        game_sec = gs_data.get("game") or {}
        if isinstance(game_sec, dict):
            extra_g = set(game_sec.keys()) - ALLOWED_GAME_SETTINGS_GAME
            if extra_g:
                errors.append(f"Data/config/game_settings.yaml: 违反 ADR-0012，存在未接入 game.* 字段 {sorted(extra_g)}")
            st = game_sec.get("start_time_of_day")
            if st and st not in valid_times:
                errors.append(f"Data/config/game_settings.yaml: 非法 start_time_of_day '{st}'")
            sl = game_sec.get("start_location")
            if sl and scenes_map and sl not in scenes_map:
                errors.append(f"Data/config/game_settings.yaml: start_location '{sl}' 不在 scenes.yaml 中")

    # 6. characters/*.yaml
    char_ids: set[str] = set()
    for rel, cdata in parsed_yaml.items():
        if not rel.startswith("Data/characters/"):
            continue
        if not isinstance(cdata, dict) or not cdata.get("id"):
            errors.append(f"{rel}: 缺少有效 id")
            continue
        cid = str(cdata["id"])
        char_ids.add(cid)
        extra = set(cdata.keys()) - ALLOWED_CHAR_KEYS
        if extra:
            errors.append(f"{rel}: 违反 ADR-0012，存在未被加载器使用的死字段 {sorted(extra)}")
        loc = cdata.get("base_location") or cdata.get("location")
        if loc and scenes_map and loc not in scenes_map:
            errors.append(f"{rel}: base_location '{loc}' 不在 scenes.yaml 中")
        for fav in cdata.get("favorite_items") or []:
            if fav not in items_map:
                errors.append(
                    f"{rel}: favorite_items '{fav}' 不在 Data/items/items.yaml 的键中（必须写物品 ID 而非显示名）"
                )

    # 6.5 companion.yaml（ADR-0012 / ADR-0013）
    comp_data = parsed_yaml.get("Data/config/companion.yaml")
    if isinstance(comp_data, dict):
        extra_comp = set(comp_data.keys()) - ALLOWED_COMPANION_ROOT
        if extra_comp:
            errors.append(f"Data/config/companion.yaml: 存在未登记顶层字段 {sorted(extra_comp)}")
        for sec in ALLOWED_COMPANION_ROOT:
            sec_map = comp_data.get(sec)
            if sec_map is None:
                continue
            if not isinstance(sec_map, dict):
                errors.append(f"Data/config/companion.yaml: {sec} 必须是角色映射")
                continue
            for cid in sec_map:
                if char_ids and str(cid) not in char_ids:
                    errors.append(f"Data/config/companion.yaml: {sec}.{cid} 不在 Data/characters/ 中")

    # 7. Lua 剧本 Hub 字段、唯一性、资源引用与 ADR-0011 档位一致性
    seen_events: dict[str, str] = {}
    seen_hide_flags: dict[str, str] = {}
    scenarios_dir = data_dir / "scenarios"
    for lp in sorted(scenarios_dir.rglob("*.lua")):
        rel_sc = lp.relative_to(scenarios_dir).as_posix()
        rel = lp.relative_to(repo_root).as_posix()
        if rel_sc in EXEMPT_SCENARIOS:
            continue
        src = lp.read_text(encoding="utf-8")

        ev_m = re.search(r'\bon_event\s*=\s*"([^"]+)"', src)
        if ev_m:
            ev_name = ev_m.group(1)
            if not ev_name.startswith("on_"):
                if ev_name in seen_events:
                    errors.append(f"{rel}: on_event '{ev_name}' 与 {seen_events[ev_name]} 重复")
                seen_events[ev_name] = rel

        # 资源引用校验
        for bg in sorted(set(re.findall(r'ui\.set_background\(\s*"([^"]+)"', src))):
            if not (bg_dir / f"{bg}.png").exists():
                errors.append(f"{rel}: 背景 '{bg}' 不存在于 resources/images/backgrounds/")
        for cg in sorted(set(re.findall(r'ui\.cg\(\s*"([^"]+)"', src))):
            if not (cg_dir / f"{cg}.png").exists():
                errors.append(f"{rel}: CG '{cg}' 不存在于 resources/images/cg/")
        for ch, expr in sorted(set(re.findall(r'ui\.show_character\(\s*"([^"]+)"\s*,\s*"([^"]+)"', src))):
            if not (char_img_dir / ch / f"{expr}.png").exists():
                errors.append(f"{rel}: 立绘 '{ch}/{expr}' 不存在于 resources/images/characters/")

        hub_blk = _extract_lua_block(src, "hub")
        if not hub_blk:
            continue

        ch_m = re.search(r'\bchar\s*=\s*"([^"]*)"', hub_blk)
        has_char = bool(ch_m and ch_m.group(1))
        if has_char and char_ids and ch_m.group(1) not in char_ids:
            errors.append(f"{rel}: hub.char '{ch_m.group(1)}' 不在 Data/characters/ 中")

        rs_single = re.search(r'\brequire_scene\s*=\s*"([^"]+)"', hub_blk)
        rs_list = _extract_lua_block(hub_blk, "require_scene")
        req_scenes: list[str] = []
        if rs_single:
            req_scenes = [rs_single.group(1)]
        elif rs_list is not None:
            req_scenes = re.findall(r'"([^"]+)"', rs_list)
        if not has_char and not req_scenes:
            errors.append(f"{rel}: hub 缺少 char 时必须声明非空 require_scene")
        for sc_id in req_scenes:
            if scenes_map and sc_id not in scenes_map:
                errors.append(f"{rel}: hub.require_scene '{sc_id}' 不在 scenes.yaml 中")

        rc_single = re.search(r'\brequire_companion\s*=\s*"([^"]+)"', hub_blk)
        rc_list = _extract_lua_block(hub_blk, "require_companion")
        req_comps: list[str] = []
        if rc_single:
            req_comps = [rc_single.group(1)]
        elif rc_list is not None:
            req_comps = re.findall(r'"([^"]+)"', rc_list)
        for cid in req_comps:
            if char_ids and cid not in char_ids:
                errors.append(f"{rel}: hub.require_companion '{cid}' 不在 Data/characters/ 中")

        rt_m = re.search(r'\brequire_time\s*=\s*"([^"]+)"', hub_blk)
        if rt_m and rt_m.group(1) not in valid_times:
            errors.append(f"{rel}: 非法 hub.require_time '{rt_m.group(1)}'（合法值: {sorted(valid_times)}）")

        ds_m = re.search(r'\bdate_scene\s*=\s*"([^"]+)"', hub_blk)
        if ds_m:
            if not has_char:
                errors.append(f"{rel}: 无 char 的地点动作不能声明 hub.date_scene")
            elif scenes_map and ds_m.group(1) not in scenes_map:
                errors.append(f"{rel}: hub.date_scene '{ds_m.group(1)}' 不在 scenes.yaml 中")

        for num_field in ("stamina_cost", "daily_limit", "require_day_min"):
            nm = re.search(rf"\b{num_field}\s*=\s*(-?\d+)", hub_blk)
            if nm and int(nm.group(1)) < 0:
                errors.append(f"{rel}: hub.{num_field}={nm.group(1)} 不能为负数")

        cat_m = re.search(r'\bcategory\s*=\s*"([^"]+)"', hub_blk)
        if cat_m and cat_m.group(1) not in VALID_HUB_CATEGORIES:
            errors.append(
                f"{rel}: 非法 hub.category '{cat_m.group(1)}'（合法值: {sorted(VALID_HUB_CATEGORIES)}）"
            )

        hf_m = re.search(r'\bhide_flag\s*=\s*"([^"]+)"', hub_blk)
        if hf_m:
            hf = hf_m.group(1)
            if hf in seen_hide_flags:
                errors.append(f"{rel}: hub.hide_flag '{hf}' 与 {seen_hide_flags[hf]} 重复")
            seen_hide_flags[hf] = rel

        # ADR-0011 档位守卫：避免误抄 0~100 旧制阈值
        rr_m = re.search(r"\brequire_relation\s*=\s*(-?\d+)", hub_blk)
        rf_m = re.search(r'\brequire_flag\s*=\s*"([^"]+)"', hub_blk)
        if rr_m and not has_char:
            errors.append(f"{rel}: 无 char 的地点动作不能声明 hub.require_relation")
        if rr_m:
            rr = int(rr_m.group(1))
            req_flag = rf_m.group(1) if rf_m else ""
            header = "\n".join(src.splitlines()[:8])
            if ("story_01_done" in req_flag or "1→2 档" in header) and rr < 350:
                errors.append(f"{rel}: 标注为 1→2 档（友人）但 require_relation={rr} < 350（疑似沿用旧制，见 ADR-0011）")
            if ("story_02_done" in req_flag or "2→3 档" in header) and rr < 700:
                errors.append(f"{rel}: 标注为 2→3 档（亲密）但 require_relation={rr} < 700（疑似沿用旧制，见 ADR-0011）")
            if ("story_03_done" in req_flag or "3→4 档" in header) and rr < 1050:
                errors.append(f"{rel}: 标注为 3→4 档（恋爱）但 require_relation={rr} < 1050（疑似沿用旧制，见 ADR-0011）")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查 Etera_Game 数据配置、资源引用与剧本 Hub 完整性")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent, help="仓库根目录")
    args = parser.parse_args(argv)

    errors = check_repo(args.root.resolve())
    if errors:
        print(f"数据与剧本完整性检查失败（{len(errors)} 项）：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print("数据与剧本完整性检查通过（YAML / 跨表引用 / Hub / 资源 / ADR-0011/0012）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
