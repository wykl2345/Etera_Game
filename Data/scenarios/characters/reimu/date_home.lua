-- 约会 4/5：她跟你到家门口（恋爱阶段）
-- 入口：带灵梦同行 → 回到「自宅」→ 主角行动栏高亮「约会 · 请她到家坐坐」
-- 条件：好感 ≥ 1050 且已完成 3/4；一次性（hide_flag）；**必须同行**
-- 场景：人间之里 自宅（傍晚；事件结束后可直接睡觉）

return {
    on_event = "story:reimu_date_home",

    hub = {
        char = "reimu",
        label = "请她到家坐坐",
        order = 37,
        require_relation = 1050,
        require_flag = "reimu.story_03_done",
        hide_flag = "reimu.date_home_done",
        stamina_cost = 5,
        date_scene = "home",   -- 约会：在哪个地点发起（目的地，ADR-0013）
    },

    execute = function()
        data.log_start("reimu", "她下山来你家")

        ui.set_background("home", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("傍晚你们一路下山，灵梦怀里抱着你落在神社的布包。", "white")
        ui.text("她说顺道去人里买酱油，木屐上沾了一路的泥。", "white")
        ui.text("灵梦：东西送到了。可别说我私吞。", "pink")

        world.set_time("evening")
        -- 同地点时无副作用；从别处被触发（自检/直接 emit）时也保证停在约会场景
        world.set_location("home")

        ui.text("你推开自家木门，院子里的晾衣绳空着。", "white")
        ui.text("灵梦抱着布包没往后退，屋里亮着一盏刚点上的油灯。", "white")
        ui.text("她的视线却越过你的肩膀，扫过屋里的矮桌和茶壶。", "white")
        ui.text("巷口飘来别家晚饭的米香，她的木屐尖在门石上蹭着。", "white")
        ui.text("（……她大概也没想好要不要进来。）", "white")

        local c = ui.ask_choice({ "进来屋里坐坐吧", "在门口稍等一下", "要不要留下吃饭" })

        if c == 1 then
            ui.show_character("reimu", "happy", "center")
            ui.text("灵梦：地方比神社的正殿还小，转个身都要撞到桌角。", "pink")
            ui.text("她嘴上挑剔着，却脱下木屐跨进门槛，在矮桌边坐了下来。", "white")
            data.modify_relation("reimu", 40)
            ui.text("（好感 +40　体力 -5）", "gray")
        elseif c == 2 then
            ui.text("灵梦：东西到了我就走了，神社里还有一堆碗没洗呢。", "pink")
            ui.text("她把布包塞进你怀里，在门前石阶站了一会儿才转身离去。", "white")
            data.modify_relation("reimu", 14)
            ui.text("（好感 +14　体力 -5）", "gray")
        else
            ui.text("灵梦：哈？你会做饭？……别把人里的灶台烧穿了就行。", "pink")
            ui.text("她半信半疑地盯着厨房方向，还是脱了鞋踩上屋里的草席。", "white")
            data.modify_relation("reimu", 35)
            ui.text("（好感 +35　体力 -5）", "gray")
        end

        data.set_flag("reimu", "date_home_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
