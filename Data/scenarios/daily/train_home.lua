-- 地点动作：自宅 · 自主锻炼
-- 仅在自宅出现；用于拓展主角基础属性与经验成长，不涉及角色好感

return {
    on_event = "action:scene_train_home",

    hub = {
        label = "自主锻炼",
        order = 10,
        require_scene = "home",
        stamina_cost = 20,
        daily_limit = 0,
    },

    execute = function()
        ui.set_background("home", "fade")
        ui.text("院子不大，正好用来活动筋骨、理清呼吸。", "white")

        local c = ui.ask_choice({ "锤炼体魄步法", "静坐吐纳调息", "复盘实战经验" })

        if c == 1 then
            ui.text("你绕着木桩反复折返跑与出拳，汗水浸透了袖口。", "white")
            ui.text("收势时肩背酸沉，呼吸却比先前稳了不少。", "white")
            data.modify_stat("player", "max_hp", 5)
            data.modify_stat("player", "hp", 5)
            data.modify_stat("player", "exp", 8)
            ui.text("（最大生命 +5　生命 +5　经验 +8）", "gray")
        elseif c == 2 then
            ui.text("你在廊下盘膝闭目，顺着鼻息一呼一吸调整体内灵力。", "white")
            ui.text("半个时辰过去，指尖聚起的气流凝实了一圈。", "white")
            data.modify_stat("player", "max_mp", 5)
            data.modify_stat("player", "mp", 5)
            data.modify_stat("player", "exp", 8)
            ui.text("（最大法力 +5　法力 +5　经验 +8）", "gray")
        else
            ui.text("你把近几日遇见的招式拆成起手与闪避，在纸上逐条记下。", "white")
            ui.text("理清几处破绽后，手脚间的配合顺畅了许多。", "white")
            data.modify_stat("player", "exp", 15)
            ui.text("（经验 +15）", "gray")
        end
    end,
}
