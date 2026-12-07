-- 地点动作：人间之里市集 · 恋爱仙人（TASK-025）
-- 不耗体力、不耗时段的常驻偏好配置入口，用于调整早安/日常事件的触发顺位与角色权重

return {
    on_event = "action:scene_love_fairy",

    hub = {
        label = "恋爱仙人",
        order = 20,
        require_scene = "market",
        stamina_cost = 0,
        daily_limit = 0,
        no_time_cost = true,
    },

    execute = function()
        local mode = data.get_flag("pref", "event_priority_mode", "preference")
        local pref = data.get_flag("pref", "preferred_char", "")
        local w_reimu = data.get_flag("pref", "weight_reimu", 0)
        local w_marisa = data.get_flag("pref", "weight_marisa", 0)
        local max_m = data.get_flag("pref", "max_morning_events", 2)

        local mode_label = "偏好优先"
        if mode == "relation" then
            mode_label = "好感优先"
        elseif mode == "random" then
            mode_label = "随机轮流"
        end

        local pref_label = "未指定"
        if pref == "reimu" then
            pref_label = "博丽灵梦"
        elseif pref == "marisa" then
            pref_label = "雾雨魔理沙"
        end

        local cap_label = tostring(max_m)
        if max_m == 0 then
            cap_label = "不限"
        end

        ui.set_background("market", "fade")
        ui.text("集市角落的灯笼下浮着一只自称「恋爱仙人」的小妖精。", "white")
        ui.text("恋爱仙人：哟，想要谁一早来敲你的门，我都可以替你排排顺位。", "purple")
        ui.text("当前顺位：" .. mode_label .. "　偏好：" .. pref_label .. "　早安上限：" .. cap_label, "white")
        ui.text("当前权重：灵梦 +" .. tostring(w_reimu) .. "　魔理沙 +" .. tostring(w_marisa), "white")

        local c = ui.ask_choice({ "偏爱灵梦并加权", "偏爱魔理沙并加权", "切换排序方式", "重置全部偏好" })

        if c == 1 then
            data.set_flag("pref", "preferred_char", "reimu")
            data.set_flag("pref", "weight_reimu", w_reimu + 100)
            ui.text("恋爱仙人记下了你的心意，灵梦的清晨权重也跟着涨了一截。", "white")
            ui.text("恋爱仙人：灵梦那边的线我先替你牵上啦，明早试试看吧。", "purple")
        elseif c == 2 then
            data.set_flag("pref", "preferred_char", "marisa")
            data.set_flag("pref", "weight_marisa", w_marisa + 100)
            ui.text("恋爱仙人记下了你的心意，魔理沙的清晨权重也跟着涨了一截。", "white")
            ui.text("恋爱仙人：魔理沙那家伙风风火火的，我把她往前列一格！", "purple")
        elseif c == 3 then
            local m = ui.ask_choice({ "偏好角色优先", "好感度高优先", "完全随机轮流", "保持当前设置" })
            if m == 1 then
                data.set_flag("pref", "event_priority_mode", "preference")
                ui.text("已切换为「偏好角色优先」，你指定的人会排在最前。", "white")
            elseif m == 2 then
                data.set_flag("pref", "event_priority_mode", "relation")
                ui.text("已切换为「好感度高优先」，按好感与权重共同排序。", "white")
            elseif m == 3 then
                data.set_flag("pref", "event_priority_mode", "random")
                ui.text("已切换为「完全随机轮流」，每天清晨谁来都全凭缘分。", "white")
            else
                ui.text("恋爱仙人：那就先按原先的步调走吧。", "purple")
            end
        else
            data.set_flag("pref", "preferred_char", "")
            data.set_flag("pref", "weight_reimu", 0)
            data.set_flag("pref", "weight_marisa", 0)
            data.set_flag("pref", "event_priority_mode", "preference")
            ui.text("恋爱仙人：好，红线全部收回来，一切从零重新排序！", "purple")
        end
    end,
}
