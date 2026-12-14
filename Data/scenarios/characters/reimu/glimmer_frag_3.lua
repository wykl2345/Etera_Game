-- 记忆碎片 ③ 使用剧情：微光的温度（使用后解锁第三幕隐藏选项）

return {
    on_event = "custom:reimu_glimmer_frag_3",

    execute = function()
        data.log_start("reimu", "记忆碎片·微光的温度")

        ui.set_background("shrine", "fade")
        ui.text("微光化作点点暖流融进夜风，缠绕神社多日的真相终于明朗。", "white")
        ui.text("温暖却克制的微光浮在掌心，像她平时泡的一盏粗茶。", "white")
        ui.text("缠绕神社多日的金光，从来不是外面飘来的无名执念。", "white")
        ui.text("博丽巫女向来不向神明祈愿，也不习惯开口留人。", "white")
        ui.text("那些没说出口的盼望，在漫长的黄昏里一点点积攒了下来。", "white")
        ui.text("「要是明天也有人来就好了」，竟化作了驱不散的光。", "white")
        ui.text("它们之所以一直绕着神社打转，只因为它们的主人在这里。", "white")

        data.modify_relation("reimu", 5)
        data.set_flag("reimu", "glimmer_used_frag_3", true)
        ui.text("（灵梦好感 +5　已记下微光的真相）", "gray")
        data.log_commit()
    end,
}
