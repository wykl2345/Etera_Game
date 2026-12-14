-- 记忆碎片 ② 使用剧情：散场后的廊下（通过背包 use_event 触发）

return {
    on_event = "custom:reimu_glimmer_frag_2",

    execute = function()
        data.log_start("reimu", "记忆碎片·散场后的廊下")

        ui.set_background("shrine", "fade")
        ui.text("碎片化作细光散入空气，喧闹与寂静交替的画面浮了出来。", "white")
        ui.text("掌心泛起一点微光，喧闹声又退潮般消失在记忆里。", "white")
        ui.text("幻想乡的大家总喜欢聚到博丽神社来闹腾开宴会。", "white")
        ui.text("喝酒、吵闹、把院子折腾成一团，再各自飞回温暖的住处。", "white")
        ui.text("等最后一道身影翻过树梢，大殿立刻变回空旷的安静。", "white")
        ui.text("她早就习惯了这种落差，只把空酒瓶一个个收进木箱。", "white")
        ui.text("但手指落在瓶口边时，动作却总比平时慢上几拍。", "white")

        data.modify_relation("reimu", 5)
        data.set_flag("reimu", "glimmer_used_frag_2", true)
        ui.text("（灵梦好感 +5）", "gray")
        data.log_commit()
    end,
}
