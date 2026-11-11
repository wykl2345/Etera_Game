-- 角色剧本：博丽灵梦 · 早晨叫醒（日常事件，非玩家主动触发）
-- 触发：on_day_begin，第 2 天起
-- 地点感知：
--   睡在自宅     → 40% 她下山来敲门
--   在神社留宿   → 60% 缘侧叫醒（story_03 完成后才能在神社睡，见 scenes.yaml）
--   其他地点     → 不触发
-- 当天最多一次叫醒（daily.morning_done 占坑，多角色共用）。

return {
    on_event = "on_day_begin",
    priority = "high",

    execute = function()
        data.log_start("reimu", "清晨叫醒")
        local day = world.get_day()
        if day < 2 then
            return
        end
        if data.get_flag("daily", "morning_done", 0) == day then
            return  -- 今天已经有人叫过了
        end

        local loc = world.get_location()
        local at_home = loc == "home"
        local at_shrine = loc == "hakurei_shrine"
        if not at_home and not at_shrine then
            return
        end
        if at_home and util.random() > 0.4 then
            return
        end
        if at_shrine and util.random() > 0.6 then
            return
        end

        data.set_flag("daily", "morning_done", day)

        if at_home then
            ui.set_background("home", "fade")
        else
            ui.set_background("shrine", "fade")
        end
        ui.text("―― " .. tostring(day) .. " 日目・朝 ――", "cyan", true)
        ui.show_character("reimu", "normal", "center")

        if at_home then
            ui.text("门口有人敲门。三下，很轻。", "white")
            ui.text("灵梦站在门外，肩上搭着扫院子用的那块布。", "white")
            ui.text("灵梦：喂，起床了。太阳都晒屁股了。", "pink")
            ui.text("灵梦：顺路。别浪费我下山这一趟。", "pink")
        else
            ui.text("缘侧的光已经晒到脚边了。", "white")
            ui.text("灵梦蹲在柱子边上，手里端着两只杯子。", "white")
            ui.text("灵梦：醒了。我还以为你要睡到中午。", "pink")
            ui.text("灵梦：茶。凉的，别嫌。", "pink")
        end

        local c = ui.ask_choice({ "起来了", "再睡五分钟", "装作没听见" })

        if c == 1 then
            if at_home then
                ui.text("你翻身下床。灵梦这才把门帘掀开。", "white")
                ui.text("灵梦：山上凉。你穿件厚的再来。", "pink")
            else
                ui.text("你接过去，坐起身。", "white")
                ui.text("灵梦：被子自己叠。不收我就留着自己盖了。", "pink")
            end
            data.modify_relation("reimu", 2)
            ui.text("（好感 +2）", "gray")
        elseif c == 2 then
            if at_home then
                ui.text("灵梦：……行吧，就五分钟。", "pink")
                ui.text("灵梦：我数着。到点自己起来。", "pink")
            else
                ui.text("灵梦：……行吧，就五分钟。", "pink")
                ui.text("灵梦：我去把被子晒了。你慢慢来。", "pink")
            end
            data.modify_relation("reimu", 1)
            ui.text("（好感 +1）", "gray")
        else
            if at_home then
                ui.text("灵梦：喂！我听见你翻身了！", "pink")
                ui.text("灵梦：装睡也没用。门开着呢。", "pink")
            else
                ui.text("灵梦：喂！装睡没用。被子都踢到地上了。", "pink")
                ui.text("灵梦：起来。茶要凉透了。", "pink")
            end
            data.modify_relation("reimu", -1)
            ui.text("（好感 -1）", "gray")
        end

        ui.hide_character("reimu")
        data.log_commit()
    end
}
