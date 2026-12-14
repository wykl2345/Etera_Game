-- 博丽灵梦中篇《神社的无名微光》记忆碎片①：茶具里的微光
-- 第一幕完成后在博丽神社解锁独立剧情入口，与日常「聊聊」彻底分离。

return {
    on_event = "story:reimu_glimmer_pickup_1",

    hub = {
        char = "reimu",
        label = "茶具里的微光",
        order = 44,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_flag = { "reimu.glimmer_active", "reimu.glimmer_01_done" },
        hide_flag = "reimu.glimmer_got_frag_1",
    },

    execute = function()
        data.log_start("reimu", "记忆碎片·凉透的茶杯")

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("灵梦抬手拨了拨有些发凉的茶水，眉头轻轻蹙起。", "white")
        ui.text("灵梦：……今天茶凉得真快，连扫帚都不太听使唤。", "pink")
        ui.text("你替她收拾茶柜时，发现最里侧并排放着两只茶杯。", "white")
        ui.text("其中一只落了薄灰，杯口正溢出几点微弱的金光。", "white")
        ui.text("灵梦：……别乱翻。那是买一送一凑数的，平时用不着。", "pink")

        data.set_flag("reimu", "glimmer_got_frag_1", true)
        data.add_item("frag_cold_teacup", 1)
        ui.text("（获得 记忆碎片·凉透的茶杯 ×1）", "gray")

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
