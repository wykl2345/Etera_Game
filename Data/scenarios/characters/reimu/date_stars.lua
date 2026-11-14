-- 约会 5/5：后山的星星（恋爱阶段）
-- Hub 入口：在博丽神社选中灵梦 → 「陪她夜巡后山」
-- 条件：好感 ≥ 1050 且已完成 3/4；一次性（hide_flag）
-- 场景：博丽神社 后山（夜里）；使用已入库的备用 CG（夜谈·地图）
-- 提示：没有新 CG 素材，故沿用 reimu_unkown_evening_meeting_with_map

return {
    on_event = "story:reimu_date_stars",

    hub = {
        char = "reimu",
        label = "陪她夜巡后山",
        order = 38,
        require_relation = 1050,
        require_flag = "reimu.story_03_done",
        hide_flag = "reimu.date_stars_done",
        stamina_cost = 5,
    },

    execute = function()
        data.log_start("reimu", "后山的星星")

        world.set_time("night")
        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("入夜后的神社格外静，灵梦从廊柱上摘下点好的竹柄灯笼。", "white")
        ui.text("你看见她要往后山去，主动接话想陪她走这一趟夜路。", "white")
        ui.text("灵梦：我自己巡山习惯了，灯笼也不重，用不着谁跟着。", "pink")
        ui.text("灵梦：……黑灯瞎火的，算了，手闲着也是闲着，你来提着。", "pink")

        ui.text("她把竹柄灯笼递到你手里，自己走在旁边带路。", "white")
        ui.text("后山的土路窄而曲折，草丛里三三两两飞着淡绿的萤火虫。", "white")
        ui.text("山顶的松林豁然开朗，整片清冷的星空压在树梢上头。", "white")
        ui.text("巡完一圈，你们回到神社，屋里点着一盏油灯。", "white")

        ui.cg("reimu_unkown_evening_meeting_with_map")
        ui.show_character("reimu", "normal", "center")
        ui.text("灵梦在矮桌上摊开一张边缘起毛的手绘地图。", "white")
        ui.text("地图上画着神社周围的山道，其中一条小径被墨水反复描粗。", "white")
        ui.text("那条弯弯曲曲的线穿过老杉树，正是你平时上山走的那条。", "white")
        ui.text("灵梦：……山路晚上不好认，画清楚点省得谁踩空摔下去。", "pink")

        local c = ui.ask_choice({ "这粗线画的是哪条", "以后夜里我陪你巡", "萤火虫比星星近啊" })

        if c == 1 then
            ui.show_character("reimu", "happy", "center")
            ui.text("灵梦：走的人多了，就该用浓墨描粗一点，省得看着费劲。", "pink")
            ui.text("她把地图折成整齐的方块收进袖袋，转头去看窗外的夜色。", "white")
            data.modify_relation("reimu", 40)
            ui.text("（好感 +40　体力 -5）", "gray")
        elseif c == 2 then
            ui.text("灵梦：……那今晚你先走前面。要是带错路我可不认。", "pink")
            ui.text("她把地图转向你这边，指尖在描粗的那条线上敲了敲。", "white")
            data.modify_relation("reimu", 36)
            ui.text("（好感 +36　体力 -5）", "gray")
        else
            ui.text("灵梦：飞得再近，天亮以后还不是得躲回草丛里。", "pink")
            ui.text("她顺着你的话往窗外看，最后什么都没再说。", "white")
            data.modify_relation("reimu", 22)
            ui.text("（好感 +22　体力 -5）", "gray")
        end

        data.set_flag("reimu", "date_stars_done", true)
        data.log_commit()
        ui.cg_off()
        ui.hide_character("reimu")
    end
}
