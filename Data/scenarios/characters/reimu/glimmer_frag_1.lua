-- 记忆碎片 ① 使用剧情：凉透的茶杯（通过背包 use_event 触发）

return {
    on_event = "custom:reimu_glimmer_frag_1",

    execute = function()
        data.log_start("reimu", "记忆碎片·凉透的茶杯")

        ui.set_background("shrine", "fade")
        ui.text("手里的茶杯碎片微微发烫，一段神社旧景顺着金光漫开。", "white")
        ui.text("微弱的金光自掌心散开，傍晚神社的空气漫了过来。", "white")
        ui.text("博丽神社在太阳落山后总是安静得特别快。", "white")
        ui.text("她习惯只烧一壶刚好够一个人喝的水，坐在走廊边看晚霞。", "white")
        ui.text("有时茶泡得太满，喝到最后一口时早已凉透。", "white")
        ui.text("她也不去重新加热，只是端着微凉的杯子对着空院子发呆。", "white")
        ui.text("没人来的时候，连风吹过鸟居的声音都显得太吵了。", "white")

        data.modify_relation("reimu", 5)
        data.set_flag("reimu", "glimmer_used_frag_1", true)
        ui.text("（灵梦好感 +5）", "gray")
        data.log_commit()
    end,
}
