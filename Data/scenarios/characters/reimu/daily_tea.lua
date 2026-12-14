-- 1→2 档日常：一起喝茶（T-01，ADR-0011 新制）
-- 入口：在博丽神社选中灵梦 → 「一起喝茶」
-- 条件：好感 ≥ 380 且已完成 1/4；一次性（hide_flag）。不推进阶段。
-- 场景：神社缘侧 / 午后。她第一次把第二只杯子拿出来。

return {
    on_event = "story:reimu_tea",

    hub = {
        char = "reimu",
        label = "一起喝茶",
        order = 39,
        category = "daily_story",
        require_relation = 380,
        require_flag = "reimu.story_01_done",
        hide_flag = "reimu.tea_done",
    },

    execute = function()
        data.log_start("reimu", "一起喝茶")

        world.set_time("afternoon")
        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("午后阳光斜照在缘侧木板上，石阶旁放着只冒热气的粗陶茶壶。", "white")
        ui.text("灵梦盘腿坐在缘侧边上，手里只捧着一只豁口的白瓷茶碗。", "white")
        ui.text("你站在台阶下没有挪步，她把茶碗放到身边空出的那块木板上。", "white")
        ui.text("她起身进屋翻找了一会儿，出来时把另一只旧茶杯搁在你面前。", "white")
        ui.text("灵梦：……站那么远做什么。茶快凉了。", "pink")

        local c = ui.ask_choice({ "坐下慢慢喝", "这茶多少钱", "站着喝完就走" })

        if c == 1 then
            ui.text("灵梦：坐吧。别挡着照进来的日头。", "pink")
            ui.text("她背过身去拎起茶壶倒茶，水线停在离杯沿半指的位置。", "white")
            data.modify_relation("reimu", 20)
            ui.text("（好感 +20）", "gray")
        elseif c == 2 then
            ui.text("灵梦：神社的茶不要钱。你的话另算。", "pink")
            ui.text("她往你面前那只杯里倒了半杯，转身把赛钱箱上的抹布拍平。", "white")
            data.modify_relation("reimu", 14)
            ui.text("（好感 +14）", "gray")
        else
            ui.text("灵梦：路上小心。", "pink")
            ui.text("你走到鸟居下才听见这句，回头时缘侧上只剩她一个人握着杯子。", "white")
            data.modify_relation("reimu", 8)
            ui.text("（好感 +8）", "gray")
        end

        data.set_flag("reimu", "tea_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
