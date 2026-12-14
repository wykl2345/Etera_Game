-- 博丽灵梦中篇《神社的无名微光》记忆碎片②：廊下的散场彩纸
-- 石碑调查（第二节点）完成后在博丽神社解锁独立剧情入口。

return {
    on_event = "story:reimu_glimmer_pickup_2",

    hub = {
        char = "reimu",
        label = "廊下的散场彩纸",
        order = 45,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_flag = { "reimu.glimmer_active", "reimu.glimmer_02_done" },
        hide_flag = "reimu.glimmer_got_frag_2",
    },

    execute = function()
        data.log_start("reimu", "记忆碎片·散场后的廊下")

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("灵梦倚着走廊柱子揉眉心，眼底添了一圈淡淡倦意。", "white")
        ui.text("院子角落里还留着上次宴会没扫净的几片碎彩纸。", "white")
        ui.text("灵梦：宴会闹完散场怪麻烦的……一个人待着明明还好。", "pink")
        ui.text("她随手接过你递来的竹扫帚，动作却比平时慢了半拍。", "white")
        ui.text("扫帚划过地面，一缕极淡的金光顺风飘向她的衣角。", "white")

        data.set_flag("reimu", "glimmer_got_frag_2", true)
        data.add_item("frag_after_banquet", 1)
        ui.text("（获得 记忆碎片·散场后的廊下 ×1）", "gray")

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
