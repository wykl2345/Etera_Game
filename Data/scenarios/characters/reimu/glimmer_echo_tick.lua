-- 博丽灵梦中篇《神社的无名微光》：局部回响定时器回调（TASK-012 event.after_days）
-- 到期后不强行打断当前地点流程，而是解锁下一节点，待玩家下次前往博丽神社时出现。

return {
    on_event = "custom:reimu_glimmer_echo",

    execute = function()
        if not data.get_flag("reimu", "glimmer_active", false) then
            return
        end
        if data.get_flag("reimu", "glimmer_arc_expired", false) then
            return
        end

        local next_flag = ""
        if not data.get_flag("reimu", "glimmer_02_done", false) then
            next_flag = "glimmer_ready_02"
        elseif not data.get_flag("reimu", "glimmer_03_done", false) then
            next_flag = "glimmer_ready_03"
        elseif not data.get_flag("reimu", "glimmer_04_done", false) then
            if data.get_flag("reimu", "glimmer_stage2", "") == "stay" then
                next_flag = "glimmer_ready_04_stay"
            else
                next_flag = "glimmer_ready_04_retreat"
            end
        else
            return
        end

        data.set_flag("reimu", next_flag, true)

        ui.text("山脚的风拂过树梢，博丽神社那头泛起一点遥远的微响。", "white")
        ui.text("清晨推开窗时，远处博丽神社方向的林梢亮了一瞬。", "white")
        ui.text("几点细小的金色微光在阳光底下浮沉，很快又隐进雾里。", "white")
        ui.text("你忽然想起灵梦前两天皱着眉搁下的那杯茶。", "white")
        ui.text("算算日子，神社那头的异样多半又起了新变化。", "white")
        ui.text("今天抽空去博丽神社看看灵梦那边的情况吧。", "white")
    end,
}
