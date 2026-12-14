-- 博丽灵梦中篇《神社的无名微光》第二幕：冲突发酵
-- 包含时段差分（白天走廊拦人 vs 夜晚后山透支强化）与好感阈值差分（700~899 vs 900+）。
-- 注：若后续补齐 CG，可在夜晚分支处切入预设 CG 资源 reimu_glimmer_night。

return {
    on_event = "story:reimu_glimmer_03",

    hub = {
        char = "reimu",
        label = "透支的巫女",
        order = 46,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_flag = "reimu.glimmer_ready_03",
        hide_flag = "reimu.glimmer_03_done",
    },

    execute = function()
        data.log_start("reimu", "神社的无名微光·硬撑")

        local t = world.get_time()
        local is_night = (t == "night")
        local rel = data.get_relation("reimu")

        if is_night then
            ui.set_background("forest", "fade")
            ui.show_character("reimu", "serious", "center")
            ui.text("夜风很凉，后山石碑方向却透出大片刺眼的金光。", "white")
            ui.text("灵梦半跪在石碑前，用御币撑住身子，额角全是冷汗。", "white")
            ui.text("灵梦：……谁让你跟过来的？大晚上不睡跑这儿干嘛！", "pink")
        else
            ui.set_background("shrine", "fade")
            ui.show_character("reimu", "serious", "center")
            ui.text("院子里的金光连白昼都能看清，灵梦攥紧符咒转身往外走。", "white")
            ui.text("才迈出两步，她的脚步却明显踉跄了一下，脸色有些苍白。", "white")
            ui.text("灵梦：……怎么又是你？今天没好茶，去人里逛逛吧。", "pink")
        end

        if rel >= 900 then
            ui.text("灵梦：……算我求你，回去吧。这些光对人体影响说不准。", "pink")
            ui.text("灵梦：你要是真在神社里出了事，我可没法交代。", "pink")
        else
            ui.text("灵梦：这种麻烦事我自己处理就行，别在旁边碍手碍脚。", "pink")
        end

        ui.text("灵梦：老实回去歇着吧，本就是博丽巫女一个人的差事。", "pink")

        local c = ui.ask_choice({ "留下陪她一起扛", "先回走廊等她" })

        data.set_flag("reimu", "glimmer_ready_03", false)
        data.set_flag("reimu", "glimmer_03_done", true)

        if c == 1 then
            data.set_flag("reimu", "glimmer_stage2", "stay")
            ui.text("你上前一步按住她冰凉的手腕，把她摇晃的肩膀扶稳。", "white")
            ui.text("灵梦僵了一瞬，像是泄了气，反手把御币塞进你怀里。", "white")
            ui.text("灵梦：……真不听话。行吧，先扶我回廊下喘口气。", "pink")
            ui.text("灵梦：先说好，茶水费和医药费我一分也不会免。", "pink")
            local bonus = is_night and 30 or 25
            data.modify_relation("reimu", bonus)
            ui.text("（好感 +" .. tostring(bonus) .. "）", "gray")
        else
            data.set_flag("reimu", "glimmer_stage2", "retreat")
            ui.text("灵梦的眼神暗了一瞬，很快又收起疲态转回冷淡模样。", "white")
            ui.text("灵梦：……这就对了。别傻等，困了就自己先回屋。", "pink")
            data.modify_relation("reimu", -10)
            ui.text("（好感 -10）", "gray")
        end

        event.after_days(2, "custom:reimu_glimmer_echo")

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
