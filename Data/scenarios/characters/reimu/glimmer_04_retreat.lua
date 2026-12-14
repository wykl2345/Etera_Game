-- 博丽灵梦中篇《神社的无名微光》第三幕（疏离修复线）：微光渐息
-- 若第二幕选了退让，灵梦独自强压了微光；给玩家一次亡羊补牢的关心机会。

return {
    on_event = "story:reimu_glimmer_04_retreat",

    hub = {
        char = "reimu",
        label = "微光渐息",
        order = 47,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_flag = "reimu.glimmer_ready_04_retreat",
        hide_flag = "reimu.glimmer_04_retreat_done",
    },

    execute = function()
        data.log_start("reimu", "神社的无名微光·压制")

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("神社安静了许多，连廊下的光点也几乎看不见了。", "white")
        ui.text("灵梦披着外衣坐在檐下，脸色还有些发白，神情显得客气。", "white")
        ui.text("灵梦：啊，你来了。后山那些光我已经解决掉了。", "pink")
        ui.text("灵梦：用结界硬压了两天，好歹总算把它们送走。", "pink")

        local c = ui.ask_choice({ "去帮她倒杯热水", "下次别太勉强自己" })

        data.set_flag("reimu", "glimmer_resolved", true)
        data.set_flag("reimu", "glimmer_04_done", true)
        data.set_flag("reimu", "glimmer_04_retreat_done", true)
        data.set_flag("reimu", "glimmer_ready_04_retreat", false)

        if c == 1 then
            ui.text("她看着你端来热茶愣了一瞬，轻声道了句谢。", "white")
            ui.text("灵梦：……咳，手艺还凑合。多谢了。", "pink")
            data.modify_relation("reimu", 10)
            ui.text("（好感 +10）", "gray")
        else
            ui.text("灵梦含糊地应了一声，转过头去望向院子石阶。", "white")
            ui.text("灵梦：……巫女的事习惯了就好。坐下歇会儿吧。", "pink")
            data.modify_relation("reimu", 5)
            ui.text("（好感 +5）", "gray")
        end

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
