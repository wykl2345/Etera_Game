-- 角色剧本：雾雨魔理沙 · 早晨叫醒（日常事件，非玩家主动触发）
-- 触发：on_day_begin，第 2 天起，本角色当天 50% 概率
-- 门槛：偶尔来叫醒需要好感到**友人档（350）**（ADR-0013）
-- 同寝次日：恋爱档同寝后第二天一定由她叫醒（daily.wake_target / wake_day）
-- 与灵梦的 morning.lua 共用 daily.morning_done：当天谁先触发就谁叫，其余跳过。

return {
    on_event = "on_day_begin",
    priority = "high",

    execute = function()
        data.log_start("marisa", "清晨叫醒")
        local day = world.get_day()
        if day < 2 then
            return
        end
        if data.get_flag("daily", "morning_done", 0) == day then
            return  -- 今天早安已满或被标记完成
        end
        if data.get_flag("daily", "morning_done_marisa", 0) == day then
            return  -- 今天魔理沙已经叫醒过了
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
                local matched = (target == "marisa")
                    or (targets == "marisa")
                    or (string.find("," .. targets .. ",", ",marisa,", 1, true) ~= nil)
                if not matched then
                    return
                end
                together = true
            end
        end

        if not together then
            -- 有点交情才会来敲门：好感不到友人档（350，ADR-0013）不打扰
            if data.get_relation("marisa") < 350 then
                return
            end
            if util.random() > 0.5 then
                return  -- 今天魔理沙没来
            end
        end

        local next_cnt = cnt + 1
        data.set_flag("daily", "morning_done_marisa", day)
        data.set_flag("daily", "morning_count_day", day)
        data.set_flag("daily", "morning_count", next_cnt)
        if max_m > 0 and next_cnt >= max_m then
            data.set_flag("daily", "morning_done", day)
        end
        if cnt > 0 then
            ui.clear()
        end

        local loc = world.get_location()
        if loc == "hakurei_shrine" then
            ui.set_background("shrine", "fade")
        else
            ui.set_background("home", "fade")
        end
        ui.text("―― " .. tostring(day) .. " 日目・朝 ――", "cyan", true)
        ui.show_character("marisa", "grin", "center")
        ui.text("魔理沙：起床啦！今天天气好得不得了！", "orange")
        ui.text("窗帘被她一把拉开，光直直照进屋里。", "white")

        local c = ui.ask_choice({ "起来了", "再睡五分钟", "装作没听见" })

        if c == 1 then
            ui.text("你翻身下床。魔理沙已经把窗户全打开了。", "white")
            data.modify_relation("marisa", 8)
            ui.text("（好感 +8）", "gray")
        elseif c == 2 then
            ui.text("魔理沙：五分钟？那可说好了啊。", "orange")
            data.modify_relation("marisa", 4)
            ui.text("（好感 +4）", "gray")
        else
            ui.text("魔理沙：喂——！别装睡！", "orange")
            data.modify_relation("marisa", -4)
            ui.text("（好感 -4）", "gray")
        end

        ui.hide_character("marisa")
        data.log_commit()
    end
}
