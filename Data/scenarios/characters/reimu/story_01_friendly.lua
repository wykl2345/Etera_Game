-- 灵梦主线 1/4：神社的午后（好感 10 → 阶段「友人」）
-- 突破条件：好感 ≥ 10；完成后按钮隐藏（hide_flag）
-- 关系突破必须走事件：好感度满了也不会自动升阶

return {
    on_event = "story:reimu_01",

    hub = {
        char = "reimu",
        label = "去神社看看",
        order = 30,
        require_relation = 350,
        hide_flag = "reimu.story_01_done",
    },

    execute = function()
        data.log_start("reimu", "神社的午后")

        ui.set_background("shrine", "fade")
        ui.cg("reimu_01_afternoon")
        ui.show_character("reimu", "normal", "center")

        ui.text("午后的神社，檐角的风铃响过两声就停了。", "white")
        ui.text("缘侧摆着两只茶杯。一只已经空了。", "white")
        ui.text("灵梦：……又是你啊。最近来得挺勤的。", "pink")
        ui.text("灵梦：第二杯了。喝完总该轮到你帮我倒一回。", "pink")

        local c = ui.ask_choice({ "因为这里很舒服", "因为想见你", "路过而已" })

        if c == 1 then
            ui.text("灵梦：舒服？这破神社除了没人来，确实挺舒服的。", "pink")
            ui.text("她把空杯子推到你面前，又拿回去，换成了茶壶。", "white")
            ui.text("灵梦：喝完再夸。别浪费茶叶。", "pink")
            data.modify_relation("reimu", 80)
        elseif c == 2 then
            ui.text("灵梦：……哈？", "pink")
            ui.text("她把脸埋进茶碗后面，耳朵尖却朝着你。", "white")
            ui.text("灵梦：说这种话，茶可不会多给你一杯。", "pink")
            ui.text("灵梦：……杯子给我。我去添水。", "pink")
            data.modify_relation("reimu", 120)
        else
            ui.text("灵梦：路过能路过到山顶上来？你可真闲。", "pink")
            ui.text("灵梦：坐下吧。茶都凉了。", "pink")
            data.modify_relation("reimu", 30)
        end

        -- 中间决策：她第一次主动问起「你」的事
        ui.text("她给你续了茶，自己对着空杯子出神。", "white")
        ui.text("灵梦：喂。问你个事。", "pink")
        ui.text("灵梦：你每次来，是顺路上来，还是专门跑这一趟？", "pink")

        local q = ui.ask_choice({ "先去了别处，顺路", "专门上来", "你猜" })

        if q == 1 then
            ui.text("灵梦：……哦。顺路。", "pink")
            ui.text("杯子在她手里转了个方向，杯沿对着别处。", "white")
            data.modify_relation("reimu", 10)
        elseif q == 2 then
            ui.text("灵梦：专门上来，就为了在这破神社坐着？", "pink")
            ui.text("灵梦：……你这人，闲着也是闲着吧。", "pink")
            data.modify_relation("reimu", 20)
        else
            ui.text("灵梦：猜？", "pink")
            ui.text("灵梦：行啊。那我猜你是来蹭茶的。", "pink")
            data.modify_relation("reimu", 20)
        end

        ui.text("灵梦：……算了，坐吧。反正也没别人来。", "pink")
        ui.text("她说这话的时候没有看你，杯子却往你这边挪了半寸。", "white")

        data.set_stage("reimu", "friendly")
        data.set_flag("reimu", "story_01_done", true)
        ui.text("（与灵梦的关系：友人）", "yellow")

        data.log_commit()
        ui.cg_off()
        ui.hide_character("reimu")
    end
}
