-- 2→3 档事件：神社为什么这么冷清（T-02）
-- 入口：在博丽神社选中灵梦 → 「陪她坐一会儿」
-- 条件：好感 ≥ 700 且已完成 2/4；一次性（hide_flag）。不推进阶段。
-- 场景：神社缘侧 / 夜。她第一次说起过去（不写死因与细节）。

return {
    on_event = "story:reimu_past",

    hub = {
        char = "reimu",
        label = "陪她坐一会儿",
        order = 42,
        category = "daily_story",
        require_relation = 700,
        require_flag = "reimu.story_02_done",
        hide_flag = "reimu.past_done",
    },

    execute = function()
        data.log_start("reimu", "神社为什么这么冷清")

        world.set_time("night")
        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("夜风吹过空荡的石阶，灵梦提着纸灯笼巡山回来，在缘侧坐下。", "white")
        ui.text("木几上的粗陶茶壶早已凉透，你碰了碰壶壁，指腹沾了一层露水。", "white")
        ui.show_character("reimu", "serious", "center")
        ui.text("灵梦：以前参道上人多得多，摆不下脚。", "pink")
        ui.text("灵梦：她走了以后，就剩这些石阶了。", "pink")
        ui.text("她拨了拨灯笼里的烛芯，火光在昏暗的檐下晃了两下。", "white")

        local c = ui.ask_choice({ "你一个人守了多久", "不说也没关系", "冷清也有冷清的好" })

        if c == 1 then
            ui.text("灵梦：忘了。久了就不数了。", "pink")
            ui.text("她把凉透的茶倒扣在木盘里，起身拎起灯笼往廊屋走。", "white")
            data.modify_relation("reimu", 40)
            ui.text("（好感 +40）", "gray")
        elseif c == 2 then
            ui.text("灵梦：不是不能说，是没什么好说的。", "pink")
            ui.text("她没起身回屋，在缘侧坐得比平时久，灯笼靠着廊柱。", "white")
            data.modify_relation("reimu", 50)
            ui.text("（好感 +50）", "gray")
        else
            ui.text("灵梦：真会挑话说。冷清了，赛钱箱也是空的。", "pink")
            ui.text("她唇角弯了一下，把脚边的灯笼往你膝前挪了挪。", "white")
            data.modify_relation("reimu", 25)
            ui.text("（好感 +25）", "gray")
        end

        data.set_flag("reimu", "past_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
