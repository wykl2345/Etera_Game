-- 博丽灵梦中篇《神社的无名微光》：全局 12 天到期定时器（优先级高于局部回响）
-- 到期后统一清理未触发的中间节点入口，推入终局结算节点等待玩家前往神社收束。

return {
    on_event = "custom:reimu_glimmer_expire",
    priority = "high",

    execute = function()
        if not data.get_flag("reimu", "glimmer_active", false) then
            return
        end
        if data.get_flag("reimu", "glimmer_done", false) then
            return
        end

        data.set_flag("reimu", "glimmer_arc_expired", true)
        data.set_flag("reimu", "glimmer_ready_02", false)
        data.set_flag("reimu", "glimmer_ready_03", false)
        data.set_flag("reimu", "glimmer_ready_04_stay", false)
        data.set_flag("reimu", "glimmer_ready_04_retreat", false)
        data.set_flag("reimu", "glimmer_ready_05", true)

        ui.text("连日盘桓在博丽山顶的金色流光，今早终于完全静了下来。", "white")
        ui.text("山顶林间的金光不知何时停了下来，风里再没有异样波动。", "white")
        ui.text("围绕博丽神社盘桓了十几天的微光似乎终于分出了结果。", "white")
        ui.text("无论她最后是怎么处理的，也该上去看一眼了。", "white")
        ui.text("你收拾好随身物件，望着通往神社山顶的石阶方向。", "white")
        ui.text("找个时间去一趟博丽神社，和灵梦谈谈这件事的收尾吧。", "white")
    end,
}
