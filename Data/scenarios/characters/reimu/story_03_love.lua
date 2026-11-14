-- 灵梦主线 3/4：神社的台阶（好感 60 → 阶段「恋爱」）
-- 突破条件：好感 ≥ 60 且已完成 2/4

return {
    on_event = "story:reimu_03",

    hub = {
        char = "reimu",
        label = "夜里去神社",
        order = 32,
        require_relation = 1050,
        require_flag = "reimu.story_02_done",
        hide_flag = "reimu.story_03_done",
    },

    execute = function()
        data.log_start("reimu", "神社的台阶")

        world.set_time("night")
        ui.set_background("shrine", "fade")
        ui.cg("reimu_03_confession")
        ui.show_character("reimu", "normal", "center")

        ui.text("夜里的神社，只有灯笼还亮着。", "white")
        ui.text("灵梦坐在石阶上，没有靠墙打盹，背挺得很直。", "white")
        ui.text("灵梦：这么晚还上来。你是不是有点不正常。", "pink")
        ui.text("灵梦：坐吧。石阶凉，别磨蹭。", "pink")

        local c = ui.ask_choice({ "我有话想说", "就是想见你", "睡不着，随便走走" })

        if c == 3 then
            ui.text("灵梦：……行吧，那我也随便坐坐。", "pink")
            ui.text("风把灯笼吹得晃了一下。", "white")
            ui.text("灵梦：喂。", "pink")
            ui.text("灵梦：下次睡不着，别在山上瞎转。直接上来。", "pink")
            ui.text("她把灯笼往你这边挪了挪，光正好落在你膝盖上。", "white")
            data.modify_relation("reimu", 100)
        else
            if c == 1 then
                ui.text("你说了。说得很慢，也很直白。", "white")
            else
                ui.text("你说想见她。就这么简单。", "white")
            end

            ui.text("灵梦：……", "pink")
            ui.text("她很久没有说话。久到你开始后悔。", "white")
            ui.text("灵梦：我一直觉得，这种事离我很远。", "pink")
            ui.text("灵梦：巫女嘛。守着神社，看着四季，一个人也挺好。", "pink")
            ui.text("灵梦：可你偏偏老是来。", "pink")

            local q = ui.ask_choice({ "那我以后天天来", "你不用勉强自己习惯", "我来了，你就有第二杯茶" })

            if q == 1 then
                ui.text("灵梦：天天。你可真敢说。", "pink")
                ui.text("灵梦：……行。天天来，我看看你能撑几天。", "pink")
                data.modify_relation("reimu", 40)
            elseif q == 2 then
                ui.text("灵梦：谁说我勉强了。", "pink")
                ui.text("灵梦：……我要是真不想，你连山顶都上不来。", "pink")
                data.modify_relation("reimu", 30)
            else
                ui.text("灵梦：第二杯茶？", "pink")
                ui.text("灵梦：原来你是惦记茶。", "pink")
                data.modify_relation("reimu", 50)
            end

            ui.text("灵梦：……那我要开始习惯有人陪了。", "pink")
            ui.text("灵梦：你负责。", "pink")
            ui.text("她把额头抵在你肩上，只有一下，很快抬起来。", "white")
            ui.text("灵梦：……谁让你坐这么近的。", "pink")
            data.modify_relation("reimu", 140)
        end

        data.set_stage("reimu", "love")
        data.set_flag("reimu", "story_03_done", true)
        ui.text("（与灵梦的关系：恋爱）", "yellow")

        data.log_commit()
        ui.cg_off()
        ui.hide_character("reimu")
    end
}
