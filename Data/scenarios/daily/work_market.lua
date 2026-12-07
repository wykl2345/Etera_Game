-- 地点动作：市集 · 打零工
-- 仅在人间之里市集出现；提供稳定金钱收入与少量物品/经验收益

return {
    on_event = "action:scene_work_market",

    hub = {
        label = "打零工",
        order = 10,
        require_scene = "market",
        stamina_cost = 20,
        daily_limit = 2,
    },

    execute = function()
        ui.set_background("market", "fade")
        ui.text("早市的摊位一排排支开，掌柜正缺人手搬货记账。", "white")

        local c = ui.ask_choice({ "帮杂货铺搬货", "替茶摊招呼客", "帮书肆理账目" })

        if c == 1 then
            local pay = util.random_range(45, 65)
            ui.text("你扛着米袋和酱油桶来回跑了十来趟，胳膊直发酸。", "white")
            ui.text("掌柜抓出一把铜钱数好塞进你手里。", "white")
            data.modify_stat("player", "money", pay)
            data.modify_stat("player", "exp", 5)
            ui.text("（金钱 +" .. pay .. "　经验 +5）", "gray")
        elseif c == 2 then
            ui.text("茶摊午间客流不断，你端茶擦桌脚不沾地忙到收摊。", "white")
            ui.text("老板娘发了工钱，又往你手里塞了包没卖完的煎茶。", "white")
            data.modify_stat("player", "money", 35)
            data.add_item("煎茶", 1)
            data.modify_stat("player", "exp", 5)
            ui.text("（金钱 +35　煎茶 ×1　经验 +5）", "gray")
        else
            ui.text("你蹲在书柜前把借阅登记和进货账单重新核了一遍。", "white")
            ui.text("账房先生查完一页不差，爽快地结清了报酬。", "white")
            data.modify_stat("player", "money", 50)
            data.modify_stat("player", "exp", 10)
            ui.text("（金钱 +50　经验 +10）", "gray")
        end
    end,
}
