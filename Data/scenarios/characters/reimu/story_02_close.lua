-- 灵梦主线 2/4：扫不尽的落叶（好感 30 → 阶段「亲密」）
-- 突破条件：好感 ≥ 30 且已完成 1/4

return {
    on_event = "story:reimu_02",

    hub = {
        char = "reimu",
        label = "帮她扫落叶",
        order = 31,
        require_relation = 700,
        require_flag = "reimu.story_01_done",
        hide_flag = "reimu.story_02_done",
    },

    execute = function()
        data.log_start("reimu", "扫不尽的落叶")

        world.set_time("evening")
        ui.set_background("shrine", "fade")
        ui.cg("reimu_02_leaves")
        ui.show_character("reimu", "normal", "center")

        ui.text("院子里扫了一半，落叶堆在石阶边上，还没收。", "white")
        ui.text("灵梦把扫帚往地上一拄。", "white")
        ui.text("灵梦：扫了还会落，落了我还得扫。", "pink")
        ui.text("灵梦：反正也没人看，有时候真想就这么放着。", "pink")

        local c = ui.ask_choice({ "那就别扫了，我陪你坐着", "这是你的职责吧", "我帮你扫" })

        if c == 1 then
            ui.text("灵梦：……你今天倒是会说人话。", "pink")
            ui.text("她把扫帚一靠，在你旁边坐下，比平时近了半截。", "white")
            ui.text("灵梦：行。就坐一会儿。叶子明天再说。", "pink")
            data.modify_relation("reimu", 120)
        elseif c == 2 then
            ui.text("灵梦：职责啊。说得真好听。", "pink")
            ui.text("灵梦：没人给钱，也没人记得。这算哪门子职责。", "pink")
            ui.text("她重新拿起扫帚，扫得比刚才快多了。", "white")
            data.modify_relation("reimu", 50)
        else
            ui.text("你接过扫帚。灵梦愣了一下。", "white")
            ui.text("灵梦：……喂，那边角落还没扫。", "pink")
            ui.text("她靠在柱子上看你，手没闲着，在剥一只橘子。", "white")
            ui.text("灵梦：剥好了。给。别谢我，剥多了吃不完。", "pink")
            data.modify_relation("reimu", 90)
        end

        -- 中间决策：她把「没人看的神社」这个话题推到明面上
        ui.text("天色暗下来。她拎着半筐落叶站了一会儿。", "white")
        ui.text("灵梦：喂。问个认真的。", "pink")
        ui.text("灵梦：要是哪天这神社真的没人来了，你还会上来吗？", "pink")

        local q = ui.ask_choice({ "会，已经习惯了", "你怎么想这么远", "那就把神社修好，让人来" })

        if q == 1 then
            ui.text("灵梦：习惯了啊。", "pink")
            ui.text("灵梦：……行。习惯比什么都可靠。", "pink")
            data.modify_relation("reimu", 20)
        elseif q == 2 then
            ui.text("灵梦：我？我没想。随便问问。", "pink")
            ui.text("灵梦：……问都问了，你倒是认真答。", "pink")
            data.modify_relation("reimu", 10)
        else
            ui.text("灵梦：修好？", "pink")
            ui.text("灵梦：……你这人。我随口一说，你就开始算工钱了。", "pink")
            data.modify_relation("reimu", 30)
        end

        ui.text("灵梦：……有个人在旁边，确实不太一样。", "pink")
        ui.text("灵梦：别误会。我说的是扫帚轻了。", "pink")

        data.set_stage("reimu", "close")
        data.set_flag("reimu", "story_02_done", true)
        ui.text("（与灵梦的关系：亲密）", "yellow")

        data.log_commit()
        ui.cg_off()
        ui.hide_character("reimu")
    end
}
