-- 灵梦主线 4/4：日出（好感 80 → 阶段「伴侣」）
-- 突破条件：好感 ≥ 80 且已完成 3/4

return {
    on_event = "story:reimu_04",

    hub = {
        char = "reimu",
        label = "一起看日出",
        order = 33,
        require_relation = 1400,
        require_flag = "reimu.story_03_done",
        hide_flag = "reimu.story_04_done",
    },

    execute = function()
        data.log_start("reimu", "日出")

        world.set_time("dawn")
        ui.set_background("shrine", "fade")
        ui.cg("reimu_04_sunrise")
        ui.show_character("reimu", "happy", "center")

        ui.text("天没亮，神社里还静着。", "white")
        ui.text("灵梦蹲在缘侧边上，手里提着一盏灯笼。", "white")
        ui.text("灵梦：醒醒。快点，晚了就看不到了。", "pink")
        ui.text("灵梦：昨晚留你睡这儿，不是让你睡到日出的。", "pink")
        ui.text("上山的路她走在前头，灯笼刚好照到你脚下。", "white")
        ui.text("灵梦：跟紧点。摔了我可不背你。", "pink")

        local c = ui.ask_choice({ "以后每天都一起看", "这样就够了", "……好冷" })

        if c == 3 then
            ui.text("灵梦：真是的。", "pink")
            ui.text("她把披肩扔到你肩上，自己靠了过来。", "white")
            ui.text("灵梦：……借你的。明天还。", "pink")
            data.modify_relation("reimu", 120)
        elseif c == 1 then
            ui.text("灵梦：每天？你可真敢说。", "pink")
            ui.text("灵梦：……不过，反正我也每天都会在这里。", "pink")
            data.modify_relation("reimu", 150)
        else
            ui.text("灵梦：嗯。", "pink")
            ui.text("她没有多说，把手放在你手边，没有挪开。", "white")
            data.modify_relation("reimu", 130)
        end

        -- 中间决策：关系确认之后，第一次谈「以后」
        ui.text("风停了。天边泛白，山下的村子还睡着。", "white")
        ui.text("灵梦：喂。问你个事。", "pink")
        ui.text("灵梦：以后你打算怎么办。总不会一直这样，上山，下山。", "pink")

        local q = ui.ask_choice({ "搬上来住", "你在山上我在山下，也行", "你想怎么办" })

        if q == 1 then
            ui.text("灵梦：搬上来？", "pink")
            ui.text("灵梦：……屋顶漏雨，你自己修。", "pink")
            data.modify_relation("reimu", 30)
        elseif q == 2 then
            ui.text("灵梦：两边跑？", "pink")
            ui.text("灵梦：……随你。反正路在这个方向。", "pink")
            data.modify_relation("reimu", 20)
        else
            ui.text("灵梦：我想怎么办。", "pink")
            ui.text("灵梦：……我想你明天还来。", "pink")
            data.modify_relation("reimu", 40)
        end

        ui.text("太阳从山脊后面升起来，把整座神社染成暖色。", "white")
        ui.text("灵梦：……以后这里，也是你的地方了。", "pink")
        ui.text("（与灵梦的关系：伴侣）", "yellow")

        data.set_stage("reimu", "soulmate")
        data.set_flag("reimu", "story_04_done", true)
        -- 首次突破伴侣时给一份纪念品
        data.add_item("博丽神社的御守", 1)
        data.log_commit()
        ui.cg_off()
        ui.hide_character("reimu")
    end
}
