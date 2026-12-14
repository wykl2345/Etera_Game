-- 2→3 档事件：第一次被依赖（T-02）
-- 入口：在博丽神社选中灵梦 → 「去神社看看她」
-- 条件：好感 ≥ 700 且已完成 2/4；一次性（hide_flag）。不推进阶段。
-- 场景：神社 / 午后。她病了，嘴硬说只是有点冷（不写病危细节）。

return {
    on_event = "story:reimu_sick",

    hub = {
        char = "reimu",
        label = "去神社看看她",
        order = 43,
        category = "daily_story",
        require_relation = 700,
        require_flag = "reimu.story_02_done",
        hide_flag = "reimu.sick_done",
    },

    execute = function()
        data.log_start("reimu", "第一次被依赖")

        world.set_time("afternoon")
        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "serious", "center")

        ui.text("午后院里的石桌上摆着没沏的茶具，檐下晒着的白布被风吹得翻卷。", "white")
        ui.text("缘侧里外没人应声，你推开木格子门，看见灵梦裹着棉被缩在墙角。", "white")
        ui.text("你伸手探向她的额头，指背碰上一片发烫的热度。", "white")
        ui.text("灵梦：别碰。只是有点冷。", "pink")

        local c = ui.ask_choice({ "去人里买药", "留下来守着你", "那就先睡一觉" })

        if c == 1 then
            ui.text("灵梦：谁让你瞎跑下山的，这点风寒用不着买药。", "pink")
            ui.text("你提着油纸药包跨进门槛时，她已经掀开被子靠墙坐直了。", "white")
            data.modify_stat("player", "stamina", -10)
            data.modify_relation("reimu", 50)
            -- 早期玩家常常一分钱没有：买得起就付钱，买不起就赊账（不要出现负数余额）
            if data.get_stat("player", "money") >= 30 then
                data.modify_stat("player", "money", -30)
                ui.text("（好感 +50　金钱 -30　体力 -10）", "gray")
            else
                ui.text("灵梦：药钱先欠着。记我账上。", "pink")
                ui.text("（好感 +50　体力 -10）", "gray")
            end
        elseif c == 2 then
            ui.show_character("reimu", "normal", "center")
            ui.text("灵梦：……从没人给我做过这个。", "pink")
            ui.text("你拧干凉水里的布巾贴在她额头，灶间的壶正往外冒白气。", "white")
            data.modify_relation("reimu", 45)
            ui.text("（好感 +45）", "gray")
        else
            ui.text("灵梦：我睡一会儿就没事，你不用管。", "pink")
            ui.text("她拉起被角盖住半张脸，再睁眼时，你抱膝坐在敞开的门边。", "white")
            data.modify_relation("reimu", 15)
            ui.text("（好感 +15）", "gray")
        end

        data.set_flag("reimu", "sick_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
