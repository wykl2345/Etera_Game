-- 1→2 档日常：擦亮的赛钱箱（T-01，喜剧向，ADR-0011 新制）
-- 入口：在博丽神社选中灵梦 → 「擦赛钱箱」
-- 条件：好感 ≥ 450 且已完成 1/4；一次性（hide_flag）。不推进阶段。
-- 场景：神社拜殿前 / 早晨。

return {
    on_event = "story:reimu_saisen",

    hub = {
        char = "reimu",
        label = "擦赛钱箱",
        order = 40,
        category = "daily_story",
        require_relation = 450,
        require_flag = "reimu.story_01_done",
        hide_flag = "reimu.saisen_done",
    },

    execute = function()
        data.log_start("reimu", "擦亮的赛钱箱")

        world.set_time("morning")
        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("清晨的山雾还没散尽，灵梦蹲在拜殿前用干布反复擦着赛钱箱。", "white")
        ui.text("漆面被磨得发亮，木板上照得出她头顶那枚晃动的红蝴蝶结。", "white")
        ui.text("灵梦：擦亮一点，也许有人愿意往里扔。", "pink")
        ui.text("你走近屈指敲了敲箱盖，空箱的内壁传出一声闷响。", "white")

        local c = ui.ask_choice({ "投一枚进去", "帮她擦箱子", "你靠什么吃饭" })

        if c == 1 then
            -- 身上有钱就自己投；没钱她把袖袋里那枚按给你（玩家可能一分钱都没有）
            if data.get_stat("player", "money") >= 10 then
                ui.text("灵梦：……谢了。", "pink")
                ui.text("铜钱落进空箱底，她盯着木缝看了好一会儿才把布巾叠回袖袋。", "white")
                data.modify_stat("player", "money", -10)
                data.modify_relation("reimu", 18)
                ui.text("（好感 +18　金钱 -10）", "gray")
            else
                ui.text("灵梦：你身上有几个钱我还不知道？拿去。", "pink")
                ui.text("她从袖袋摸出一枚铜钱按进你手心，抬了抬下巴示意你投。", "white")
                data.modify_relation("reimu", 16)
                ui.text("（好感 +16）", "gray")
            end
        elseif c == 2 then
            ui.show_character("reimu", "happy", "center")
            ui.text("灵梦：顺着木纹擦，别把红漆刮花了。", "pink")
            ui.text("她往石板旁边让出半个身位，把角落里那块干布递给你。", "white")
            data.modify_stat("player", "stamina", -5)
            data.modify_relation("reimu", 12)
            ui.text("（好感 +12　体力 -5）", "gray")
        else
            ui.text("灵梦：香火钱，还有妖怪退治的报酬。够活。", "pink")
            ui.text("她拿木柄敲了敲空箱壁，把滑到耳后的蝴蝶结重新别回脑后。", "white")
            data.modify_relation("reimu", 8)
            ui.text("（好感 +8）", "gray")
        end

        data.set_flag("reimu", "saisen_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
