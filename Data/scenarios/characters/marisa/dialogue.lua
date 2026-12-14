-- 角色剧本：雾雨魔理沙 · 日常闲聊与情境对话
-- Hub 入口：选中魔理沙 → 「聊聊」
-- 已拆除原「看她搜集的破烂」免费送蘑菇逻辑，蘑菇采集归属魔法森林「采集」动作

local SCENE_BG = {
    home = "home",
    market = "market",
    hakurei_shrine = "shrine",
    magic_forest = "forest",
}

local HELLO_CHAT = {
    low = {
        {
            title = "林间初遇",
            lines = {
                { "M", "……找我有事？" },
                { "N", "魔理沙把扫帚靠在树干上，抬头看着你。" },
            },
        },
    },
    mid = {
        {
            title = "稀客上门",
            lines = {
                { "M", "哟，稀客啊。" },
                { "N", "她停下手里擦拭八卦炉的布。" },
            },
        },
    },
    high = {
        {
            title = "新调药水",
            lines = {
                { "M", "来得正好！刚调了瓶新东西，看看？" },
                { "N", "魔理沙冲你招了招手，桌上摆着两只小玻璃瓶。" },
            },
        },
    },
}

local OUTSIDE_HELLO = {
    {
        title = "一道逛逛",
        lines = {
            { "M", "难得一起出来逛，想聊点啥？" },
            { "N", "魔理沙四下张望着，脚步轻快。" },
        },
    },
    {
        title = "歇脚片刻",
        lines = {
            { "N", "魔理沙拍拍衣摆上的灰，站到你身旁。" },
            { "M", "这边景致还挺新鲜，说两句再走吧。" },
        },
    },
}

local GENERAL_CHAT = {
    {
        title = "魔导书与炉火",
        lines = {
            { "M", "昨天新搭了口小炉子，差点把实验桌一起点着。" },
            { "N", "她把焦了一角的袖口往身后藏了藏。" },
            { "M", "不过新配的闪光粉倒是比以前亮两倍！" },
        },
    },
    {
        title = "扫帚保养",
        lines = {
            { "M", "扫帚柄打过蜡，飞起来顺手多了。" },
            { "N", "她抬脚蹭了蹭地面，扫帚尖跟着翘起一寸。" },
            { "M", "下次带你绕湖飞一圈试试？" },
        },
    },
    {
        title = "星屑笔记",
        lines = {
            { "M", "夜里画符阵最省事，抬头就能对着星星找准头。" },
            { "M", "就是老忘了写笔记，回头自己都认不出哪笔先画。" },
        },
    },
    {
        title = "借来的书",
        lines = {
            { "M", "红魔馆那边新进了几本厚书，先借来翻翻再说。" },
            { "N", "她拍了拍鼓囊囊的围裙口袋，里头露出半截书角。" },
            { "M", "等我看完自然会还，这叫永久借阅！" },
        },
    },
}

local SCENE_CHAT = {
    home = {
        {
            title = "借宿一角",
            lines = {
                { "N", "魔理沙四下打量着你的木桌和柜子。" },
                { "M", "你这儿收拾得真齐整，连找东西都不用翻箱倒柜。" },
                { "M", "要是我的屋子也这么宽敞，能多塞两架魔导书呢。" },
            },
        },
        {
            title = "壶里的热茶",
            lines = {
                { "M", "村里买来的茶叶确实比我自己晾的香。" },
                { "N", "她捧着杯子吸了一口热气。" },
                { "M", "歇够了咱们再出门，不急。" },
            },
        },
        {
            title = "院门外的路",
            lines = {
                { "M", "住人间之里就是方便，去市集买糖不用飞半天。" },
                { "M", "下回缺材料我先拐你这儿喝口水。" },
            },
        },
    },
    market = {
        {
            title = "旧书摊淘宝",
            lines = {
                { "N", "魔理沙蹲在旧物摊前，翻着几只铜制小零件。" },
                { "M", "瞧见没，这玩意拿来做炉芯的卡扣正合适。" },
                { "M", "摊主认不出门道，几枚铜板就能拿下。" },
            },
        },
        {
            title = "街边糖炒栗子",
            lines = {
                { "M", "那边刚出锅的栗子闻着真香！" },
                { "N", "她踮起脚往摊位那头望了两眼。" },
                { "M", "别光看着，走，凑近看看多少钱一袋。" },
            },
        },
        {
            title = "人来人往",
            lines = {
                { "M", "市集吵归吵，比森林里热闹多了。" },
                { "M", "买完东西正好回林子试新药水。" },
            },
        },
    },
    hakurei_shrine = {
        {
            title = "神社屋檐下",
            lines = {
                { "N", "魔理沙坐在缘侧边上，两脚一前一后晃悠。" },
                { "M", "还是博丽神社这边风大，夏天待着最凉快。" },
                { "M", "就是茶总被某人藏在里屋，不好自己动手拿。" },
            },
        },
        {
            title = "山脚风景",
            lines = {
                { "M", "从鸟居往下望，村里的瓦顶看着只有指甲大。" },
                { "M", "每次飞上来偷懒，第一眼先看这边有没有炊烟。" },
            },
        },
        {
            title = "赛钱箱前",
            lines = {
                { "M", "听说今天神社也没进几枚铜钱？" },
                { "N", "她压低声音朝里屋指了指。" },
                { "M", "待会儿别在灵梦面前提钱字，会挨扫帚的。" },
            },
        },
    },
    magic_forest = {
        {
            title = "林间常路",
            lines = {
                { "N", "魔理沙轻车熟路地绕开一丛带刺的低矮灌木。" },
                { "M", "这片树影每天都在变，不过我闭着眼都能飞出去。" },
                { "M", "真想找亮晶晶的蘑菇，往雾浓的那几棵老树下看准没错。" },
            },
        },
        {
            title = "木屋烟囱",
            lines = {
                { "M", "瞧见前面树梢上面那缕白烟没？那就是我家。" },
                { "M", "药水熬过头时烟会变成紫色的，老远就能认出来。" },
            },
        },
        {
            title = "森林夜色",
            lines = {
                { "M", "到傍晚林子里全是虫鸣，比村口还吵。" },
                { "M", "不过安静下来的时候，拿来练八卦炉再合适不过。" },
            },
        },
    },
}

local PRESENT_CHAT = {
    reimu = {
        {
            title = "灵梦也在附近",
            lines = {
                { "M", "哎呀，灵梦也在这儿呢？今天可真凑巧。" },
                { "R", "别把你的实验废料乱扔，不然我照样丢出去。" },
                { "M", "放心啦，今天出门只带了空袋子！" },
            },
        },
        {
            title = "红白与黑白",
            lines = {
                { "R", "你们俩逛一圈倒挺精神。" },
                { "M", "那可不！有我带路，少绕了多少弯。" },
                { "R", "……别把人带进泥坑里就行。" },
            },
        },
        {
            title = "茶水争夺",
            lines = {
                { "M", "灵梦，待会儿顺路回去泡壶热茶呗。" },
                { "R", "先干活，不出力想白喝可没门。" },
                { "N", "两个人你一句我一句地走在了前面。" },
            },
        },
    },
}

local COLLECT_CHAT = {
    {
        title = "架上的瓶瓶罐罐",
        lines = {
            { "N", "长木桌上排着一溜贴满手写标签的玻璃瓶。" },
            { "M", "这瓶是晨露，那瓶是荧光粉——缺了野生菌就得自己去林子里采咯。" },
            { "M", "挑个顺眼的瓶子看看？别摇太狠就行。" },
        },
    },
    {
        title = "旧魔导具堆",
        lines = {
            { "N", "角落里堆着几盏生锈的提灯和折了柄的放大镜。" },
            { "M", "别看它们旧，拆下来的铜片都能拿来修八卦炉。" },
            { "M", "你手气要是好，改天去森林采集保准收获比我多。" },
        },
    },
}

local BYE_CHAT = {
    {
        title = "挥手道别",
        lines = {
            { "M", "哎，这就走啦？有空再来找我！" },
            { "N", "魔理沙朝你摆了摆手。" },
        },
    },
    {
        title = "跨上扫帚",
        lines = {
            { "M", "那我先去忙我的实验啦，回见 da☆ze！" },
            { "N", "她提着扫帚转身往林深处走去。" },
        },
    },
}

local function choose(bank, key)
    if bank == nil or #bank == 0 then return nil end
    local last = data.get_flag("marisa", key, 0)
    local other = {}
    for i = 1, #bank do
        if i ~= last then
            other[#other + 1] = i
        end
    end
    if #other == 0 then other = { 1 } end
    local idx = other[util.random_range(1, #other)]
    data.set_flag("marisa", key, idx)
    return bank[idx]
end

local shown_reimu = false

local function display(entry)
    if entry == nil then return end
    for _, line in ipairs(entry.lines) do
        if line[1] == "M" then
            ui.text("魔理沙：" .. line[2], "orange")
        elseif line[1] == "R" then
            if not shown_reimu then
                ui.show_character("marisa", "grin", "right")
                ui.show_character("reimu", "normal", "left")
                shown_reimu = true
            end
            ui.text("灵梦：" .. line[2], "pink")
        elseif line[1] == "N" then
            ui.text(line[2], "white")
        elseif line[1] == "H" then
            ui.show_character("marisa", line[2], shown_reimu and "right" or "center")
        end
    end
end

local DAILY_FULL_CHAT_LIMIT = 3

local function calc_daily_chat_gain(base_gain)
    local day_key = "daily_chat_count_" .. tostring(world.get_day())
    local used = data.get_flag("marisa", day_key, 0)
    data.set_flag("marisa", day_key, used + 1)
    if used < DAILY_FULL_CHAT_LIMIT then
        return base_gain, false
    end
    return 1, true
end

return {
    on_event = "dialogue:marisa",

    -- 同行者打招呼与睡前道别（剧本优先于 Data/config/companion.yaml）
    companion = {
        char = "marisa",
        greetings = {
            "走啦走啦，磨蹭什么！",
            "这一带我熟，跟紧点儿。",
            "要不要顺便去森林采点蘑菇？",
            "看什么看，走啊！",
        },
        sleep_partings = {
            "我也先溜了，明天再来找你玩！",
            "早点睡啊，明天一起去林子转转。",
            "天色不早了，我骑扫帚回去啦 da☆ze。",
            "今儿逛得挺爽，明天见！",
        },
    },

    hub = {
        char = "marisa",
        label = "聊聊",
        order = 10,
        daily_limit = 0,
        category = "dialogue",
        no_time_cost = true,
    },

    execute = function()
        data.log_start("marisa", "闲聊")
        shown_reimu = false
        local loc = world.get_location()
        local rel = data.get_relation("marisa")
        local is_comp = (world.get_companion() == "marisa")
        local reimu = data.get_chara("reimu")
        local reimu_here = (reimu ~= nil and reimu.location == loc)
        local at_forest = (loc == "magic_forest")

        ui.set_background(SCENE_BG[loc] or "forest", "fade")
        ui.show_character("marisa", "grin", "center")

        if not at_forest then
            display(choose(OUTSIDE_HELLO, "last_out_hello"))
        elseif rel >= 30 then
            display(choose(HELLO_CHAT.high, "last_hello_high"))
        elseif rel >= 10 then
            display(choose(HELLO_CHAT.mid, "last_hello_mid"))
        else
            display(choose(HELLO_CHAT.low, "last_hello_low"))
        end

        local has_ctx = (not at_forest) or is_comp or reimu_here
        local action = ""
        if at_forest and has_ctx then
            local c = ui.ask_choice({ "聊聊魔法", "聊聊这儿", "翻看她的收藏", "告辞" })
            action = ({ "chat", "ctx", "collect", "bye" })[c] or "bye"
        elseif not at_forest then
            local c = ui.ask_choice({ "聊聊魔法", "聊聊这儿", "告辞" })
            action = ({ "chat", "ctx", "bye" })[c] or "bye"
        else
            local c = ui.ask_choice({ "聊聊魔法", "翻看她的收藏", "告辞" })
            action = ({ "chat", "collect", "bye" })[c] or "bye"
        end

        if action == "chat" then
            display(choose(GENERAL_CHAT, "last_general_chat"))
            local gain, capped = calc_daily_chat_gain(12)
            data.modify_relation("marisa", gain)
            ui.text(capped and "（好感 +1　今日常规好感次数已满）" or "（好感 +12）", "gray")
        elseif action == "ctx" then
            local pool = {}
            for _, item in ipairs(SCENE_CHAT[loc] or SCENE_CHAT.magic_forest) do
                pool[#pool + 1] = item
            end
            if reimu_here then
                for _, item in ipairs(PRESENT_CHAT.reimu) do
                    pool[#pool + 1] = item
                end
            end
            local key = "last_ctx_chat_" .. loc .. (reimu_here and "_r" or "")
            display(choose(pool, key))
            local gain, capped = calc_daily_chat_gain(14)
            data.modify_relation("marisa", gain)
            ui.text(capped and "（好感 +1　今日常规好感次数已满）" or "（好感 +14）", "gray")
        elseif action == "collect" then
            display(choose(COLLECT_CHAT, "last_collect_chat"))
            local gain, capped = calc_daily_chat_gain(18)
            data.modify_relation("marisa", gain)
            ui.text(capped and "（好感 +1　今日常规好感次数已满）" or "（好感 +18）", "gray")
        else
            display(choose(BYE_CHAT, "last_bye_chat"))
        end

        if shown_reimu then
            ui.hide_character("reimu")
        end
        ui.hide_character("marisa")
        data.log_commit()
    end,
}
