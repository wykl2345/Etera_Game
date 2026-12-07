-- 角色剧本：博丽灵梦 · 早晨叫醒（日常事件，非玩家主动触发）
-- 触发：on_day_begin，第 2 天起
-- 地点感知：
--   睡在自宅     → 40% 她下山来敲门
--   在神社留宿   → 60% 缘侧叫醒（story_03 完成后才能在神社睡，见 scenes.yaml）
--   其他地点     → 不触发
-- 门槛：偶尔来叫醒需要好感到**友人档（350）**，此前不打扰（ADR-0013）
-- 同寝次日：与她在恋爱档（1050）同寝后，第二天早晨**一定**由她叫醒
--   （引擎写 daily.wake_target / daily.wake_day，剧本据此跳过概率判定）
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
            return  -- 今天早安已满或被标记完成
        end
        if data.get_flag("daily", "morning_done_reimu", 0) == day then
            return  -- 今天灵梦已经叫醒过了
        end
        local max_m = data.get_flag("pref", "max_morning_events", 2)
        local cnt = 0
        if data.get_flag("daily", "morning_count_day", 0) == day then
            cnt = data.get_flag("daily", "morning_count", 0)
        end
        if max_m > 0 and cnt >= max_m then
            return
        end

        -- 同寝次日：支持单人(wake_target)与多人(wake_targets)留宿标记（ADR-0013 / TASK-013）
        local together = false
        if data.get_flag("daily", "wake_day", 0) == day then
            local target = data.get_flag("daily", "wake_target", "")
            local targets = data.get_flag("daily", "wake_targets", "")
            local has_ticket = (target ~= "") or (targets ~= "")
            if has_ticket then
                local matched = (target == "reimu")
                    or (targets == "reimu")
                    or (string.find("," .. targets .. ",", ",reimu,", 1, true) ~= nil)
                if not matched then
                    return
                end
                together = true
            end
        end

        local loc = world.get_location()
        local at_home = loc == "home"
        local at_shrine = loc == "hakurei_shrine"
        if not at_home and not at_shrine then
            return
        end

        if not together then
            -- 偶尔的叫醒要有交情：好感不到友人档（350，ADR-0013）不打扰
            if data.get_relation("reimu") < 350 then
                return
            end
            if at_home and util.random() > 0.4 then
                return
            end
            if at_shrine and util.random() > 0.6 then
                return
            end
        end

        local next_cnt = cnt + 1
        data.set_flag("daily", "morning_done_reimu", day)
        data.set_flag("daily", "morning_count_day", day)
        data.set_flag("daily", "morning_count", next_cnt)
        if max_m > 0 and next_cnt >= max_m then
            data.set_flag("daily", "morning_done", day)
        end
        if cnt > 0 then
            ui.clear()
        end

        if at_home then
            ui.set_background("home", "fade")
        else
            ui.set_background("shrine", "fade")
        end
        ui.text("―― " .. tostring(day) .. " 日目・朝 ――", "cyan", true)
        ui.show_character("reimu", "normal", "center")

        if together then
            -- 同寝次日（T-11 正式文案）：她先醒，茶沏好了但没催你
            ui.text("被子被掀开一角，晨光从纸门的缝里漏进来。", "white")
            ui.text("灵梦坐在床边，头发还没束，外衣搭在膝头。", "white")
            ui.text("灵梦：醒了。茶在桌上，凉了自己添。", "pink")
            ui.text("灵梦：……袖子压皱了。起来吧。", "pink")
        elseif at_home then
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
            if together then
                ui.text("你坐起来。灵梦把外衣递到床边。", "white")
                ui.text("灵梦：山上凉。今天去哪儿都随你。", "pink")
            elseif at_home then
                ui.text("你翻身下床。灵梦这才把门帘掀开。", "white")
                ui.text("灵梦：山上凉。你穿件厚的再来。", "pink")
            else
                ui.text("你接过去，坐起身。", "white")
                ui.text("灵梦：被子自己叠。不收我就留着自己盖了。", "pink")
            end
            data.modify_relation("reimu", 8)
            ui.text("（好感 +8）", "gray")
        elseif c == 2 then
            if together then
                ui.text("你把被子拉回肩上。她没催。", "white")
                ui.text("灵梦：……行吧。反正今天不急。", "pink")
            elseif at_home then
                ui.text("灵梦：……行吧，就五分钟。", "pink")
                ui.text("灵梦：我数着。到点自己起来。", "pink")
            else
                ui.text("灵梦：……行吧，就五分钟。", "pink")
                ui.text("灵梦：我去把被子晒了。你慢慢来。", "pink")
            end
            data.modify_relation("reimu", 4)
            ui.text("（好感 +4）", "gray")
        else
            if together then
                ui.text("灵梦：喂！被子都踢成这样了还装。", "pink")
                ui.text("灵梦：起来。茶要凉透了。", "pink")
            elseif at_home then
                ui.text("灵梦：喂！我听见你翻身了！", "pink")
                ui.text("灵梦：装睡也没用。门开着呢。", "pink")
            else
                ui.text("灵梦：喂！装睡没用。被子都踢到地上了。", "pink")
                ui.text("灵梦：起来。茶要凉透了。", "pink")
            end
            data.modify_relation("reimu", -4)
            ui.text("（好感 -4）", "gray")
        end

        ui.hide_character("reimu")
        data.log_commit()
    end
}
