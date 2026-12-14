-- 博丽灵梦中篇《神社的无名微光》第一幕：日常异样（当下铺垫①）
-- 门槛：好感 >= 700 且已完成 story_02_done；不修改阶段，只作 2→3 档中篇铺垫。
-- 启动 12 天全局定时器、2 天局部回响定时器，以及 2 次行动后短期余波（TASK-012）。

return {
    on_event = "story:reimu_glimmer_01",

    hub = {
        char = "reimu",
        label = "异样的微光",
        order = 44,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_relation = 700,
        require_flag = "reimu.story_02_done",
        hide_flag = "reimu.glimmer_01_done",
    },

    execute = function()
        data.log_start("reimu", "神社的无名微光·初现")

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("走廊的木地板上落了几点微弱的金光，像迷路的萤火。", "white")
        ui.text("山风安静得很反常，连檐下的竹筒水声都慢了一拍。", "white")
        ui.text("灵梦端起刚泡好的热茶吹了口气，杯口却诡异地浮起一层霜。", "white")
        ui.text("灵梦：……哈？大热天的，琪露诺又跑神社捣乱了吗？", "pink")
        ui.text("她把茶杯重重搁回托盘，眉头皱得死紧却懒得起身。", "white")

        local c = ui.ask_choice({ "帮她烧水扫院子", "调侃太久没打扫" })

        data.set_flag("reimu", "glimmer_active", true)
        data.set_flag("reimu", "glimmer_start_day", world.get_day())
        data.set_flag("reimu", "glimmer_01_done", true)
        data.set_flag("reimu", "glimmer_resolved", false)
        data.set_flag("reimu", "glimmer_arc_expired", false)

        if c == 1 then
            data.set_flag("reimu", "glimmer_day1", "help")
            ui.text("灵梦：……哦，那辛苦你了。", "pink")
            ui.text("灵梦：茶叶在柜子第二层，别放太多。", "pink")
            ui.text("你拎起铜壶走去灶台，檐角那几点金光却悄悄散开了。", "white")
            data.modify_relation("reimu", 15)
            ui.text("（好感 +15）", "gray")
        else
            data.set_flag("reimu", "glimmer_day1", "tease")
            ui.text("灵梦：胡说！我前天明明才扫过——大概吧。", "pink")
            ui.text("灵梦：少废话，喝你的凉茶去。", "pink")
            ui.text("她嘴上反驳着，眼角却不动声色扫向后山石阶。", "white")
            data.modify_relation("reimu", 5)
            ui.text("（好感 +5）", "gray")
        end

        -- 挂起双持久化定时器与短期余波（TASK-012）
        event.after_days(12, "custom:reimu_glimmer_expire")
        event.after_days(2, "custom:reimu_glimmer_echo")
        event.after_events(2, "custom:reimu_glimmer_ripple")

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
