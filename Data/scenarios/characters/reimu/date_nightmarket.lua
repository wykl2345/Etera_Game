-- 约会 1/5：人间之里的夜市（亲密阶段）
-- Hub 入口：在博丽神社选中灵梦 → 「带她去夜市」
-- 条件：好感 ≥ 700 且已完成 2/4；一次性（hide_flag）
-- 场景：神社（傍晚）→ 人间之里 夜市；结束后玩家停在市集

return {
    on_event = "story:reimu_date_nightmarket",

    hub = {
        char = "reimu",
        label = "带她去夜市",
        order = 34,
        require_relation = 700,
        require_flag = "reimu.story_02_done",
        hide_flag = "reimu.date_nightmarket_done",
        stamina_cost = 5,
    },

    execute = function()
        data.log_start("reimu", "人间之里的夜市")

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("傍晚的赛钱箱底只躺着三枚铜钱，灵梦把木盖啪地扣上。", "white")
        ui.text("你提起人里今晚有夜市，顺手把靠墙的竹扫帚扶正。", "white")
        ui.text("灵梦：人挤人的地方去凑什么热闹，嫌不够吵吗。", "pink")
        ui.text("灵梦：……不过团子摊确实开到挺晚。真拿你没办法，走吧。", "pink")

        world.set_time("evening")
        world.set_location("market")
        ui.set_background("market", "fade")

        ui.text("夜市刚亮起红纸灯笼，烤鱼摊的白烟顺着石板路飘散。", "white")
        ui.text("叫卖声从巷口滚到巷尾，热腾腾的糖水味扑面而来。", "white")
        ui.text("灵梦在团子摊前停住，盯着木牌上的墨字看了几秒。", "white")
        ui.text("灵梦：三串一百文，人里的物价什么时候涨成这样了。", "pink")
        ui.text("老板在炉边翻动竹签，米团子表皮烤出焦黄的脆壳。", "white")
        ui.text("她没去摸腰间的钱袋，只是站在摊子边沿没往后退。", "white")
        ui.text("（……大概，是在等风把那股甜味吹散吧。）", "white")

        local c = ui.ask_choice({ "买一串团子", "问小时候来过没", "把荷包收起来" })

        if c == 1 then
            ui.show_character("reimu", "happy", "center")
            ui.text("灵梦：我刚才可没说要吃……既然买了，拿来吧。", "pink")
            ui.text("她接过温热的团子，咬下一颗后又把另一串塞进你手里。", "white")
            data.modify_relation("reimu", 40)
            data.add_item("团子", 1)
            ui.text("（好感 +40　体力 -5　团子 ×1）", "gray")
        elseif c == 2 then
            ui.text("灵梦：小时候跟着前代巫女来过一次，买完糖人就回山上了。", "pink")
            ui.text("她伸手拨开人群边垂下的纸穗，步子比刚才慢了些。", "white")
            data.modify_relation("reimu", 30)
            ui.text("（好感 +30　体力 -5）", "gray")
        else
            ui.text("灵梦：怎么，比神社的赛钱箱还要瘪？拿去，分你一半。", "pink")
            ui.text("她从袖袋摸出几枚铜钱拍在摊上，把半根竹签递过来。", "white")
            data.modify_relation("reimu", 14)
            ui.text("（好感 +14　体力 -5）", "gray")
        end

        data.set_flag("reimu", "date_nightmarket_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
