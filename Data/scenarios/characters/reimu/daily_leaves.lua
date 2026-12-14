-- 1→2 档日常：扫不尽的落叶（T-01，为 2/4「扫不尽的落叶」铺路，ADR-0011 新制）
-- 入口：在博丽神社选中灵梦 → 「陪她扫落叶」
-- 条件：好感 ≥ 550 且已完成 1/4；一次性（hide_flag）。不推进阶段。
-- 场景：神社院内 / 傍晚。

return {
    on_event = "story:reimu_leaves",

    hub = {
        char = "reimu",
        label = "陪她扫落叶",
        order = 41,
        category = "daily_story",
        require_relation = 550,
        require_flag = "reimu.story_01_done",
        hide_flag = "reimu.leaves_done",
    },

    execute = function()
        data.log_start("reimu", "扫不尽的落叶")

        world.set_time("evening")
        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("夕阳把神社院子染成橘红，墙角已经拢起两堆干枯的落叶。", "white")
        ui.text("灵梦握着竹扫帚扫到鸟居前，忽然停下手站在原地。", "white")
        ui.show_character("reimu", "serious", "center")
        ui.text("灵梦：这树叶落得没完没了。扫净一块，又掉下来一层。", "pink")
        ui.text("傍晚的风穿过树梢，刚聚拢的叶子又打着旋散回院子中央。", "white")

        local c = ui.ask_choice({ "拿扫帚一起扫", "坐石阶上陪你", "明天再扫吧" })

        if c == 1 then
            ui.text("灵梦：磨磨蹭蹭扫到天黑……你明天还来？", "pink")
            ui.text("她把最后一片叶子踢进叶堆，倚着扫帚擦掉额角的汗。", "white")
            data.modify_relation("reimu", 20)
            ui.text("（好感 +20）", "gray")
        elseif c == 2 then
            ui.text("灵梦：明天下雨，就不用扫了。", "pink")
            ui.text("你坐在石阶上没动，扫帚划过石板的声音渐渐慢下来。", "white")
            data.modify_relation("reimu", 14)
            ui.text("（好感 +14）", "gray")
        else
            ui.text("灵梦：明天还是我扫。", "pink")
            ui.text("她头也没抬，继续把新落的叶子拨向墙根。", "white")
            data.modify_relation("reimu", 10)
            ui.text("（好感 +10）", "gray")
        end

        data.set_flag("reimu", "leaves_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
