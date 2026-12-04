-- 约会 1/5：人间之里的庙会（亲密阶段）
-- 入口：带灵梦同行 → 走到「市集」→ 主角行动栏高亮「约会 · 带她赶庙会」
-- 条件：好感 ≥ 700 且已完成 2/4；一次性（hide_flag）；**必须同行**
-- 场景：人间之里 市集（午后，庙会当天）

return {
    on_event = "story:reimu_date_market",

    hub = {
        char = "reimu",
        label = "带她赶庙会",
        order = 34,
        require_relation = 700,
        require_flag = "reimu.story_02_done",
        hide_flag = "reimu.date_market_done",
        stamina_cost = 5,
        date_scene = "market",   -- 约会：在哪个地点发起（目的地，ADR-0013）
    },

    execute = function()
        data.log_start("reimu", "人间之里的庙会")

        ui.set_background("market", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("庙会当天的人间之里，街口的彩布棚子已经撑起来了。", "white")
        ui.text("灵梦跟在你侧后方，走到人堆边上就放慢了脚步。", "white")
        ui.text("灵梦：人挤人的地方，有什么好凑的。", "pink")
        ui.text("灵梦：……团子摊就摆在街口。既然都到了，走过去看看。", "pink")

        world.set_time("afternoon")
        -- 同地点时无副作用；从别处被触发（自检/直接 emit）时也保证停在约会场景
        world.set_location("market")

        ui.text("庙会从街口一路摆进巷子，彩布棚子底下冒着热气。", "white")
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

        data.set_flag("reimu", "date_market_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
