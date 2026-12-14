-- 博丽灵梦中篇《神社的无名微光》第三幕（破冰线）：并肩奉纳
-- 回收 Day 1 伏笔；若玩家在背包使用过碎片③，解锁第 3 个心照不宣隐藏选项。
-- 注：若后续补齐 CG，可在后山奉纳处切入预设 CG 资源 reimu_glimmer_fireflies。

return {
    on_event = "story:reimu_glimmer_04_stay",

    hub = {
        char = "reimu",
        label = "后山奉纳",
        order = 47,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_flag = "reimu.glimmer_ready_04_stay",
        hide_flag = "reimu.glimmer_04_stay_done",
    },

    execute = function()
        data.log_start("reimu", "神社的无名微光·奉纳")

        local day1 = data.get_flag("reimu", "glimmer_day1", "help")
        local has_secret = data.get_flag("reimu", "glimmer_used_frag_3", false)

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")
        ui.text("歇息两天后，灵梦的脸色重新有了血色。", "white")
        ui.text("她捧着热茶坐在廊下，难得往旁边挪开半个身位。", "white")
        ui.text("灵梦：……喂，坐吧。我大概想通那是什么了。", "pink")
        ui.text("灵梦：微光不是邪祟，只是舍不得散开的执念罢了。", "pink")
        ui.text("灵梦：越想硬生生驱散，它反而绕着神社越聚越多。", "pink")

        if day1 == "help" then
            ui.text("灵梦：真是多亏你了。又是帮我烧水，又从后山扶我回来。", "pink")
        else
            ui.text("灵梦：前几天还笑我懒得扫院子，最后不还是乖乖留下？", "pink")
        end

        ui.set_background("forest", "fade")
        ui.show_character("reimu", "happy", "center")
        ui.text("两人并肩走上后山，夕光把林间的金点染得柔和而安静。", "white")
        ui.text("灵梦摆好清茶与纸垂，轻摇御币，微光渐渐像萤火般浮起。", "white")

        local c = 1
        if has_secret then
            c = ui.ask_choice({ "讨一杯藏着的好茶", "别再一个人硬扛", "陪微光也陪你喝茶" })
        else
            c = ui.ask_choice({ "讨一杯藏着的好茶", "别再一个人硬扛" })
        end

        data.set_flag("reimu", "glimmer_resolved", true)
        data.set_flag("reimu", "glimmer_04_done", true)
        data.set_flag("reimu", "glimmer_04_stay_done", true)
        data.set_flag("reimu", "glimmer_ready_04_stay", false)

        if c == 1 then
            ui.text("灵梦切了一声，嘴角却还是忍不住微微翘了起来。", "white")
            ui.text("灵梦：行了，下山给你泡点好茶总行了吧？", "pink")
            data.modify_relation("reimu", 20)
            ui.text("（好感 +20）", "gray")
        elseif c == 2 then
            ui.text("灵梦耳根微红，别过脸去对着林梢小声应了一声。", "white")
            ui.text("灵梦：……知道了，真是啰嗦。下次叫你行了吧。", "pink")
            data.modify_relation("reimu", 30)
            ui.text("（好感 +30）", "gray")
        else
            ui.text("灵梦摇动御币的手指一顿，夕阳把她的耳尖映得通红。", "white")
            ui.text("灵梦：……谁要你陪那些莫名其妙的光喝茶了。", "pink")
            ui.text("灵梦：不过，走廊倒是刚好空着一半给你留着。", "pink")
            data.modify_relation("reimu", 40)
            ui.text("（好感 +40）", "gray")
        end

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
