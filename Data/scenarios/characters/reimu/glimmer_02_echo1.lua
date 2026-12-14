-- 博丽灵梦中篇《神社的无名微光》第一幕回响：因果落地与后山石碑
-- 回收 Day 1「帮她/调侃」分支细节，推进至后山石碑调查，并挂起 +3 天第二幕定时器。

return {
    on_event = "story:reimu_glimmer_02",

    hub = {
        char = "reimu",
        label = "微光的去向",
        order = 45,
        category = "arc_story",
        arc_title = "神社的无名微光",
        require_scene = "hakurei_shrine",
        require_flag = "reimu.glimmer_ready_02",
        hide_flag = "reimu.glimmer_02_done",
    },

    execute = function()
        data.log_start("reimu", "神社的无名微光·探碑")

        local day1 = data.get_flag("reimu", "glimmer_day1", "help")
        ui.set_background("shrine", "fade")
        ui.show_character("reimu", "normal", "center")

        if day1 == "help" then
            ui.text("刚走上石阶，你就闻到一股比平时更浓的茶香。", "white")
            ui.text("灵梦把一只温热的茶杯推到你面前的桌沿上。", "white")
            ui.text("灵梦：……给。前天不是让你帮忙烧水了吗。", "pink")
            ui.text("灵梦：今天从人间之里换了新茶，算回礼。", "pink")
            ui.text("灵梦：不过那层霜真不是妖精干的，光点越来越多了。", "pink")
        else
            ui.text("今天的院子出奇干净，石板上连一片落叶都没有。", "white")
            ui.text("灵梦叉着腰站在走廊边，得意地扬了扬下巴。", "white")
            ui.text("灵梦：看清楚了？我一大早把神社里里外外全扫净了。", "pink")
            ui.text("灵梦：免得某人又说这里招惹了奇怪的东西。", "pink")
            ui.text("话音刚落，几缕金光偏偏从后山飘来，绕着扫帚打转。", "white")
            ui.text("灵梦：……啧，真不是卫生的问题。去后山看看。", "pink")
        end

        ui.set_background("forest", "fade")
        ui.show_character("reimu", "serious", "center")
        ui.text("两人来到后山旧石碑前，林间光点比前天密了不少。", "white")
        ui.text("灵梦甩出的符咒只让金光晃了晃，很快又安静聚拢回来。", "white")
        ui.text("灵梦：……打又打不散，真是麻烦死了。", "pink")
        ui.text("灵梦：今天先回去吧，过两天我再重新布个阵看看。", "pink")

        data.modify_relation("reimu", 10)
        ui.text("（好感 +10）", "gray")

        data.set_flag("reimu", "glimmer_ready_02", false)
        data.set_flag("reimu", "glimmer_02_done", true)
        event.after_days(3, "custom:reimu_glimmer_echo")

        ui.hide_character("reimu")
        data.log_commit()
    end,
}
