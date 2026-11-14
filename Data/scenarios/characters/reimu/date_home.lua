-- 约会 4/5：她下山来你家（恋爱阶段）
-- Hub 入口：在博丽神社选中灵梦 → 「请她到家坐坐」
-- 条件：好感 ≥ 1050 且已完成 3/4；一次性（hide_flag）
-- 场景：神社（傍晚）→ 人间之里 自宅；结束后玩家停在自宅（可直接睡觉）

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
    },

    execute = function()
        data.log_start("reimu", "她下山来你家")

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("傍晚你刚走到鸟居前，灵梦拿着你昨天落下的布包追出来。", "white")
        ui.text("你请她干脆下山去家里喝口茶，她把布包往怀里抱紧了些。", "white")
        ui.text("灵梦：下山麻烦死了，这种东西明天你上山再拿也一样。", "pink")
        ui.text("灵梦：……算了，刚好去人里买酱油，顺道给你送下去。", "pink")

        world.set_time("evening")
        world.set_location("home")
        ui.set_background("home", "fade")

        ui.text("两人沿着长长的石阶往下走，她始终把布包拎在自己手里。", "white")
        ui.text("你推开自家木门，院子里的晾衣绳空着。", "white")
        ui.text("灵梦抱着布包站在门槛外，屋里亮着一盏刚点上的油灯。", "white")
        ui.text("灵梦：喏，送这个。东西还你了，可别说我私吞。", "pink")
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
