import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useGameStore, type HubButton, type HubDate, type HubCharacter } from './game'
import { useSettingsStore } from './settings'
import { wsClient } from '../ws/client'
import type { WsMessage } from '../ws/client'

/** 直接投递一条 WS 消息（模拟后端推送），避免起真实连接 */
function dispatch(msg: WsMessage): void {
  ;(wsClient as unknown as { dispatch(m: WsMessage): void }).dispatch(msg)
}

function hubButton(overrides: Partial<HubButton> = {}): HubButton {
  return {
    char: 'reimu',
    label: '去神社看看',
    event: 'story:reimu_01',
    order: 30,
    available: true,
    reason: null,
    stamina_cost: 0,
    daily_limit: 0,
    used_today: null,
    ...overrides,
  }
}

beforeEach(() => {
  setActivePinia(createPinia())
  wsClient.clearHandlers()
  vi.spyOn(wsClient, 'send').mockImplementation(() => {})
  vi.spyOn(console, 'warn').mockImplementation(() => {})
  vi.spyOn(console, 'debug').mockImplementation(() => {})
})

afterEach(() => {
  vi.restoreAllMocks()
})

describe('Overlay Host（P3）', () => {
  it('主菜单打开小游戏：根界面不变，主界面保持挂载', () => {
    const s = useGameStore()
    s.uiMode = 'main_menu'

    s.openMinigame()

    expect(s.uiMode).toBe('main_menu')
    expect(s.overlay?.moduleId).toBe('minigame')
    expect(s.overlay?.input).toEqual({ gameId: 'slime_battle' })
    expect(s.overlay?.requestId).toBeNull()
  })

  it('完成后关闭覆盖层，仍停留在打开它的主菜单', () => {
    const s = useGameStore()
    s.uiMode = 'main_menu'
    s.openMinigame()

    s.finishMinigame({ won: true })

    expect(s.uiMode).toBe('main_menu')
    expect(s.overlay).toBeNull()
  })

  it('重复完成是幂等的（不会二次 pop / 空壳）', () => {
    const s = useGameStore()
    s.uiMode = 'main_menu'
    s.openMinigame()

    s.finishMinigame({ won: true })
    s.finishMinigame({ won: true })

    expect(s.uiMode).toBe('main_menu')
    expect(s.overlay).toBeNull()
  })

  it('DSL minigame.start：根界面保持 game，完成后按 requestId 回传', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.bindHandlers()

    dispatch({
      type: 'minigame.start',
      requestId: 'req-1',
      payload: { game_id: 'slime_battle' },
    })
    expect(s.uiMode).toBe('game')
    expect(s.overlay?.moduleId).toBe('minigame')
    expect(s.overlay?.requestId).toBe('req-1')

    s.completeOverlay({ won: true })

    expect(s.uiMode).toBe('game')
    expect(s.overlay).toBeNull()
    expect(wsClient.send).toHaveBeenCalledWith({
      type: 'minigame.result',
      requestId: 'req-1',
      payload: { result: { won: true } },
    })
  })

  it('取消覆盖层会回传 cancelled', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.bindHandlers()
    dispatch({
      type: 'minigame.start',
      requestId: 'req-2',
      payload: { game_id: 'slime_battle' },
    })

    s.cancelOverlay()

    expect(s.overlay).toBeNull()
    expect(wsClient.send).toHaveBeenCalledWith({
      type: 'minigame.result',
      requestId: 'req-2',
      payload: { result: { cancelled: true } },
    })
  })

  it('覆盖层存在时不允许存档/快速读档', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.openMinigame()

    expect(s.canPersist).toBe(false)
  })

  it('旧实例的迟到回调不会关闭新覆盖层', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.openMinigame()
    const oldId = s.overlay?.id
    s.completeOverlay({ won: true }, 'completed', 'component', oldId)
    expect(s.overlay).toBeNull()

    s.openMinigame()
    const currentId = s.overlay?.id
    s.completeOverlay({ won: true }, 'completed', 'component', oldId)
    expect(s.overlay?.id).toBe(currentId)

    s.completeOverlay({ won: true }, 'completed', 'component', currentId)
    expect(s.overlay).toBeNull()
  })

  it('回主菜单会静默清理覆盖层', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.openMinigame()

    s.backToMenu()

    expect(s.uiMode).toBe('main_menu')
    expect(s.overlay).toBeNull()
  })

  it('记录 overlay-open / overlay-close 转移', () => {
    const s = useGameStore()
    s.uiMode = 'main_menu'

    s.openMinigame()
    const opened = s.uiTransitions[s.uiTransitions.length - 1]
    expect(opened).toMatchObject({
      action: 'overlay-open',
      fromMode: 'main_menu',
      toMode: 'main_menu',
      overlay: { moduleId: 'minigame' },
    })

    s.finishMinigame({ won: true })
    const closed = s.uiTransitions[s.uiTransitions.length - 1]
    expect(closed).toMatchObject({
      action: 'overlay-close',
      fromMode: 'main_menu',
      toMode: 'main_menu',
      overlay: { moduleId: 'minigame' },
      reason: 'completed',
    })
  })
})

describe('视觉指令时序（文本确认进度）', () => {
  it('CG 先入队，文本确认后才显示；cg_off 等玩家推进后才清除', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.bindHandlers()

    dispatch({ type: 'ui.text', payload: { text: '第一行' } })
    dispatch({ type: 'ui.cg', payload: { name: 'reimu_01_afternoon' } })
    expect(s.cgImage).toBeNull()

    s.setTextAck(1)
    expect(s.cgImage).toBe('reimu_01_afternoon')

    dispatch({ type: 'ui.cg', payload: { name: null } })
    expect(s.cgImage).toBe('reimu_01_afternoon')

    s.userAdvance(1)
    expect(s.cgImage).toBeNull()
  })

  it('立绘 hide 不会在玩家读完前提前消失', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.bindHandlers()

    dispatch({ type: 'ui.text', payload: { text: '第一行' } })
    dispatch({
      type: 'ui.character_show',
      payload: { char_id: 'reimu', expression: 'normal', position: 'center' },
    })
    s.setTextAck(1)
    expect(s.characters.get('reimu')?.expression).toBe('normal')

    dispatch({ type: 'ui.character_hide', payload: { char_id: 'reimu' } })
    expect(s.characters.has('reimu')).toBe(true)

    s.userAdvance(1)
    expect(s.characters.has('reimu')).toBe(false)
  })

  it('表情切换等文本读完再发生', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.bindHandlers()

    dispatch({
      type: 'ui.character_show',
      payload: { char_id: 'reimu', expression: 'normal', position: 'center' },
    })
    dispatch({ type: 'ui.text', payload: { text: '第一行' } })
    dispatch({
      type: 'ui.character_show',
      payload: { char_id: 'reimu', expression: 'happy', position: 'center' },
    })
    expect(s.characters.get('reimu')?.expression).toBe('normal')

    s.setTextAck(1)
    expect(s.characters.get('reimu')?.expression).toBe('happy')
  })

  it('destructive 指令会阻塞后续视觉指令，保持顺序', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.bindHandlers()

    dispatch({
      type: 'ui.character_show',
      payload: { char_id: 'reimu', expression: 'normal', position: 'center' },
    })
    dispatch({ type: 'ui.text', payload: { text: '第一行' } })
    dispatch({ type: 'ui.character_hide', payload: { char_id: 'reimu' } })
    dispatch({
      type: 'ui.character_show',
      payload: { char_id: 'marisa', expression: 'grin', position: 'right' },
    })

    s.setTextAck(1)
    expect(s.characters.has('reimu')).toBe(true)
    expect(s.characters.has('marisa')).toBe(false)

    s.userAdvance(1)
    expect(s.characters.has('reimu')).toBe(false)
    expect(s.characters.has('marisa')).toBe(true)
  })

  it('ui.clear 会丢弃上一段未执行的视觉指令', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.bindHandlers()

    dispatch({ type: 'ui.text', payload: { text: '第一行' } })
    dispatch({ type: 'ui.cg', payload: { name: 'reimu_01_afternoon' } })
    dispatch({ type: 'ui.clear' })

    s.setTextAck(1)
    expect(s.cgImage).toBeNull()
    expect(s.pendingVisuals).toHaveLength(0)
  })
})

describe('过期的 WebSocket 消息', () => {
  it('连接断开后标记 connectionLost（不再假装卡死）', () => {
    const s = useGameStore()
    s.bindHandlers()

    dispatch({ type: '__connection_closed' })

    expect(s.connected).toBe(false)
    expect(s.connectionLost).toBe(true)
  })

  it('主菜单收到迟到的 event.done 不会强行切到 Hub', () => {
    const s = useGameStore()
    s.uiMode = 'main_menu'
    s.bindHandlers()

    dispatch({ type: 'event.done', payload: { event: 'story:reimu_01' } })

    expect(s.uiMode).toBe('main_menu')
  })

  it('Hub 行动被后端拒绝且页面无内容时，回到 Hub 而不是停在空壳', () => {
    const s = useGameStore()
    s.uiMode = 'hub'
    s.bindHandlers()

    s.chooseHubButton(hubButton())
    expect(s.uiMode).toBe('game')
    expect(s.textFlow).toHaveLength(0)

    dispatch({
      type: 'event.result',
      payload: { ok: false, event: 'story:reimu_01', reason: '对话进行中，请先完成当前对话' },
    })

    expect(s.uiMode).toBe('hub')
    expect(s.textFlow).toHaveLength(0)
  })

  it('Hub 场景信息带 background 时立即切换背景', () => {
    const s = useGameStore()
    s.uiMode = 'hub'
    s.bindHandlers()

    dispatch({
      type: 'hub.buttons',
      payload: {
        scene: {
          id: 'home',
          name: '自宅',
          region_name: '人间之里',
          desc: '',
          can_sleep: true,
          background: 'home',
          shop: null,
          adjacent: [],
        },
        characters: [],
        buttons: [],
      },
    })

    expect(s.background).toBe('home')
  })

  it('从 Hub 进入角色行动时保留地点背景（避免先闪一下空背景）', () => {
    const s = useGameStore()
    s.uiMode = 'hub'
    s.background = 'home'

    s.chooseHubButton(hubButton())

    expect(s.uiMode).toBe('game')
    expect(s.background).toBe('home')
  })

  it('旧事件的 event.done 不会结束当前新事件', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.pendingEvent = { name: 'story:reimu_02', epoch: s.uiEpoch }
    s.bindHandlers()

    dispatch({ type: 'event.done', payload: { event: 'story:reimu_01' } })

    expect(s.uiMode).toBe('game')
    expect(s.eventFinished).toBe(false)
    expect(s.pendingEvent?.name).toBe('story:reimu_02')
  })

  it('当前事件的 event.done 且无内容时回 Hub', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.pendingEvent = { name: 'on_game_start', epoch: s.uiEpoch }
    s.bindHandlers()

    dispatch({ type: 'event.done', payload: { event: 'on_game_start' } })

    expect(s.uiMode).toBe('hub')
    expect(s.pendingEvent).toBeNull()
  })

  it('自检从 Hub 切到叙事界面（否则选项无处显示）', () => {
    const s = useGameStore()
    s.uiMode = 'hub'

    s.runSelftest()

    expect(s.uiMode).toBe('game')
    expect(s.pendingEvent?.name).toBe('custom:run_selftest')
  })

  it('睡觉 → 叙事界面 → day_advance 结束信号 → Hub', () => {
    const s = useGameStore()
    s.uiMode = 'hub'
    s.bindHandlers()

    dispatch({ type: 'sleep.result', payload: { ok: true } })
    expect(s.uiMode).toBe('game')
    expect(s.pendingEvent?.name).toBe('day_advance')

    dispatch({ type: 'event.done', payload: { event: 'day_advance' } })
    expect(s.uiMode).toBe('hub')
  })

  it('主菜单收到迟到的 sleep.result 不会切进空游戏页', () => {
    const s = useGameStore()
    s.uiMode = 'main_menu'
    s.bindHandlers()

    dispatch({ type: 'sleep.result', payload: { ok: true } })

    expect(s.uiMode).toBe('main_menu')
  })

  it('主菜单收到迟到的 minigame.start 不会顶掉主菜单', () => {
    const s = useGameStore()
    s.uiMode = 'main_menu'
    s.bindHandlers()

    dispatch({ type: 'minigame.start', payload: { game_id: 'slime_battle' } })

    expect(s.uiMode).toBe('main_menu')
    expect(s.overlay).toBeNull()
  })

  it('界面已切换后，迟到的读档结果被丢弃', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.panel = 'load'
    s.bindHandlers()

    s.loadFromSlot(1)
    s.backToMenu()
    dispatch({ type: 'load.result', payload: { ok: true, dialogue: [] } })

    expect(s.uiMode).toBe('main_menu')
  })

  it('读档成功后关闭读档面板（读档完整结束）', () => {
    const s = useGameStore()
    s.uiMode = 'game'
    s.panel = 'load'
    s.bindHandlers()

    s.loadFromSlot(1)
    dispatch({ type: 'load.result', payload: { ok: true, dialogue: [] } })

    expect(s.uiMode).toBe('hub')
    expect(s.panel).toBeNull()
  })
})

// ── 同行者（ADR-0013）───────────────────────────────────────────────────────
describe('同行者与约会入口', () => {
  function hubCharacter(overrides: Partial<HubCharacter> = {}): HubCharacter {
    return {
      char_id: 'reimu',
      name: '博丽灵梦',
      relation: 400,
      location: 'hakurei_shrine',
      companion: false,
      invite_reason: null,
      ...overrides,
    }
  }

  function hubDate(overrides: Partial<HubDate> = {}): HubDate {
    return {
      ...hubButton({ event: 'story:reimu_date_market', label: '带她赶庙会', date_scene: 'hakurei_shrine' }),
      date_scene: 'hakurei_shrine',
      scene: 'hakurei_shrine',
      ...overrides,
    }
  }

  it('hub.buttons 带同行者/约会/同寝数据时全部落到 store', () => {
    const s = useGameStore()
    s.bindHandlers()

    dispatch({
      type: 'hub.buttons',
      payload: {
        scene: {
          id: 'hakurei_shrine', name: '博丽神社', region_name: '博丽神社',
          desc: '', can_sleep: true, background: 'shrine', shop: null, adjacent: [],
        },
        characters: [hubCharacter({ companion: true })],
        buttons: [],
        dates: [hubDate()],
        companion: {
          char_id: 'reimu', name: '博丽灵梦', relation: 400,
          location: 'hakurei_shrine', has_greetings: true,
        },
        sleep_together: { ok: true, char: 'reimu', name: '博丽灵梦', reason: null },
      },
    })

    expect(s.companion?.char_id).toBe('reimu')
    expect(s.hubDates).toHaveLength(1)
    expect(s.hubDates[0].label).toBe('带她赶庙会')
    expect(s.sleepTogether?.ok).toBe(true)
  })

  it('约会按钮不进角色行动列表（统一走主角栏）', () => {
    const s = useGameStore()
    s.hubSelectedChar = 'reimu'
    s.hubButtons = [
      hubButton({ event: 'dialogue:reimu', label: '聊聊', order: 10 }),
      hubButton({ event: 'story:reimu_date_market', label: '带她赶庙会', date_scene: 'hakurei_shrine' }),
    ]

    const events = s.hubCharButtons.map((b) => b.event)
    expect(events).toEqual(['dialogue:reimu'])
  })

  it('点约会 → 与剧本按钮同一条通路（emit_event + 切叙事界面）', () => {
    const s = useGameStore()
    s.uiMode = 'hub'
    s.chooseDate(hubDate())

    expect(s.uiMode).toBe('game')
    expect(s.pendingEvent?.name).toBe('story:reimu_date_market')
    expect(wsClient.send).toHaveBeenCalledWith({
      type: 'game.emit_event',
      payload: { event: 'story:reimu_date_market' },
    })
  })

  it('约会不可用时只弹提示，不切界面', () => {
    const s = useGameStore()
    s.uiMode = 'hub'
    s.chooseDate(hubDate({ available: false, reason: '体力不足（需要 5）' }))

    expect(s.uiMode).toBe('hub')
    expect(s.toast).toContain('体力不足')
    expect(wsClient.send).not.toHaveBeenCalled()
  })

  it('打招呼回复 → 气泡内容与序号递增（每次点击都重新定位）', () => {
    const s = useGameStore()
    s.bindHandlers()

    dispatch({ type: 'companion.say', payload: { char: 'reimu', name: '博丽灵梦', text: '……有事？' } })
    const first = s.companionBubble
    expect(first?.text).toBe('……有事？')

    dispatch({ type: 'companion.say', payload: { char: 'reimu', name: '博丽灵梦', text: '走快点。' } })
    expect(s.companionBubble?.text).toBe('走快点。')
    expect(s.companionBubble!.seq).toBe(first!.seq + 1)
  })

  it('邀请成功 → 记录同行者并重新拉 Hub 数据', () => {
    const s = useGameStore()
    s.bindHandlers()

    dispatch({
      type: 'companion.result',
      payload: {
        ok: true, action: 'invite', char: 'reimu', name: '博丽灵梦',
        companion: {
          char_id: 'reimu', name: '博丽灵梦', relation: 400,
          location: 'hakurei_shrine', has_greetings: true,
        },
      },
    })

    expect(s.companion?.char_id).toBe('reimu')
    expect(wsClient.send).toHaveBeenCalledWith({ type: 'game.hub' })
    expect(s.toast).toContain('一起走')
  })

  it('邀请失败 → 只弹原因，不改同行者状态', () => {
    const s = useGameStore()
    s.bindHandlers()

    dispatch({
      type: 'companion.result',
      payload: { ok: false, action: 'invite', char: 'reimu', reason: '好感不足（120/350）' },
    })

    expect(s.companion).toBeNull()
    expect(s.toast).toContain('好感不足')
  })

  it('同寝 → 发 game.sleep{together:true}，等 day_advance 收尾', () => {
    const s = useGameStore()
    s.uiMode = 'hub'
    s.sleepTogether = { ok: true, char: 'reimu', name: '博丽灵梦', reason: null }

    s.doSleepTogether()

    expect(wsClient.send).toHaveBeenCalledWith({
      type: 'game.sleep',
      payload: { together: true },
    })
    expect(s.uiMode).toBe('game')
    expect(s.pendingEvent?.name).toBe('day_advance')
  })

  it('hub.buttons 写入 scene_actions 到 hubSceneActions', () => {
    const s = useGameStore()
    s.bindHandlers()
    const act = hubButton({ char: '', event: 'action:scene_forage_forest', label: '采集', require_scene: ['magic_forest'] })

    dispatch({
      type: 'hub.buttons',
      payload: {
        scene: { id: 'magic_forest', name: '魔法森林', region_name: '魔法森林', desc: '', can_sleep: false, background: 'forest', shop: null, adjacent: [] },
        characters: [],
        buttons: [],
        scene_actions: [act],
        dates: [],
        companion: null,
        sleep_together: null,
      },
    })

    expect(s.hubSceneActions).toHaveLength(1)
    expect(s.hubSceneActions[0].event).toBe('action:scene_forage_forest')
  })

  it('同寝不可用时只弹原因，不进叙事界面', () => {
    const s = useGameStore()
    s.uiMode = 'hub'
    s.sleepTogether = { ok: false, char: 'reimu', reason: '好感不足（900/1050）' }

    s.doSleepTogether()

    expect(s.uiMode).toBe('hub')
    expect(s.toast).toContain('好感不足')
  })
})

// ── 组件源码守卫：模板里不许用非空断言 ─────────────────────────────────────
describe('CompanionBar 源码守卫', () => {
  it('模板不用 companion! 非空断言（卸载时 ref 回调求值会抛错、DOM 残留）', () => {
    // 背景：`<button :ref="(el) => setTileEl(companion!.char_id, el)">` 在元素
    // **卸载**时也会被调用，那时 companion 已是 null → TypeError 打断 Vue 的
    // patch，整块「同行者」DOM 留在页面上（结束同行后那一栏不消失的真因）。
    const file = fileURLToPath(new URL('../components/CompanionBar.vue', import.meta.url))
    const src = readFileSync(file, 'utf8')
    const tpl = src.slice(src.indexOf('<template>'), src.indexOf('</template>'))

    expect(tpl).not.toMatch(/companion!/)
    expect(tpl).not.toMatch(/\bc!\./)
    expect(tpl).toContain(':data-char-id="c.char_id"')
    // ref 回调必须只用元素自身信息登记
    expect(tpl).toContain(':ref="setTileEl"')
  })
})

// ── WS 协议与共享常量契约（NFR-3 / TASK-006）─────────────────────────────────
describe('WS 协议契约一致性（protocol/ws_schema.json）', () => {
  it('前端发送的 WS 消息类型全部在 schema 中登记', async () => {
    const { WS_SCHEMA } = await import('../protocol/schema')
    const schemaC2S = new Set(Object.keys(WS_SCHEMA.client_to_server))
    const gameSrc = readFileSync(fileURLToPath(new URL('./game.ts', import.meta.url)), 'utf8')
    const sent = new Set<string>()
    for (const m of gameSrc.matchAll(/wsClient\.send\(\s*\{\s*type:\s*['"]([a-z0-9_]+\.[a-z0-9_]+)['"]/g)) {
      sent.add(m[1])
    }
    const missing = [...sent].filter((t) => !schemaC2S.has(t))
    expect(missing).toEqual([])
  })

  it('schema 要求处理的服务端消息均在 game.ts 或 audio.ts 中有监听', async () => {
    const { WS_SCHEMA } = await import('../protocol/schema')
    const gameSrc = readFileSync(fileURLToPath(new URL('./game.ts', import.meta.url)), 'utf8')
    const audioSrc = readFileSync(fileURLToPath(new URL('../audio.ts', import.meta.url)), 'utf8')

    const gameHandlers = new Set<string>()
    for (const m of gameSrc.matchAll(/wsClient\.on\(\s*['"]([a-z0-9_]+\.[a-z0-9_]+)['"]/g)) {
      gameHandlers.add(m[1])
    }
    const audioHandlers = new Set<string>()
    for (const m of audioSrc.matchAll(/['"](audio\.[a-z_]+)['"]/g)) {
      audioHandlers.add(m[1])
    }

    const unhandled: string[] = []
    for (const [type, meta] of Object.entries(WS_SCHEMA.server_to_client)) {
      const target = (meta as { handled_by: string }).handled_by
      if (target === 'game_store' && !gameHandlers.has(type)) unhandled.push(type)
      if (target === 'audio' && !audioHandlers.has(type)) unhandled.push(type)
    }
    expect(unhandled).toEqual([])
  })

  it('共享好感阶段表在 -150 边界与 ADR-0011 一致，且 delete.result 正确弹提示', async () => {
    const { RELATION_STAGES } = await import('../protocol/schema')
    const findStage = (rel: number) =>
      RELATION_STAGES.find((s) => rel >= s.lo && rel <= s.hi)?.key
    expect(findStage(-151)).toBe('hostile')
    expect(findStage(-150)).toBe('distant')
    expect(findStage(349)).toBe('neutral')
    expect(findStage(350)).toBe('friendly')
    expect(findStage(1400)).toBe('soulmate')

    const s = useGameStore()
    s.bindHandlers()
    dispatch({ type: 'delete.result', payload: { ok: true, slot_id: 1 } })
    expect(s.toast).toBe('存档已删除')
    dispatch({ type: 'delete.result', payload: { ok: false, slot_id: 1 } })
    expect(s.toast).toBe('删除存档失败')
  })
})

// ── 音频播放回归（TASK-017）──────────────────────────────────────────────────
describe('音频播放回归（clearHandlers 不清空音频 / 实时音量 / 取消防幽灵）', () => {
  it('store.connect() 清理并重绑后，audio.music_play 仍能正常触发并随设置实时调音量', async () => {
    const { stopBgm, getAudioDebugState } = await import('../audio')
    const { useSettingsStore } = await import('./settings')

    const created: Array<{
      src: string
      loop: boolean
      volume: number
      paused: boolean
      listeners: Map<string, Set<() => void>>
      play: ReturnType<typeof vi.fn>
      pause: ReturnType<typeof vi.fn>
      load: ReturnType<typeof vi.fn>
      removeAttribute: ReturnType<typeof vi.fn>
      addEventListener: (ev: string, fn: () => void) => void
      removeEventListener: (ev: string, fn: () => void) => void
    }> = []

    const origAudio = globalThis.Audio
    class FakeAudio {
      src = ''
      loop = false
      preload = ''
      volume = 1
      paused = true
      listeners = new Map<string, Set<() => void>>()
      play = vi.fn(() => {
        this.paused = false
        return Promise.resolve()
      })
      pause = vi.fn(() => {
        this.paused = true
      })
      load = vi.fn()
      removeAttribute = vi.fn((attr: string) => {
        if (attr === 'src') this.src = ''
      })
      addEventListener(ev: string, fn: () => void) {
        if (!this.listeners.has(ev)) this.listeners.set(ev, new Set())
        this.listeners.get(ev)!.add(fn)
      }
      removeEventListener(ev: string, fn: () => void) {
        this.listeners.get(ev)?.delete(fn)
      }
      constructor() {
        created.push(this)
      }
    }
    ;(globalThis as unknown as { Audio: unknown }).Audio = FakeAudio

    try {
      const settings = useSettingsStore()
      settings.set('musicVolume', 0.8)

      const s = useGameStore()
      s.connect()

      // 关键回归：connect() 调用 clearHandlers() 后，audio.music_play 必须仍然生效
      dispatch({ type: 'audio.music_play', payload: { name: 'shrine_day', volume: 0.5, loop: true } })
      expect(created.length).toBe(1)
      expect(created[0].src).toContain('/audio/music/shrine_day.mp3')
      expect(created[0].volume).toBeCloseTo(0.4, 5)
      expect(getAudioDebugState().bgmName).toBe('shrine_day')

      // .mp3 404 时应回退 .wav
      created[0].listeners.get('error')?.forEach((fn) => fn())
      expect(created[0].src).toContain('/audio/music/shrine_day.wav')

      // 实时调节设置音量必须立即同步到当前 BGM
      settings.set('musicVolume', 0.25)
      expect(created[0].volume).toBeCloseTo(0.125, 5)

      // 停止播放后，旧元素的迟到 error 事件不得触发幽灵回退播放
      const playsBeforeStop = created[0].play.mock.calls.length
      dispatch({ type: 'audio.music_stop', payload: { fade_out: true } })
      expect(created[0].pause).toHaveBeenCalled()
      created[0].listeners.get('error')?.forEach((fn) => fn())
      expect(created[0].play.mock.calls.length).toBe(playsBeforeStop)
    } finally {
      stopBgm()
      ;(globalThis as unknown as { Audio: unknown }).Audio = origAudio
    }
  })

  it('卖出与送礼回执优先显示中文 name 而非英文 item ID', () => {
    const s = useGameStore()
    s.bindHandlers()

    dispatch({
      type: 'sell.result',
      payload: { ok: true, item: 'glowing_mushroom', name: '发光蘑菇', count: 1, income: 40 },
    })
    expect(s.toast).toContain('发光蘑菇')
    expect(s.toast).not.toContain('glowing_mushroom')

    dispatch({
      type: 'gift.result',
      payload: { ok: true, item: 'glowing_mushroom', name: '发光蘑菇', gain: 30, relation: 40, liked: true },
    })
    expect(s.toast).toContain('发光蘑菇')
    expect(s.toast).not.toContain('glowing_mushroom')
  })

  it('session.ready 恢复挂起选项与游戏模式（TASK-011）', () => {
    const s = useGameStore()
    s.bindHandlers()

    dispatch({
      type: 'session.ready',
      payload: {
        session_id: 'sid-123',
        resumed: true,
        mode: 'game',
        dialogue: [{ type: 'ui.text', payload: { text: '恢复的对话', color: 'white', bold: false } }],
        pending_prompt: {
          type: 'ui.ask_choice',
          requestId: 'req-resume-1',
          payload: { options: ['继续', '取消'] },
        },
        active_event: 'dialogue:reimu',
        event_finished: false,
      },
    })

    expect(s.sessionId).toBe('sid-123')
    expect(s.uiMode).toBe('game')
    expect(s.textFlow[0]?.text).toBe('恢复的对话')
    expect(s.choice?.requestId).toBe('req-resume-1')
    expect(s.choice?.options).toEqual(['继续', '取消'])
  })

  it('多同行者列表、单独离队与 sleep_qte 透传选项（TASK-013）', () => {
    const s = useGameStore()
    s.bindHandlers()

    dispatch({
      type: 'hub.buttons',
      payload: {
        characters: [],
        buttons: [],
        scene_actions: [],
        dates: [],
        companion: { char_id: 'reimu', name: '博丽灵梦', relation: 1200, location: 'home', has_greetings: true },
        companions: [
          { char_id: 'reimu', name: '博丽灵梦', relation: 1200, location: 'home', has_greetings: true },
          { char_id: 'marisa', name: '雾雨魔理沙', relation: 1200, location: 'home', has_greetings: true },
        ],
        sleep_together: { ok: true, char: 'reimu', chars: ['reimu', 'marisa'], multi: true, name: '博丽灵梦、雾雨魔理沙', reason: null },
      },
    })

    expect(s.companions).toHaveLength(2)
    expect(s.sleepTogether?.multi).toBe(true)

    s.leaveCompanion('reimu')
    expect(wsClient.send).toHaveBeenCalledWith({ type: 'game.companion_leave', payload: { char: 'reimu' } })

    s.uiMode = 'game'
    dispatch({
      type: 'minigame.start',
      requestId: 'req-qte',
      payload: { game_id: 'sleep_qte', options: { state: 'wary', time_limit_ms: 5500 } },
    })
    expect(s.overlay?.moduleId).toBe('minigame')
    expect(s.overlay?.input).toEqual({
      gameId: 'sleep_qte',
      options: { state: 'wary', time_limit_ms: 5500 },
    })
  })

  it('同时入寝收到 sleep.result{ok:false} 退回 Hub 并提示原因；{ok:true} 维持 game 与 autoAdvance', () => {
    const s = useGameStore()
    s.bindHandlers()
    s.uiMode = 'hub'
    s.sleepTogether = { ok: true, char: 'reimu', chars: ['reimu', 'marisa'], multi: true, name: '博丽灵梦、雾雨魔理沙', reason: null }

    s.doSleepTogether()
    expect(s.uiMode).toBe('game')
    expect(s.autoAdvance).toBe(true)

    dispatch({ type: 'sleep.result', payload: { ok: false, together: true, reason: '这里睡不着' } })
    expect(s.uiMode).toBe('hub')
    expect(s.toast).toContain('这里睡不着')

    s.sleepTogether = { ok: true, char: 'reimu', chars: ['reimu', 'marisa'], multi: true, name: '博丽灵梦、雾雨魔理沙', reason: null }
    s.doSleepTogether()
    s.autoAdvance = false
    dispatch({ type: 'sleep.result', payload: { ok: true, together: true } })
    expect(s.uiMode).toBe('game')
    expect(s.autoAdvance).toBe(true)
  })

  it('设置持久化与 syncSettings 下发 game.settings（TASK-013/025）', () => {
    const s = useGameStore()
    const settings = useSettingsStore()
    expect(settings.qteTimerEnabled).toBe(true)
    expect(settings.maxMorningEvents).toBe(2)

    settings.set('qteTimerEnabled', false)
    settings.set('maxMorningEvents', 3)
    s.syncSettings()
    expect(wsClient.send).toHaveBeenCalledWith({
      type: 'game.settings',
      payload: { max_morning_events: 3 },
    })
  })

  it('use.result 含 event 时关闭面板并切入叙事页等待事件收尾（TASK-027）', () => {
    const s = useGameStore()
    s.bindHandlers()
    s.uiMode = 'hub'
    s.panel = 'inventory'

    dispatch({
      type: 'use.result',
      payload: {
        ok: true,
        item: 'frag_cold_teacup',
        name: '记忆碎片·凉透的茶杯',
        changes: '展开记忆片段',
        event: 'custom:reimu_glimmer_frag_1',
      },
    })

    expect(s.panel).toBeNull()
    expect(s.uiMode).toBe('game')
    expect(s.pendingEvent?.name).toBe('custom:reimu_glimmer_frag_1')
  })

  it('hub.buttons 区分剧情与日常按钮并处理剧情提示框与休息一会（TASK-030）', () => {
    const s = useGameStore()
    s.bindHandlers()
    s.uiMode = 'hub'
    s.status = {
      day: 2,
      time_of_day: 'morning',
      location: 'hakurei_shrine',
      player: { hp: 50, max_hp: 100, mp: 50, max_mp: 50, stamina: 40, max_stamina: 100, money: 100, level: 1 },
      characters: {},
    }

    dispatch({
      type: 'hub.buttons',
      payload: {
        scene: { id: 'hakurei_shrine', name: '博丽神社', region_name: '博丽神社', desc: '', can_sleep: false, can_rest: true, background: 'shrine', shop: null, adjacent: [] },
        characters: [{ char_id: 'reimu', name: '博丽灵梦', relation: 750, location: 'hakurei_shrine', companion: false, invite_reason: null, story_badge: 'arc_story' }],
        buttons: [
          hubButton({ event: 'dialogue:reimu', label: '聊聊', order: 10, category: 'dialogue', no_time_cost: true }),
          hubButton({ event: 'story:reimu_glimmer_01', label: '异样的微光', order: 44, category: 'arc_story', arc_title: '神社的无名微光', no_time_cost: true }),
        ],
        story_alerts: [
          {
            event: 'story:reimu_glimmer_01',
            label: '异样的微光',
            category: 'arc_story',
            arc_title: '神社的无名微光',
            char: 'reimu',
            char_name: '博丽灵梦',
            scene: 'hakurei_shrine',
            scene_name: '博丽神社',
            here: true,
            available: true,
            reason: null,
            order: 44,
          },
        ],
        scene_actions: [],
        dates: [],
      },
    })

    s.selectHubChar('reimu')
    expect(s.hubCharStoryButtons.map((b) => b.event)).toEqual(['story:reimu_glimmer_01'])
    expect(s.hubCharRoutineButtons.map((b) => b.event)).toEqual(['dialogue:reimu'])
    expect(s.hubStoryAlerts).toHaveLength(1)

    s.doRest()
    expect(wsClient.send).toHaveBeenCalledWith({ type: 'game.rest' })

    dispatch({
      type: 'rest.result',
      payload: { ok: true, time_of_day: 'afternoon', hp_delta: 13, stamina_delta: 13 },
    })
    expect(s.toast).toContain('午后')
    expect(s.toast).toContain('生命 +13')

    // 夜晚休息在前端直接拦截
    s.status!.time_of_day = 'night'
    s.doRest()
    expect(s.toast).toContain('已入夜')
  })
})
