-- 约会 2/5：魔法森林的蘑菇（亲密阶段）
-- Hub 入口：在博丽神社选中灵梦 → 「陪她去采菌子」
-- 条件：好感 ≥ 700 且已完成 2/4；一次性（hide_flag）
-- 场景：神社（午后）→ 魔法森林边缘；结束后玩家停在魔法森林

return {
    on_event = "story:reimu_date_forest",

    hub = {
        char = "reimu",
        label = "陪她去采菌子",
        order = 35,
        require_relation = 700,
        require_flag = "reimu.story_02_done",
        hide_flag = "reimu.date_forest_done",
        stamina_cost = 5,
    },

    execute = function()
        data.log_start("reimu", "魔法森林的蘑菇")

        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        ui.text("午后的缘侧晒得发烫，灵梦正往旧布袋里塞小竹刀。", "white")
        ui.text("你凑过去看了看布袋大小，提议陪她一起去森林采菌子。", "white")
        ui.text("灵梦：茶点快断顿了。森林雾大本不想带人……算了，布袋重。", "pink")
        ui.text("灵梦：跟丢了可别指望我回头找你。", "pink")

        world.set_time("afternoon")
        world.set_location("magic_forest")
        ui.set_background("forest", "fade")

        ui.text("魔法森林边缘浮着一层白雾，脚下的落叶湿软微凉。", "white")
        ui.text("枯树根的背阴处长着一簇蓝白色蘑菇，在雾里泛出微光。", "white")
        ui.text("灵梦：别踩到菌伞，沿着树根跟紧我走，别乱跑。", "pink")
        ui.text("雾气深处响起一阵碎笑，一只小妖精探出半个脑袋偷看。", "white")
        ui.text("灵梦：别在那边晃悠，再凑近就把你塞进茶壶里煮了。", "pink")
        ui.text("树丛簌簌响了两声，那点细小的影子很快钻回白雾里。", "white")

        local c = ui.ask_choice({ "跟紧她走", "拉住她袖子", "自己去找" })

        if c == 1 then
            ui.show_character("reimu", "happy", "center")
            ui.text("灵梦：算你识相。把布袋撑开，这几朵菌伞完整的都收起来。", "pink")
            ui.text("她放慢步子挑拣，临走时把一颗最亮的发光蘑菇放进你掌心。", "white")
            data.modify_relation("reimu", 40)
            data.add_item("glowing_mushroom", 1)
            ui.text("（好感 +40　体力 -5　发光蘑菇 ×1）", "gray")
        elseif c == 2 then
            ui.text("灵梦：抓紧了就别乱晃，前面全是湿苔藓，路滑。", "pink")
            ui.text("红白色的宽袖口垂在腕间，她并没有把手臂抽回去。", "white")
            data.modify_relation("reimu", 30)
            ui.text("（好感 +30　体力 -5）", "gray")
        else
            ui.text("灵梦：叫你别乱跑偏不听，在这白雾里转圈好玩吗？", "pink")
            ui.text("她拨开蕨草走到你面前，伸手扯住你的衣领往大路带。", "white")
            data.modify_relation("reimu", 16)
            ui.text("（好感 +16　体力 -5）", "gray")
        end

        data.set_flag("reimu", "date_forest_done", true)
        data.log_commit()
        ui.hide_character("reimu")
    end
}
