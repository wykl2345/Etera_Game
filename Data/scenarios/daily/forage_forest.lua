-- 地点动作：魔法森林 · 采集
-- 仅在魔法森林出现；纯物品与经验收益，不绑定角色、不改变好感度

return {
    on_event = "action:scene_forage_forest",

    hub = {
        label = "采集",
        order = 10,
        require_scene = "magic_forest",
        stamina_cost = 15,
        daily_limit = 3,
    },

    execute = function()
        ui.set_background("forest", "fade")
        ui.text("林间薄雾压得很低，腐叶底下冒出零星伞盖。", "white")

        local comp = world.get_companion()
        local marisa = data.get_chara("marisa")
        if comp == "marisa" then
            ui.show_character("marisa", "grin", "left")
            ui.text("魔理沙：眼力不错嘛，发光的那些多半长在老树根旁。", "orange")
        elseif comp == "reimu" then
            ui.show_character("reimu", "normal", "left")
            ui.text("灵梦：别挑颜色太扎眼的，吃坏肚子我可不管。", "pink")
        elseif marisa and marisa.location == "magic_forest" then
            ui.text("不远处传来扫帚擦过树枝的响动，魔理沙也在附近寻摸。", "white")
        end

        local c = ui.ask_choice({ "搜寻树根暗处", "深入雾气林间", "采摘林边野茶" })

        if c == 1 then
            local qty = util.random_range(1, 2)
            ui.text("你拨开潮湿的苔藓，在老松根隙里摸到几株微光菌子。", "white")
            data.add_item("glowing_mushroom", qty)
            data.modify_stat("player", "exp", 5)
            ui.text("（发光蘑菇 ×" .. qty .. "　经验 +5）", "gray")
        elseif c == 2 then
            local roll = util.random_range(1, 10)
            if roll <= 7 then
                ui.text("雾气深处菌群更密，你小心挑出两朵成色最好的装进布袋。", "white")
                data.add_item("glowing_mushroom", 2)
                data.modify_stat("player", "exp", 8)
                ui.text("（发光蘑菇 ×2　经验 +8）", "gray")
            else
                ui.text("脚下湿滑绊了一跤，篮子里的野菌磕碎了大半，手肘也擦破了。", "red")
                data.add_item("glowing_mushroom", 1)
                data.modify_stat("player", "hp", -8)
                data.modify_stat("player", "exp", 6)
                ui.text("（发光蘑菇 ×1　生命 -8　经验 +6）", "gray")
            end
        else
            ui.text("你沿着林缘向阳坡摘下一把嫩叶，顺手捆进油纸袋里。", "white")
            data.add_item("煎茶", 1)
            data.modify_stat("player", "exp", 4)
            ui.text("（煎茶 ×1　经验 +4）", "gray")
        end

        if comp == "marisa" then
            ui.hide_character("marisa")
        elseif comp == "reimu" then
            ui.hide_character("reimu")
        end
    end,
}
