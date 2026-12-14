-- 博丽灵梦中篇《神社的无名微光》：短期余波（TASK-012 event.after_events）
-- 触发 Node 1 后经过 2 次玩家主动行动自动弹出，回收第一幕微光异象的细节余韵。

return {
    on_event = "custom:reimu_glimmer_ripple",

    execute = function()
        if not data.get_flag("reimu", "glimmer_active", false) then
            return
        end
        if data.get_flag("reimu", "glimmer_ripple_done", false) then
            return
        end

        data.set_flag("reimu", "glimmer_ripple_done", true)

        ui.text("离开博丽神社没走多远，袖口边却忽然闪过一丝熟悉的温度。", "white")
        ui.text("忙完手头的事低头整理衣袖时，你发现袖口沾着一粒金光。", "white")
        ui.text("指尖刚碰到它，就传开一点既不烫手、也不冷冽的浅浅余温。", "white")
        ui.text("可眨眼间，那点微光又像风里的萤火似的散开不见了。", "white")
        ui.text("明明没有丝毫妖气，却总觉得和神社里那杯结霜的热茶同源。", "white")
        ui.text("灵梦嘴上说着烦人，心里大概也在琢磨这究竟是什么吧。", "white")
    end,
}
