-- 博丽灵梦中篇《神社的无名微光》终局结算（timer_arc 第 12 天到期后触发）
-- 三种结局：完美结局（解锁恋爱期茶香日常）/ 普通结局 / 超时兜底结局，并清理过程旗标。

return {
    on_event = "story:reimu_glimmer_05",

    hub = {
        char = "reimu",
        label = "微光散尽后",
        order = 48,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_flag = "reimu.glimmer_ready_05",
        hide_flag = "reimu.glimmer_done",
    },

    execute = function()
        data.log_start("reimu", "神社的无名微光·终章")

        local resolved = data.get_flag("reimu", "glimmer_resolved", false)
        local stage2 = data.get_flag("reimu", "glimmer_stage2", "")
        local rel = data.get_relation("reimu")

        ui.set_background("shrine", "fade")

        if resolved and stage2 == "stay" and rel >= 1050 then
            ui.show_character("reimu", "happy", "center")
            ui.text("清晨阳光铺满走廊，木桌正中多了一只冒热气的茶杯。", "white")
            ui.text("灵梦把自己最惯用的竹盘推近你，耳根微红却语气自然。", "white")
            ui.text("灵梦：看什么看？只是顺手多泡了一杯而已。", "pink")
            ui.text("灵梦：以前总觉得神社太大，待久了空落落的。", "pink")
            ui.text("灵梦：不过现在嘛……好像也没那么讨厌了。", "pink")
            ui.text("灵梦：喂，明天也记得早点过来啊。", "pink")
            data.modify_relation("reimu", 30)
            ui.text("（好感 +30　已解锁恋爱期走廊茶话）", "gray")
            data.set_flag("reimu", "glimmer_love_daily_unlocked", true)
            data.set_flag("reimu", "glimmer_ending", "perfect")
        elseif resolved then
            ui.show_character("reimu", "happy", "center")
            ui.text("神社彻底恢复了往日的懒散平静，风里只有松香与茶气。", "white")
            ui.text("灵梦伸了个长长的懒腰，难得干脆地朝你偏头笑了笑。", "white")
            ui.text("灵梦：这次的事姑且算你帮上忙了，谢啦。", "pink")
            ui.text("灵梦：三天内茶水费全免——不过点心还是得你自己带。", "pink")
            data.modify_relation("reimu", 15)
            ui.text("（好感 +15）", "gray")
            data.set_flag("reimu", "glimmer_ending", "normal")
        else
            ui.show_character("reimu", "normal", "center")
            ui.text("再次上山时微光已彻底不见，灵梦正独自拿扫帚慢扫落叶。", "white")
            ui.text("她眼底还留着淡淡倦意，见你来了仍如常抬手招呼。", "white")
            ui.text("灵梦：哦，最近挺忙的嘛。后山的光我前两天自己解决了。", "pink")
            ui.text("灵梦：反正也是巫女分内的差事。进来喝口热茶吧。", "pink")
            data.set_flag("reimu", "glimmer_ending", "fallback")
        end

        -- 清理本次弧线全部过程状态，保留 glimmer_done / ending / 解锁标记
        data.set_flag("reimu", "glimmer_active", false)
        data.set_flag("reimu", "glimmer_ready_02", false)
        data.set_flag("reimu", "glimmer_ready_03", false)
        data.set_flag("reimu", "glimmer_ready_04_stay", false)
        data.set_flag("reimu", "glimmer_ready_04_retreat", false)
        data.set_flag("reimu", "glimmer_ready_05", false)
        data.set_flag("reimu", "glimmer_arc_expired", false)
        data.set_flag("reimu", "glimmer_done", true)

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
