-- 博丽灵梦中篇《神社的无名微光》记忆碎片③：柱边打盹的微光
-- 第二幕冲突完成后在博丽神社解锁独立剧情入口，依 stage2 展示安稳休养或疏离硬撑差分。

return {
    on_event = "story:reimu_glimmer_pickup_3",

    hub = {
        char = "reimu",
        label = "柱边打盹的微光",
        order = 46,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_flag = { "reimu.glimmer_active", "reimu.glimmer_03_done" },
        hide_flag = "reimu.glimmer_got_frag_3",
    },

    execute = function()
        data.log_start("reimu", "记忆碎片·微光的温度")

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        if data.get_flag("reimu", "glimmer_stage2", "") == "stay" then
            ui.text("她气色缓和了些，正安稳坐在廊边闭目小憩。", "white")
        else
            ui.text("她仍攥着御币独自守在廊下，眼底带着疲惫与生分。", "white")
        end

        ui.text("趁她靠在柱边打盹，你替她把滑落的外衣往上拉了拉。", "white")
        ui.text("几粒微光静静停在袖口边，散出粗茶般克制的暖意。", "white")
        ui.text("灵梦在睡梦中轻皱眉头嘟囔半句，指尖却没有松开。", "white")

        data.set_flag("reimu", "glimmer_got_frag_3", true)
        data.add_item("frag_warmth_of_glimmer", 1)
        ui.text("（获得 记忆碎片·微光的温度 ×1）", "gray")

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
