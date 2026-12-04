-- 约会 3/5：神社的雨（恋爱阶段）
-- Hub 入口：在博丽神社选中灵梦 → 「雨天去看她」
-- 条件：好感 ≥ 1050 且已完成 3/4；一次性（hide_flag）
-- 场景：博丽神社 缘侧（午后，下雨）；玩家留在神社

return {
    on_event = "story:reimu_date_rain",

    hub = {
        char = "reimu",
        label = "雨天去看她",
        order = 36,
        require_relation = 1050,
        require_flag = "reimu.story_03_done",
        hide_flag = "reimu.date_rain_done",
        stamina_cost = 5,
        date_scene = "hakurei_shrine",   -- 约会：从哪个地点发起（ADR-0013）
    },

    execute = function()
        data.log_start("reimu", "神社的雨")

        world.set_time("afternoon")
        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("午后的乌云突然压低，雨点砸在参道上，你们正走到半山腰。", "white")
        ui.text("两个人跑进神社廊下时，从头到脚都湿透了。", "white")
        ui.text("灵梦拧着袖口的水，随手把廊柱旁的干布丢到你头上。", "white")
        ui.text("灵梦：谁让你跟来的。擦干净再踩上木板。", "pink")
        ui.text("屋檐挂下一道连成线的雨水，敲在石阶上溅起细碎水花。", "white")
        ui.text("屋瓦上的雨声连绵不断，廊下那只粗陶茶碗早就凉透了。", "white")
        ui.text("灵梦抱膝坐在干爽的木板上，下巴垫在手臂上看外头。", "white")
        ui.text("灵梦：以前总嫌下雨天太吵，什么妖怪都不肯安分待着。", "pink")
        ui.text("灵梦：今天倒还算安静，至少没人来敲赛钱箱的木板。", "pink")
        ui.text("风斜着卷进几滴冷雨，她往廊柱内侧挪了半寸。", "white")

        local c = ui.ask_choice({ "外套先给她披着", "去烧一壶热水", "这雨一时停不了" })

        if c == 1 then
            ui.show_character("reimu", "happy", "center")
            ui.text("灵梦：谁冷了，这点穿堂风根本吹不透巫女服。", "pink")
            ui.text("她嘴上这么说着，双手却拢住领口，没把外套取下来。", "white")
            data.modify_relation("reimu", 40)
            ui.text("（好感 +40　体力 -5）", "gray")
        elseif c == 2 then
            ui.text("灵梦：厨房窄得转不开身，你堵在灶台边上纯属碍事。", "pink")
            ui.text("话虽如此，她还是伸手把柴火往你那边的灶膛里推了推。", "white")
            data.modify_relation("reimu", 28)
            ui.text("（好感 +28　体力 -5）", "gray")
        else
            ui.text("灵梦：湿成这样下山也是摔跟头，那就别急着走了。", "pink")
            ui.text("她把凉掉的茶碗推到一旁，起身朝灶房的方向走去。", "white")
            data.modify_relation("reimu", 33)
            ui.text("（好感 +33　体力 -5）", "gray")
        end

        data.set_flag("reimu", "date_rain_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
