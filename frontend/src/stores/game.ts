/**
 * 游戏状态 store —— 前端唯一状态源（视图在客户端，状态在服务端 ADR-0003）
 * 消息处理对应后端 ws_gateway 的推送。
 */
import { defineStore } from 'pinia'
import { nextTick } from 'vue'
import { wsClient } from '../ws/client'
import { initAudioHandlers, playMusic, playSfx } from '../audio'
import { type BaseMode, type UiMode } from './uiMode'
import { useSettingsStore } from './settings'
import { STORY_CATEGORY_SET } from '../utils/themeColors'

export type { UiMode } from './uiMode'

const TIME_LABELS: Record<string, string> = {
  morning: '清晨',
  afternoon: '午后',
  evening: '黄昏',
  night: '夜晚',
  dawn: '黎明',
}

/**
 * 开发用端口覆盖：?wsPort=8767&assetPort=8768
 * 默认仍为 8765/8766；用于本机有旧进程占用端口时快速换端口测试。
 */
function endpointPort(name: string, fallback: number): number {
  if (typeof window === 'undefined') return fallback
  const raw = new URLSearchParams(window.location.search).get(name)
  const port = raw ? Number(raw) : NaN
  return Number.isInteger(port) && port > 0 && port < 65536 ? port : fallback
}

const WS_PORT = endpointPort('wsPort', 8765)

/** 静态资源基地址（后端 main.py 的静态服务，默认 127.0.0.1:8766） */
export const ASSET_BASE = `http://127.0.0.1:${endpointPort('assetPort', 8766)}`

export type UiTransitionAction = 'reset' | 'overlay-open' | 'overlay-close'
export type UiTransitionSource = 'user' | 'ws' | 'system' | 'component'

/** 覆盖层实例：独立 UI 模块（当前只有小游戏），不改变根界面 uiMode */
export interface OverlayInstance {
  /** 每次打开唯一；用于丢弃旧实例的迟到回调 */
  id: string
  /** 模块 id，对应 overlays/ 注册表 */
  moduleId: string
  /** 传给模块的初始化数据（必须可序列化） */
  input: Record<string, unknown>
  /** DSL 触发的 requestId；主菜单测试入口为 null */
  requestId: string | null
}

export type OverlayStatus = 'completed' | 'cancelled' | 'failed'

/** 一次 UI 状态转移（用于 200 条环形缓冲与问题取证） */
export interface UiTransition {
  time: string
  action: UiTransitionAction
  source: UiTransitionSource
  fromMode: UiMode
  toMode: UiMode
  overlay: { id: string; moduleId: string } | null
  reason?: string
  content: {
    texts: number
    choices: number
    hasInput: boolean
    background: string | null
    characters: number
    panel: string | null
    overlay: string | null
  }
}

/**
 * 视觉指令队列项。
 *
 * 后端把 ui.text 与立绘/背景/CG 指令按脚本顺序连续下发；前端文本是分段阅读的，
 * 若视觉指令立即执行，就会出现「最后一行还没读完，CG/立绘已经消失」。
 * seq = 指令到达时的文本行数；只有玩家确认到该进度后才应用。
 * destructive（hide_character / cg_off）还要求一次玩家推进，避免清掉正在阅读的画面。
 */
type PendingVisual =
  | { seq: number; kind: 'background'; name: string | null; destructive: false }
  | { seq: number; kind: 'character_show'; charId: string; expression: string; position: string; destructive: false }
  | { seq: number; kind: 'character_hide'; charId: string; destructive: true }
  | { seq: number; kind: 'cg'; name: string | null; destructive: boolean }

const UI_LOG_LIMIT = 200
const SESSION_STORAGE_KEY = 'etera.sessionId'
/** 覆盖层实例序号（模块级，不需要响应式） */
let overlaySeq = 0

function loadOrCreateSessionId(): string {
  const gen = () =>
    (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
      ? crypto.randomUUID().replace(/-/g, '')
      : `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`)
  try {
    if (typeof sessionStorage !== 'undefined') {
      const existing = sessionStorage.getItem(SESSION_STORAGE_KEY)
      if (existing && existing.trim()) return existing.trim()
      const created = gen()
      sessionStorage.setItem(SESSION_STORAGE_KEY, created)
      return created
    }
  } catch {
    // 禁用存储时退回内存生成
  }
  return gen()
}

function saveSessionId(id: string): void {
  try {
    if (typeof sessionStorage !== 'undefined' && id) {
      sessionStorage.setItem(SESSION_STORAGE_KEY, id)
    }
  } catch {
    // 忽略存储权限异常
  }
}

/** 调试开关：开发模式默认开；生产用 localStorage.setItem('etera.uiDebug','1') */
function uiDebugEnabled(): boolean {
  try {
    const env = (import.meta as unknown as { env?: { DEV?: boolean } }).env
    if (env?.DEV) return true
  } catch {
    // 非 Vite 环境（如纯 Node）忽略
  }
  try {
    return typeof localStorage !== 'undefined' && localStorage.getItem('etera.uiDebug') === '1'
  } catch {
    return false
  }
}

export interface TextLine {
  text: string
  color: string | null
  bold: boolean
}

export interface StatusData {
  day: number
  time_of_day: string
  location: string
  /** 中文地点名（后端 status.sync 映射） */
  location_name?: string
  player: {
    hp: number
    max_hp: number
    mp: number
    max_mp: number
    stamina: number
    max_stamina: number
    money: number
    level: number
  }
  characters: Record<string, { name: string; relation: number }>
}

export interface SaveMeta {
  version: string
  save_time: string
  day: number
  location: string
  /** 中文地点名（后端按 scenes.yaml 映射；旧存档可能没有） */
  location_name?: string
  description: string
  playtime: number
}

export interface SaveSlotInfo {
  slot_id: number
  exists: boolean
  metadata: SaveMeta | null
}

export interface Choice {
  requestId: string
  options: string[]
}

export interface CharacterView {
  charId: string
  expression: string
  position: string
}

/** Hub 角色卡片 */
export interface HubCharacter {
  char_id: string
  name: string
  relation: number
  location: string
  /** 是否就是当前同行者 */
  companion: boolean
  /** null = 可以邀请同行；字符串 = 不能邀请的原因（按钮置灰提示） */
  invite_reason: string | null
  /** 角色卡上的最高优先级可触发剧情类别（main_story / arc_story / daily_story） */
  story_badge?: string | null
}

/** Hub 行动按钮（由剧本注册：char/label/event/order + 可用性） */
export interface HubButton {
  char: string
  label: string
  event: string
  order: number
  available: boolean
  reason: string | null
  /** 消耗体力（0 = 不耗） */
  stamina_cost: number
  /** 每日次数上限（0 = 不限） */
  daily_limit: number
  /** 今天已用次数（无上限时为 null） */
  used_today: number | null
  /** 仅在指定地点出现（空数组 = 不限） */
  require_scene?: string[]
  /** 同行者声明式门槛 */
  require_companion?: boolean | string[] | null
  /** 非空 = 这是约会：值是从哪个地点发起（ADR-0013） */
  date_scene?: string
  /** 约会按钮：她是否就在你身边（前端加「同行」标记） */
  with_companion?: boolean
  /** Hub 语义类别（用于颜色体系与剧情/日常分组） */
  category?: string
  /** 所属中长篇名称（如果有） */
  arc_title?: string
  /** 是否跳过时段消耗 */
  no_time_cost?: boolean
}

/** Hub 顶部统一事件提示框条目（含本场景与跨场景可触发剧情） */
export interface HubStoryAlert {
  event: string
  label: string
  category: string
  arc_title?: string
  char: string
  char_name: string
  scene: string
  scene_name: string
  here: boolean
  available: boolean
  reason: string | null
  order: number
}

/** 本地点可发起的约会（主角行动栏的「约会」高亮按钮） */
export interface HubDate extends HubButton {
  /** 发起地点（= HubButton.date_scene） */
  date_scene: string
  scene: string
}

/** 同行者（Hub「同行者」横条） */
export interface CompanionInfo {
  char_id: string
  name: string
  relation: number
  location: string
  /** 有台词才能点出气泡 */
  has_greetings: boolean
}

/** 「与她同寝」可用性（后端按同行者 / 地点 / 恋爱档判定） */
export interface SleepTogetherState {
  ok: boolean
  char: string | null
  chars?: string[]
  multi?: boolean
  name?: string
  pair_state?: string
  pair_tolerance?: number
  reason: string | null
}

/** 同行者打招呼气泡（一条消息一个 seq，前端据此触发重新定位） */
export interface CompanionBubble {
  charId: string
  name: string
  text: string
  seq: number
}

/** 可达地点（移动目标） */
export interface SceneLink {
  id: string
  name: string
  desc: string
  can_sleep: boolean
  /** true = 同区域内；false = 需要跨区域 */
  same_region: boolean
  region_name: string
}

/** 场景（Hub 当前地点，两级：区域 → 地点） */
export interface HubScene {
  id: string
  name: string
  region_name: string
  desc: string
  can_sleep: boolean
  /** 是否允许在该地点【休息一会】（默认 true） */
  can_rest?: boolean
  /** 当前地点的背景 id（后端按 scenes.yaml 的 background 解析） */
  background: string | null
  /** 本地点的商店（没有则为 null） */
  shop: { id: string; name: string } | null
  adjacent: SceneLink[]
}

/** 背包物品 */
export interface InventoryItem {
  id: string
  name: string
  count: number
  gift_value: number
  desc: string
  /** 卖出单价（商店回收价） */
  sell_price: number
  /** 分类：item / equip / skill / key */
  category: string
  category_label: string
  /** 是否可作为礼物送出（重要纪念物为 false） */
  giftable?: boolean
  /** 是否可使用 */
  usable: boolean
  /** 使用时触发的剧本事件名 */
  use_event?: string
}

/** 商店商品 */
export interface ShopGood {
  id: string
  name: string
  price: number
  gift_value: number
  desc: string
  affordable: boolean
}

export interface PairRelationInfo {
  char_id: string
  name: string
  tolerance: number
  state: string
  state_label: string
}

/** 角色一览/详情数据（后端 characters.list） */
export interface CharacterInfo {
  char_id: string
  name: string
  title: string
  tags: string[]
  tag_labels?: string[]
  relation: number
  /** 关系阶段：explicit=true 表示由突破事件设定，否则按好感度自动推算 */
  relation_stage: { label: string; key: string; explicit: boolean; auto_label: string }
  /** 与其他角色的容忍度/关系状态（TASK-013） */
  pair_relations?: PairRelationInfo[]
  location: string
  location_name?: string
  stats: Record<string, number>
  flags: Record<string, unknown>
  /** 自定义能力（剧本 data.define_stat 注册） */
  extra: Record<string, unknown>
  extra_labels: Record<string, string>
  /** 互动历史，最近的在前 */
  history: { day: number; title: string; changes: string }[]
}

/** 角色一览排序方式 */
export type CharSort = 'relation' | 'name' | 'stage' | 'location'

export interface InputRequest {
  requestId: string
  prompt: string
  default: string
  maxLength: number
}

interface GameState {
  uiMode: UiMode
  /** 覆盖层实例（P3 Overlay Host）：独立 UI 模块，覆盖在根界面上，不改 uiMode */
  overlay: OverlayInstance | null
  /** UI 状态转移环形缓冲（最近 200 条；window.__eteraUiLog 可导出） */
  uiTransitions: UiTransition[]
  /** 根界面代际：根切换 +1，用于丢弃过期的异步结果 */
  uiEpoch: number
  /** 读档请求发起时的代际（null = 没有待处理读档） */
  pendingLoadEpoch: number | null
  /** 当前等待结束信号的剧本事件；用于丢弃旧事件的迟到 event.done */
  pendingEvent: { name: string; epoch: number } | null
  wsUrl: string
  sessionId: string
  connected: boolean
  /** 曾经连上后断开（后端崩溃/重启）——显示恢复遮罩，而不是停在旧画面 */
  connectionLost: boolean
  textFlow: TextLine[]
  /** 已确认的文本行数（TextFlow 上报；用于视觉指令排队） */
  textAck: number
  /** 尚未到执行时机的视觉指令 */
  pendingVisuals: PendingVisual[]
  choice: Choice | null
  input: InputRequest | null
  background: string | null
  characters: Map<string, CharacterView>
  awaitingChoice: boolean
  status: StatusData | null
  saves: SaveSlotInfo[]
  toast: string | null
  /** 文本区是否空闲（无打印、无待确认段落）——选项/输入框只在空闲时出现 */
  textIdle: boolean
  /** 文本推进信号（GameScreen 点击委托递增，TextFlow 监听推进段落） */
  textAdvanceTick: number
  /** 自动播放模式：选择选项/提交输入/小游戏结束后，新对话自动连续显示（直到下一交互点） */
  autoAdvance: boolean
  /** 读档重放中：TextFlow 直接把快照全文显示，不走逐字打印 */
  restoring: boolean
  /** Hub：角色卡片 */
  hubCharacters: HubCharacter[]
  /** Hub：剧本注册的行动按钮 */
  hubButtons: HubButton[]
  /** Hub：当前地点的独立行动按钮（不绑定角色） */
  hubSceneActions: HubButton[]
  /** Hub：当前选中的角色（null = 未选） */
  hubSelectedChar: string | null
  /** 当前事件是否已播完（用于提示"可以返回了"） */
  eventFinished: boolean
  /**
   * 悬浮系统面板：覆盖在当前界面之上，不切换 uiMode。
   * 用 uiMode 切换会把整个页面替换掉（SaveScreen 渲染在 GameScreen 内），
   * 离开叙事页后就只剩空壳 —— 表现为"点保存后跳到一个只有 —— 的页面"。
   */
  panel: 'save' | 'load' | 'settings' | 'characters' | 'shop' | 'gift' | 'inventory' | null
  /** 角色一览数据 */
  charactersList: CharacterInfo[]
  /** 角色一览排序方式 */
  charSort: CharSort
  /** 正在查看详情的角色 ID（null = 未打开详情） */
  detailChar: string | null
  /** Hub 当前场景 */
  hubScene: HubScene | null
  /** 当前商店信息（null = 没有商店） */
  shopInfo: { id: string; name: string } | null
  /** 商店商品 */
  shopGoods: ShopGood[]
  /** 送礼目标角色（null = 未打开送礼面板） */
  giftChar: string | null
  /** 背包（送礼面板用） */
  inventory: InventoryItem[]
  /** 商店面板页签：买入 / 卖出 */
  shopTab: 'buy' | 'sell'
  /** 全屏 CG（null = 普通叙事画面） */
  cgImage: string | null
  /** 背包分类筛选 */
  invCategory: 'all' | 'item' | 'equip' | 'skill' | 'key'
  /** 主同行者（null = 独自行动，向后兼容旧读取） */
  companion: CompanionInfo | null
  /** 全部同行者列表（TASK-013 多同行者） */
  companions: CompanionInfo[]
  /** 本地点可发起的约会（主角行动栏高亮显示） */
  hubDates: HubDate[]
  /** Hub 顶部统一剧情提示框（含其他地点的可触发主线/中篇/日常剧情） */
  hubStoryAlerts: HubStoryAlert[]
  /** 「与她同寝」可用性 */
  sleepTogether: SleepTogetherState | null
  /** 同行者打招呼气泡（点击头像后后端随机给一句） */
  companionBubble: CompanionBubble | null
}

const DEFAULT_WS = `ws://127.0.0.1:${WS_PORT}`

export const useGameStore = defineStore('game', {
  state: (): GameState => ({
    uiMode: 'main_menu',
    overlay: null,
    uiTransitions: [],
    uiEpoch: 0,
    pendingLoadEpoch: null,
    pendingEvent: null,
    wsUrl: DEFAULT_WS,
    sessionId: loadOrCreateSessionId(),
    connected: false,
    connectionLost: false,
    textFlow: [],
    textAck: 0,
    pendingVisuals: [],
    choice: null,
    input: null,
    background: null,
    characters: new Map(),
    awaitingChoice: false,
    status: null,
    saves: [],
    toast: null,
    textIdle: true,
    textAdvanceTick: 0,
    autoAdvance: false,
    restoring: false,
    hubCharacters: [],
    hubButtons: [],
    hubSceneActions: [],
    hubSelectedChar: null,
    eventFinished: false,
    panel: null,
    charactersList: [],
    charSort: 'relation',
    detailChar: null,
    hubScene: null,
    shopInfo: null,
    shopGoods: [],
    giftChar: null,
    inventory: [],
    shopTab: 'buy',
    cgImage: null,
    invCategory: 'all',
    companion: null,
    companions: [],
    hubDates: [],
    hubStoryAlerts: [],
    sleepTogether: null,
    companionBubble: null,
  }),

  getters: {
    /**
     * 存读档是否可用 —— 只在脚本空闲时允许。
     *
     * 原因：存档只序列化后端 GameContext，对话文本/立绘/选项都在前端，
     * 中途存档会存出"数据在前、画面在半截"的不一致档。所以要求
     * 无选项/输入/小游戏等待，且文本已播完（textIdle）才能存读档。
     */
    /**
     * Hub 中当前选中角色的行动按钮（按 order 排序）。
     * 约会按钮（date_scene 非空）不在这里显示 —— 它们统一走主角行动栏的
     * 「约会」高亮按钮（hubDates），避免同一件事出现两个入口。
     */
    hubCharButtons(state): HubButton[] {
      if (!state.hubSelectedChar) return []
      return state.hubButtons
        .filter((b) => b.char === state.hubSelectedChar && !b.date_scene)
        .sort((a, b) => a.order - b.order)
    },

    /** 选中角色的剧情入口（主线 / 中长篇 / 一次性日常剧情） */
    hubCharStoryButtons(state): HubButton[] {
      if (!state.hubSelectedChar) return []
      return state.hubButtons
        .filter(
          (b) => b.char === state.hubSelectedChar
            && !b.date_scene
            && STORY_CATEGORY_SET.has(b.category ?? ''),
        )
        .sort((a, b) => a.order - b.order)
    },

    /** 选中角色的日常互动入口（聊聊 / 修行等） */
    hubCharRoutineButtons(state): HubButton[] {
      if (!state.hubSelectedChar) return []
      return state.hubButtons
        .filter(
          (b) => b.char === state.hubSelectedChar
            && !b.date_scene
            && !STORY_CATEGORY_SET.has(b.category ?? ''),
        )
        .sort((a, b) => a.order - b.order)
    },

    /** 当前选中角色的完整信息（邀请同行的可用性） */
    selectedHubChar(state): HubCharacter | null {
      if (!state.hubSelectedChar) return null
      return state.hubCharacters.find((c) => c.char_id === state.hubSelectedChar) ?? null
    },

    /** 按当前排序方式排好的角色列表 */
    sortedCharacters(state): CharacterInfo[] {
      const list = [...state.charactersList]
      const byName = (a: CharacterInfo, b: CharacterInfo) => a.name.localeCompare(b.name, 'zh')
      switch (state.charSort) {
        case 'name':
          return list.sort(byName)
        case 'stage':
          // 关系阶段高→低，同阶段按好感
          return list.sort((a, b) => b.relation - a.relation)
        case 'location':
          return list.sort(
            (a, b) =>
              (a.location_name || a.location).localeCompare(b.location_name || b.location, 'zh')
              || byName(a, b),
          )
        case 'relation':
        default:
          return list.sort((a, b) => b.relation - a.relation)
      }
    },

    /** 当前查看详情的角色数据 */
    detailCharacter(state): CharacterInfo | null {
      if (!state.detailChar) return null
      return state.charactersList.find((c) => c.char_id === state.detailChar) ?? null
    },

    /** 按分类筛选后的背包（背包面板用） */
    filteredInventory(state): InventoryItem[] {
      if (state.invCategory === 'all') return state.inventory
      return state.inventory.filter((it) => it.category === state.invCategory)
    },

    canPersist(state): boolean {
      return state.choice === null
        && state.input === null
        && state.overlay === null
        && state.textIdle
    },
  },

  actions: {
    /**
     * 建立 WS 连接并注册协议处理器。
     *
     * 幂等：HMR 或组件重复挂载会多次调用本方法。若不清理，每次都会注册一批
     * 新闭包 → handler 累积 → 同一条消息被处理多次（文本重复、选项错乱）。
     * 因此：先清空旧 handler 再重绑；连接已存在则直接复用（避免重连导致
     * 后端新建引擎、游戏状态被重置）。
     */
    connect(): void {
      wsClient.clearHandlers()
      this.bindHandlers()

      if (typeof window !== 'undefined' && typeof wsClient.setAutoReconnect === 'function') {
        wsClient.setAutoReconnect(true)
      }

      if (wsClient.isConnected) {
        this.connected = true
        this.connectionLost = false
        wsClient.send({ type: 'session.hello', payload: { session_id: this.sessionId } })
        this.syncSettings()
        wsClient.send({ type: 'game.list_saves' })
        return
      }

      wsClient.connect(this.wsUrl).then(() => {
        this.connected = true
        this.connectionLost = false
        wsClient.send({ type: 'session.hello', payload: { session_id: this.sessionId } })
        this.syncSettings()
        // 拉取存档列表（主菜单"继续游戏"可用性判断）
        wsClient.send({ type: 'game.list_saves' })
        // 若停留在主菜单，启动主菜单 BGM（浏览器未解锁时会自动挂起至首次点击）
        if (this.uiMode === 'main_menu') {
          playMusic('main_menu', 0.65, true)
        }
      }).catch((e) => {
        console.error('[store] 连接失败', e)
        this.connected = false
      })
    },

    /** 注册全部 WS 消息处理器（与连接解耦，便于幂等重绑） */
    bindHandlers(): void {
      // 音频处理器必须在 clearHandlers() 之后重新注册，否则开局/HMR 后 audio.* 全部丢失
      initAudioHandlers()
      wsClient.on('ui.text', (m) => {
        const p = (m.payload ?? {}) as { text?: string; color?: string | null; bold?: boolean }
        this.textFlow.push({
          text: p.text ?? '',
          color: p.color ?? null,
          bold: !!p.bold,
        })
        this.scrollToBottom()
      })
      wsClient.on('ui.clear', () => {
        for (const v of this.pendingVisuals) {
          if (v.kind === 'character_hide') this.characters.delete(v.charId)
        }
        this.textFlow = []
        this.resetPresentation()
      })
      wsClient.on('ui.ask_choice', (m) => {
        const p = (m.payload ?? {}) as { options?: unknown[] }
        this.choice = {
          requestId: m.requestId ?? '',
          options: (p.options ?? []).map(String),
        }
        this.awaitingChoice = true
        this.autoAdvance = false // 进入交互等待
      })
      wsClient.on('ui.ask_input', (m) => {
        const p = (m.payload ?? {}) as { prompt?: string; default?: string; max_length?: number }
        this.input = {
          requestId: m.requestId ?? '',
          prompt: p.prompt ?? '',
          default: p.default ?? '',
          maxLength: p.max_length ?? 100,
        }
        this.autoAdvance = false
      })
      wsClient.on('ui.background_set', (m) => {
        const p = (m.payload ?? {}) as { name?: string }
        this.queueVisual({
          seq: this.textFlow.length,
          kind: 'background',
          name: p.name ?? null,
          destructive: false,
        })
      })
      wsClient.on('ui.character_show', (m) => {
        const p = (m.payload ?? {}) as { char_id?: string; expression?: string; position?: string }
        if (!p.char_id) return
        this.queueVisual({
          seq: this.textFlow.length,
          kind: 'character_show',
          charId: p.char_id,
          expression: p.expression ?? 'normal',
          position: p.position ?? 'center',
          destructive: false,
        })
      })
      wsClient.on('ui.character_hide', (m) => {
        const p = (m.payload ?? {}) as { char_id?: string }
        if (!p.char_id) return
        this.queueVisual({
          seq: this.textFlow.length,
          kind: 'character_hide',
          charId: p.char_id,
          destructive: true,
        })
      })
      wsClient.on('__connection_closed', () => {
        this.connected = false
        this.connectionLost = true
      })
      wsClient.on('__reconnected', () => {
        this.connected = true
        this.connectionLost = false
        wsClient.send({ type: 'session.hello', payload: { session_id: this.sessionId } })
        this.syncSettings()
        wsClient.send({ type: 'game.list_saves' })
      })
      wsClient.on('session.ready', (m) => {
        const p = (m.payload ?? {}) as {
          session_id?: string
          resumed?: boolean
          mode?: BaseMode
          dialogue?: unknown[]
          pending_prompt?: { type?: string; requestId?: string; payload?: Record<string, unknown> } | null
          active_event?: string
          event_finished?: boolean
        }
        if (p.session_id) {
          this.sessionId = p.session_id
          saveSessionId(p.session_id)
        }
        this.syncSettings()
        if (!p.resumed) {
          if (this.uiMode !== 'main_menu') {
            this.backToMenu()
            this.showToast('服务器已重启，未能恢复会话，请读档继续')
          }
          return
        }
        this.connected = true
        this.connectionLost = false
        this.panel = null
        this.detailChar = null
        this.clearOverlay('ws', 'session-resume')

        if (p.mode === 'game') {
          this.resetMode('game', 'ws', 'session-resume')
          this.choice = null
          this.input = null
          this.eventFinished = Boolean(p.event_finished)
          const dialogue = Array.isArray(p.dialogue) ? p.dialogue : []
          this.restoreDialogue(dialogue)
          if (p.active_event && !this.eventFinished) {
            this.pendingEvent = { name: p.active_event, epoch: this.uiEpoch }
          }
          const prompt = p.pending_prompt
          if (prompt && prompt.type === 'ui.ask_choice') {
            const pp = prompt.payload ?? {}
            this.choice = {
              requestId: prompt.requestId ?? '',
              options: (Array.isArray(pp.options) ? pp.options : []).map(String),
            }
            this.awaitingChoice = true
            this.autoAdvance = false
          } else if (prompt && prompt.type === 'ui.ask_input') {
            const pp = prompt.payload ?? {}
            this.input = {
              requestId: prompt.requestId ?? '',
              prompt: String(pp.prompt ?? ''),
              default: String(pp.default ?? ''),
              maxLength: Number(pp.max_length ?? 100),
            }
            this.autoAdvance = false
          } else if (prompt && prompt.type === 'minigame.start') {
            const pp = prompt.payload ?? {}
            const gameId = String(pp.game_id ?? '')
            this.openOverlay(
              'minigame',
              { gameId, options: pp.options ?? {} },
              prompt.requestId ?? null,
              'ws',
              'session-resume-minigame',
            )
            this.autoAdvance = false
            if (gameId === 'slime_battle') playMusic('battle', 0.7, true)
          } else if (this.eventFinished && !this.textFlow.length) {
            this.enterHub('ws', 'session-resume-empty')
          }
        } else if (p.mode === 'hub') {
          this.resetMode('hub', 'ws', 'session-resume')
        }
        this.showToast('已恢复上次进度')
      })
      wsClient.on('status.sync', (m) => {
        this.status = (m.payload ?? {}) as unknown as StatusData
      })
      wsClient.on('saves.list', (m) => {
        this.saves = ((m.payload ?? {}).slots ?? []) as unknown as SaveSlotInfo[]
      })
      wsClient.on('save.result', (m) => {
        const p = (m.payload ?? {}) as { ok?: boolean; slot_id?: number; reason?: string | null }
        this.showToast(p.ok ? `已保存到槽位 ${p.slot_id}` : (p.reason ?? '保存失败'))
      })
      wsClient.on('load.result', (m) => {
        const p = (m.payload ?? {}) as {
          ok?: boolean
          reason?: string | null
          dialogue?: unknown[]
        }
        // 读档是异步的：期间若已回到主菜单/换了界面，结果必须丢弃
        const stale = this.pendingLoadEpoch === null || this.pendingLoadEpoch !== this.uiEpoch
        this.pendingLoadEpoch = null
        if (stale) {
          this.logIgnored('load.result', p.reason ?? undefined)
          return
        }
        if (p.ok) {
          this.showToast('读档成功')
          // 读档结束 = 面板使命完成，不能让它盖在新界面上
          this.panel = null
          this.detailChar = null
          const dialogue = Array.isArray(p.dialogue) ? p.dialogue : []
          if (dialogue.length > 0) {
            // 存档在叙事界面：重放当时那屏对话
            this.restoreDialogue(dialogue)
            this.resetMode('game', 'ws', 'load-dialogue')
          } else {
            // 存档在 Hub（没有对话）：直接回 Hub，别停在空的 —— 页面
            this.enterHub('ws', 'load-empty')
          }
        } else {
          this.showToast(p.reason ?? '读档失败')
        }
      })
      // 背包
      wsClient.on('inventory.data', (m) => {
        const p = (m.payload ?? {}) as { items?: InventoryItem[] }
        this.inventory = p.items ?? []
      })

      // 商店商品
      wsClient.on('shop.data', (m) => {
        const p = (m.payload ?? {}) as {
          ok?: boolean
          reason?: string
          shop?: { id: string; name: string }
          goods?: ShopGood[]
        }
        if (!p.ok) {
          this.showToast(p.reason ?? '这里没有商店')
          this.panel = null
          return
        }
        this.shopInfo = p.shop ?? null
        this.shopGoods = p.goods ?? []
      })

      // 卖出结果
      wsClient.on('sell.result', (m) => {
        const p = (m.payload ?? {}) as {
          ok?: boolean; item?: string; name?: string; income?: number; reason?: string
        }
        if (p.ok) {
          this.showToast(`卖出 ${p.name ?? p.item}（+${p.income} 文）`)
          this.refreshInventory()
          // 钱变了 → 重新拉一次商品，让「买入」按钮的可买状态立即更新
          if (this.panel === 'shop') wsClient.send({ type: 'game.shop' })
        } else {
          this.showToast(p.reason ?? '卖不出去')
        }
      })

      // 购买结果
      wsClient.on('buy.result', (m) => {
        const p = (m.payload ?? {}) as {
          ok?: boolean; item?: string; name?: string; count?: number; cost?: number; reason?: string
        }
        if (p.ok) {
          this.showToast(`买了 ${p.name ?? p.item} ×${p.count}（-${p.cost} 文）`)
          wsClient.send({ type: 'game.shop' })   // 刷新价格可买状态
        } else {
          this.showToast(p.reason ?? '购买失败')
        }
      })

      // 送礼结果
      wsClient.on('gift.result', (m) => {
        const p = (m.payload ?? {}) as {
          ok?: boolean; item?: string; name?: string; gain?: number; relation?: number
          liked?: boolean; reason?: string
        }
        if (p.ok) {
          const liked = p.liked ? "（对方很喜欢！）" : ""
          this.showToast(`送出 ${p.name ?? p.item}，好感 +${p.gain}${liked}（现在 ${p.relation}）`)
          this.panel = null
          this.giftChar = null
        } else {
          this.showToast(p.reason ?? '送礼失败')
        }
      })

      // 移动结果
      wsClient.on('move.result', (m) => {
        const p = (m.payload ?? {}) as { ok?: boolean; reason?: string | null; name?: string; scene?: string }
        if (p.ok) {
          this.showToast(`来到 ${p.name ?? ''}`)
          this.hubSelectedChar = null
          playSfx(p.scene === 'home' ? 'door' : 'step', 0.55)
        } else {
          this.showToast(p.reason ?? '无法移动')
        }
      })

      // 睡觉结果
      wsClient.on('sleep.result', (m) => {
        const p = (m.payload ?? {}) as { ok?: boolean; together?: boolean; reason?: string | null }
        if (p.ok) {
          // 同时入寝在发包时已先行切到 game 等 QTE；仅补充 autoAdvance 与提示
          if (this.uiMode === 'game' && p.together && this.pendingEvent?.name === 'day_advance') {
            this.autoAdvance = true
            this.showToast('睡了一觉，恢复了部分生命与体力')
            return
          }
          // 睡觉只从 Hub 发起；若结果迟到而玩家已回主菜单，不能把界面拽进空游戏页
          if (this.uiMode !== 'hub') {
            this.logIgnored('sleep.result')
            return
          }
          this.showToast('睡了一觉，恢复了部分生命与体力')
          this.hubSelectedChar = null
          // 新的一天可能有早晨事件（会弹对话/选项）—— 必须切到叙事界面，
          // 否则 Hub 不渲染 ChoiceMenu，选项"消失"而脚本一直挂着。
          this.textFlow = []
          this.resetPresentation()
          this.choice = null
          this.input = null
          this.characters.clear()
          this.eventFinished = false
          this.autoAdvance = true
          this.resetMode('game', 'ws', 'sleep')
          // 睡觉后的 on_day_begin 结束信号沿用 day_advance
          this.pendingEvent = { name: 'day_advance', epoch: this.uiEpoch }
        } else {
          if (p.together && this.uiMode === 'game') {
            this.enterHub('ws', 'sleep-together-failed')
          }
          this.showToast(p.reason ?? '睡不着')
        }
      })

      // 休息结果（跳过当前时段，向上取整恢复 13% 最大生命与体力）
      wsClient.on('rest.result', (m) => {
        const p = (m.payload ?? {}) as {
          ok?: boolean
          time_of_day?: string
          hp_delta?: number
          stamina_delta?: number
          reason?: string | null
        }
        if (p.ok) {
          const tod = TIME_LABELS[p.time_of_day ?? ''] ?? (p.time_of_day ?? '')
          const hp = p.hp_delta ?? 0
          const st = p.stamina_delta ?? 0
          this.showToast(`休息了一会儿（已到${tod}）：生命 +${hp}，体力 +${st}`)
        } else {
          this.showToast(p.reason ?? '现在没法休息')
        }
      })

      // 推进一天的结果
      wsClient.on('day.result', (m) => {
        const p = (m.payload ?? {}) as { ok?: boolean; reason?: string | null }
        if (!p.ok) this.showToast(p.reason ?? '推进失败')
      })
      // 手动触发事件的结果（Hub 行动 / 工具条「自检」等）
      wsClient.on('event.result', (m) => {
        const p = (m.payload ?? {}) as { ok?: boolean; reason?: string | null; event?: string }
        if (p.ok) return
        this.showToast(p.reason ?? '触发失败')
        // Hub 行动被后端拒绝时，chooseHubButton 已切到 game 并清空内容；
        // 若不回收，就会永久停在没有文字/选项的空壳上。
        if (this.uiMode === 'game'
            && this.textFlow.length === 0
            && !this.choice
            && !this.input
            && !this.overlay) {
          this.enterHub('ws', 'event-rejected')
        }
      })
      // 同行者结果（邀请 / 结束同行 / 打招呼失败）
      wsClient.on('companion.result', (m) => {
        const p = (m.payload ?? {}) as {
          ok?: boolean
          action?: 'invite' | 'leave' | 'greet'
          name?: string
          reason?: string | null
          companion?: CompanionInfo | null
          companions?: CompanionInfo[]
        }
        if (p.ok) {
          if (p.action === 'invite') this.showToast(`${p.name ?? '她'}跟你一起走了`)
          else if (p.action === 'leave') this.showToast(p.name ? `${p.name}回去了` : '她回去了')
          this.companions = Array.isArray(p.companions)
            ? p.companions
            : (p.companion ? [p.companion] : [])
          this.companion = p.companion ?? this.companions[0] ?? null
          // 按钮可用性可能变了（同行者影响 Hub 数据），重新拉一次
          wsClient.send({ type: 'game.hub' })
        } else {
          this.showToast(p.reason ?? '操作失败')
        }
      })

      // 同行者打招呼：气泡里说一句（同名消息带新 seq，前端据此重新定位气泡）
      wsClient.on('companion.say', (m) => {
        const p = (m.payload ?? {}) as { char?: string; name?: string; text?: string }
        if (!p.text) return
        this.companionBubble = {
          charId: p.char ?? '',
          name: p.name ?? '',
          text: p.text,
          seq: (this.companionBubble?.seq ?? 0) + 1,
        }
      })

      // 角色一览/详情数据
      wsClient.on('characters.list', (m) => {
        const p = (m.payload ?? {}) as { characters?: CharacterInfo[] }
        this.charactersList = p.characters ?? []
      })

      // 删除存档回执
      wsClient.on('delete.result', (m) => {
        const p = (m.payload ?? {}) as { ok?: boolean; slot_id?: number }
        if (p.ok) {
          this.showToast('存档已删除')
        } else {
          this.showToast('删除存档失败')
        }
      })

      // Hub 数据：角色卡片 + 剧本注册的行动按钮
      wsClient.on('hub.buttons', (m) => {
        const p = (m.payload ?? {}) as {
          scene?: HubScene
          characters?: HubCharacter[]
          buttons?: HubButton[]
          scene_actions?: HubButton[]
          dates?: HubDate[]
          story_alerts?: HubStoryAlert[]
          companion?: CompanionInfo | null
          companions?: CompanionInfo[]
          sleep_together?: SleepTogetherState | null
        }
        this.hubScene = p.scene ?? null
        this.hubCharacters = p.characters ?? []
        this.hubButtons = p.buttons ?? []
        this.hubSceneActions = p.scene_actions ?? []
        this.hubDates = p.dates ?? []
        this.hubStoryAlerts = p.story_alerts ?? []
        this.companions = Array.isArray(p.companions)
          ? p.companions
          : (p.companion ? [p.companion] : [])
        this.companion = p.companion ?? this.companions[0] ?? null
        this.sleepTogether = p.sleep_together ?? null
        // Hub 也显示地点背景：进入/移动后立即同步（移动时后端还会先推 ui.background_set）
        if (this.uiMode === 'hub' && p.scene?.background) {
          this.background = p.scene.background
        }
        // 选中角色若已不在列表里则清空
        if (this.hubSelectedChar
            && !this.hubCharacters.some((c) => c.char_id === this.hubSelectedChar)) {
          this.hubSelectedChar = null
        }
      })

      // 剧本播完：只标记状态，不自动切界面。
      // 由玩家点击（点击委托 → TextFlow.onAdvance）确认后回 Hub。
      wsClient.on('event.done', (m) => {
        // 只处理当前叙事界面的结束信号。玩家已回主菜单/Hub 后又收到迟到的
        // event.done（abort 后脚本 finally 仍会发），不能再改界面。
        if (this.uiMode !== 'game') {
          this.logIgnored('event.done')
          return
        }
        // 只接受“当前在等”的那个事件：旧事件的 done 不能结束新事件。
        const p = (m.payload ?? {}) as { event?: string }
        const name = p.event ?? ''
        const pending = this.pendingEvent
        if (!pending
            || pending.epoch !== this.uiEpoch
            || (name && pending.name !== name)) {
          this.logIgnored(
            'event.done',
            `${name || '?'} (waiting ${pending?.name ?? 'none'})`,
          )
          return
        }
        this.pendingEvent = null
        this.eventFinished = true
        // 本段没有产生任何对话（例如睡觉后当天没有日常事件）→ 不必停在空界面
        if (!this.textFlow.length) {
          this.enterHub('ws', 'event-done-empty')
        }
      })

      // 全屏 CG 特写（DSL ui.cg / ui.cg_off）
      wsClient.on('ui.cg', (m) => {
        const p = (m.payload ?? {}) as { name?: string | null }
        const name = p.name ?? null
        this.queueVisual({
          seq: this.textFlow.length,
          kind: 'cg',
          name,
          destructive: name === null,
        })
      })

      // 使用物品结果
      wsClient.on('use.result', (m) => {
        const p = (m.payload ?? {}) as {
          ok?: boolean; name?: string; changes?: string; reason?: string; event?: string
        }
        if (p.ok) {
          if (p.event) {
            this.panel = null
            this.detailChar = null
            this.giftChar = null
            this.textFlow = []
            this.resetPresentation()
            this.choice = null
            this.input = null
            this.characters.clear()
            this.eventFinished = false
            this.autoAdvance = true
            this.resetMode('game', 'ws', 'use-item-event')
            this.pendingEvent = { name: p.event, epoch: this.uiEpoch }
            this.refreshInventory()
            return
          }
          this.showToast(`用了 ${p.name}：${p.changes}`)
          this.refreshInventory()
        } else {
          this.showToast(p.reason ?? '用不了')
        }
      })

      // 小游戏触发（DSL minigame.start）：打开覆盖层，根界面保持不动
      wsClient.on('minigame.start', (m) => {
        // 只允许从叙事界面进入；迟到的启动消息不能把主菜单顶掉
        if (this.uiMode !== 'game' || this.overlay) {
          this.logIgnored('minigame.start')
          return
        }
        const p = (m.payload ?? {}) as { game_id?: string; options?: Record<string, unknown> }
        const gameId = p.game_id ?? ''
        this.openOverlay(
          'minigame',
          { gameId, options: p.options ?? {} },
          m.requestId ?? null,
          'ws',
          'minigame-start',
        )
        this.autoAdvance = false
        if (gameId === 'slime_battle') playMusic('battle', 0.7, true)
      })
    },

    /**
     * 读档重放：用存档里的对话快照还原画面（文本/背景/立绘）。
     *
     * 存档只序列化服务端 GameContext，画面本在前端；不重放就会出现
     * "数据回来了、文本区只剩 ——"的空屏。重放期间置 restoring=true，
     * TextFlow 会把快照全文直接铺满，不再逐字重播一遍。
     */
    restoreDialogue(entries: unknown[]): void {
      this.restoring = true
      this.choice = null
      this.input = null
      this.textFlow = []
      this.resetPresentation()
      this.background = null
      this.cgImage = null
      this.characters.clear()

      for (const raw of entries) {
        const e = raw as { type?: string; payload?: Record<string, unknown> }
        const p = e?.payload ?? {}
        switch (e?.type) {
          case 'ui.clear':
            this.textFlow = []
            this.resetPresentation()
            this.background = null
            this.cgImage = null
            this.characters.clear()
            break
          case 'ui.text':
            this.textFlow.push({
              text: String(p.text ?? ''),
              color: (p.color as string | null | undefined) ?? null,
              bold: Boolean(p.bold),
            })
            break
          case 'ui.background_set':
            this.background = String(p.name ?? '')
            break
          case 'ui.cg':
            this.cgImage = (p.name as string | null | undefined) ?? null
            break
          case 'ui.character_show':
            this.characters.set(String(p.char_id ?? ''), {
              charId: String(p.char_id ?? ''),
              expression: String(p.expression ?? 'normal'),
              position: String(p.position ?? 'center'),
            })
            break
          case 'ui.character_hide':
            this.characters.delete(String(p.char_id ?? ''))
            break
          default:
            break
        }
      }

      // 放开 restoring：TextFlow 在 watch 里已按快照全文渲染
      nextTick(() => {
        this.restoring = false
      })
    },

    showToast(message: string): void {
      this.toast = message
      setTimeout(() => {
        this.toast = null
      }, 2200)
    },

    /** 写入一条 UI 转移日志（根切换与覆盖层共用） */
    recordTransition(entry: UiTransition): void {
      this.uiTransitions.push(entry)
      if (this.uiTransitions.length > UI_LOG_LIMIT) {
        this.uiTransitions.splice(0, this.uiTransitions.length - UI_LOG_LIMIT)
      }
      if (typeof window !== 'undefined') {
        ;(window as unknown as Record<string, unknown>).__eteraUiLog = this.uiTransitions
      }
      if (uiDebugEnabled()) console.debug('[ui.transition]', entry)
    },

    /** 当前内容的摘要（用于日志取证） */
    contentSnapshot(): UiTransition['content'] {
      return {
        texts: this.textFlow.length,
        choices: this.choice?.options.length ?? 0,
        hasInput: this.input !== null,
        background: this.background,
        characters: this.characters.size,
        panel: this.panel,
        overlay: this.overlay?.moduleId ?? null,
      }
    },

    /** 根界面切换：作废待处理读档/事件，代际 +1 */
    transitionTo(
      mode: BaseMode,
      source: UiTransitionSource,
      reason?: string,
    ): void {
      const fromMode = this.uiMode
      this.uiMode = mode
      this.recordTransition({
        time: new Date().toISOString(),
        action: 'reset',
        source,
        fromMode,
        toMode: mode,
        overlay: this.overlay
          ? { id: this.overlay.id, moduleId: this.overlay.moduleId }
          : null,
        reason,
        content: this.contentSnapshot(),
      })
    },

    /** 记录被丢弃的迟到消息（默认只在调试模式打印） */
    logIgnored(kind: string, detail?: string): void {
      if (uiDebugEnabled()) console.debug('[ui] ignored stale message:', kind, detail ?? '')
    },

    /** 真正修改画面状态（由视觉队列在正确时机调用） */
    applyVisual(v: PendingVisual): void {
      switch (v.kind) {
        case 'background':
          this.background = v.name
          break
        case 'character_show':
          this.characters.set(v.charId, {
            charId: v.charId,
            expression: v.expression,
            position: v.position,
          })
          break
        case 'character_hide':
          this.characters.delete(v.charId)
          break
        case 'cg':
          this.cgImage = v.name
          break
      }
    },

    /**
     * 尝试执行队首视觉指令。
     * - seq <= textAck：玩家已确认到该文本进度
     * - destructive（hide/cg_off）还要求一次玩家推进，避免清掉正在读的画面
     */
    flushVisuals(forceDestructive = false): void {
      while (this.pendingVisuals.length > 0) {
        const v = this.pendingVisuals[0]
        if (v.seq > this.textAck) break
        if (v.destructive && this.textFlow.length > 0 && !forceDestructive) break
        this.pendingVisuals.shift()
        this.applyVisual(v)
      }
    },

    /** 接收一条视觉指令：先入队，再按当前文本进度尝试执行 */
    queueVisual(v: PendingVisual): void {
      this.pendingVisuals.push(v)
      this.flushVisuals()
    },

    /** TextFlow 上报“已确认到第 n 行”（显示完成但尚未点击的行不计入） */
    setTextAck(n: number): void {
      this.textAck = Math.max(0, n)
      this.flushVisuals()
    },

    /** 玩家点击确认文本：允许执行 hide/cg_off 等清理型视觉指令 */
    userAdvance(confirmed: number): void {
      this.textAck = Math.max(this.textAck, Math.max(0, confirmed))
      this.flushVisuals(true)
    },

    /** 新事件/回 Hub/读档重放：丢弃上一段未执行的视觉指令 */
    resetPresentation(): void {
      this.pendingVisuals = []
      this.textAck = 0
    },

    /** 根界面切换：清空待处理读档/事件、代际 +1、不改变覆盖层 */
    resetMode(
      mode: BaseMode,
      source: UiTransitionSource = 'system',
      reason?: string,
    ): void {
      this.uiEpoch++
      this.pendingLoadEpoch = null
      this.pendingEvent = null
      this.transitionTo(mode, source, reason)
    },

    /**
     * 打开覆盖层模块（P3 Overlay Host）。
     * 同一时间只允许一个覆盖层；重复打开直接忽略，避免叠层。
     */
    openOverlay(
      moduleId: string,
      input: Record<string, unknown>,
      requestId: string | null,
      source: UiTransitionSource = 'user',
      reason?: string,
    ): OverlayInstance | null {
      if (this.overlay) {
        console.warn('[ui] 已有覆盖层，忽略重复打开:', moduleId)
        return null
      }
      const overlay: OverlayInstance = {
        id: `overlay-${++overlaySeq}`,
        moduleId,
        input,
        requestId,
      }
      this.overlay = overlay
      this.recordTransition({
        time: new Date().toISOString(),
        action: 'overlay-open',
        source,
        fromMode: this.uiMode,
        toMode: this.uiMode,
        overlay: { id: overlay.id, moduleId: overlay.moduleId },
        reason,
        content: this.contentSnapshot(),
      })
      return overlay
    },

    /**
     * 结束覆盖层并（若由 DSL 触发）回传结果。
     * 幂等：第一次结束后 overlay 清空，重复调用直接忽略。
     */
    completeOverlay(
      result: Record<string, unknown>,
      status: OverlayStatus = 'completed',
      source: UiTransitionSource = 'user',
      instanceId?: string,
    ): void {
      const overlay = this.overlay
      if (!overlay || (instanceId && overlay.id !== instanceId)) {
        this.logIgnored('completeOverlay', instanceId)
        return
      }
      const finalStatus: OverlayStatus =
        status === 'completed' && result.cancelled === true ? 'cancelled' : status
      this.overlay = null
      this.recordTransition({
        time: new Date().toISOString(),
        action: 'overlay-close',
        source,
        fromMode: this.uiMode,
        toMode: this.uiMode,
        overlay: { id: overlay.id, moduleId: overlay.moduleId },
        reason: finalStatus,
        content: this.contentSnapshot(),
      })

      if (overlay.requestId) {
        const payloadResult = finalStatus === 'cancelled'
          ? { ...result, cancelled: true }
          : result
        wsClient.send({
          type: 'minigame.result',
          requestId: overlay.requestId,
          payload: { result: payloadResult },
        })
      } else if (finalStatus === 'completed') {
        this.showToast(result.won ? '小游戏胜利！' : '小游戏结束')
      }
      this.autoAdvance = true
    },

    /** 取消当前覆盖层（DSL 触发时回传 cancelled） */
    cancelOverlay(
      source: UiTransitionSource = 'user',
      reason = 'cancel',
      instanceId?: string,
    ): void {
      if (!this.overlay || (instanceId && this.overlay.id !== instanceId)) {
        this.logIgnored('cancelOverlay', instanceId)
        return
      }
      this.completeOverlay({ cancelled: true }, 'cancelled', source, instanceId)
      if (uiDebugEnabled()) console.debug('[ui] overlay cancelled:', reason)
    },

    /** 静默清理覆盖层（重启/回 Hub/回主菜单时；不发结果，脚本会被 abort） */
    clearOverlay(source: UiTransitionSource, reason: string): void {
      const overlay = this.overlay
      if (!overlay) return
      this.overlay = null
      this.recordTransition({
        time: new Date().toISOString(),
        action: 'overlay-close',
        source,
        fromMode: this.uiMode,
        toMode: this.uiMode,
        overlay: { id: overlay.id, moduleId: overlay.moduleId },
        reason,
        content: this.contentSnapshot(),
      })
    },

    /** 开始新游戏 */
    startGame(): void {
      this.clearOverlay('user', 'start-game')
      this.resetMode('game', 'user', 'start-game')
      this.textFlow = []
      this.resetPresentation()
      this.choice = null
      this.input = null
      this.background = null
      this.cgImage = null
      this.characters.clear()
      this.panel = null
      this.detailChar = null
      this.eventFinished = false
      this.companionBubble = null
      this.companion = null
      this.companions = []
      this.hubSceneActions = []
      this.hubDates = []
      this.sleepTogether = null
      this.pendingEvent = { name: 'on_game_start', epoch: this.uiEpoch }
      wsClient.send({ type: 'game.start' })
    },

    /** 返回主菜单（清内容/覆盖层 + 通知后端中止挂起脚本，释放游戏线程） */
    backToMenu(): void {
      this.clearOverlay('user', 'back-to-menu')
      this.resetMode('main_menu', 'user', 'back-to-menu')
      this.textFlow = []
      this.resetPresentation()
      this.choice = null
      this.input = null
      this.background = null
      this.cgImage = null
      this.characters.clear()
      this.panel = null
      this.detailChar = null
      this.giftChar = null
      this.hubSelectedChar = null
      this.autoAdvance = false
      this.eventFinished = false
      this.companionBubble = null
      this.companion = null
      this.companions = []
      this.hubSceneActions = []
      this.hubDates = []
      this.sleepTogether = null
      wsClient.send({ type: 'game.abort', payload: { to_menu: true } })
      // 返回主菜单时切回主菜单 BGM（素材缺失时自动静默）
      playMusic('main_menu', 0.65, true)
    },

    reconnectNow(): void {
      if (typeof wsClient.reconnectNow === 'function') {
        wsClient.reconnectNow().catch((e) => {
          console.error('[store] 重连失败', e)
          this.showToast('重连失败，请确认后端是否在线')
        })
      }
    },

    /** ── 存档界面（模式栈：save/load）────────────────── */
    /** 打开角色一览浮窗 */
    openCharacters(): void {
      this.panel = 'characters'
      this.detailChar = null
      wsClient.send({ type: 'game.characters' })
    },

    /** 关闭角色一览（连详情一起关） */
    closeCharacters(): void {
      this.detailChar = null
      this.panel = null
    },

    /** 切换排序方式 */
    setCharSort(sort: CharSort): void {
      this.charSort = sort
    },

    /** 进入某角色的详情页 */
    openCharDetail(charId: string): void {
      this.detailChar = charId
    },

    /** 从详情返回列表 */
    closeCharDetail(): void {
      this.detailChar = null
    },

    openSave(): void {
      this.panel = 'save'
      wsClient.send({ type: 'game.list_saves' })
    },

    openLoad(): void {
      this.panel = 'load'
      wsClient.send({ type: 'game.list_saves' })
    },

    closeMenu(): void {
      // 关悬浮面板，回到原界面（uiMode 从未改变）
      this.panel = null
    },

    /** 打开背包 */
    openInventory(): void {
      this.panel = 'inventory'
      this.invCategory = 'all'
      this.refreshInventory()
    },

    /** 切换背包分类 */
    setInvCategory(cat: 'all' | 'item' | 'equip' | 'skill' | 'key'): void {
      this.invCategory = cat
    },

    /** 使用物品 */
    useItem(itemId: string): void {
      wsClient.send({ type: 'game.use_item', payload: { item: itemId } })
    },

    /** 打开当前地点的商店 */
    openShop(): void {
      this.panel = 'shop'
      this.shopTab = 'buy'
      wsClient.send({ type: 'game.shop' })
    },

    /** 购买商品 */
    buyItem(itemId: string): void {
      wsClient.send({ type: 'game.buy', payload: { item: itemId, count: 1 } })
    },

    /** 打开送礼面板（对指定角色）：先进浮窗，背包由 GiftModal 拉取 */
    openGift(charId: string): void {
      this.giftChar = charId
      this.panel = 'gift'
      this.refreshInventory()
    },

    /** 刷新背包 */
    refreshInventory(): void {
      wsClient.send({ type: 'game.inventory' })
    },

    /** 送出物品 */
    sendGift(itemId: string): void {
      if (!this.giftChar) return
      wsClient.send({
        type: 'game.gift',
        payload: { char: this.giftChar, item: itemId },
      })
    },

    /** 回家：无视相邻规则直接回自宅 */
    goHome(): void {
      wsClient.send({ type: 'game.home' })
    },

    /** 切换商店页签（买入/卖出） */
    setShopTab(tab: 'buy' | 'sell'): void {
      this.shopTab = tab
      if (tab === 'sell') this.refreshInventory()
    },

    /** 卖出背包物品 */
    sellItem(itemId: string): void {
      wsClient.send({ type: 'game.sell', payload: { item: itemId, count: 1 } })
    },

    /** 移动到相邻场景 */
    moveTo(sceneId: string): void {
      wsClient.send({ type: 'game.move', payload: { scene: sceneId } })
    },

    /** 休息一会：跳过当前时段，按最大值 13% 向上取整恢复生命与体力 */
    doRest(): void {
      if (this.hubScene?.can_rest === false) {
        this.showToast('这里不适合休息')
        return
      }
      if (this.status?.time_of_day === 'night') {
        this.showToast('已入夜，请睡觉进入明天')
        return
      }
      wsClient.send({ type: 'game.rest' })
    },

    /** 睡觉：恢复体力并推进一天（仅当前场景允许时可用） */
    doSleep(): void {
      if (!this.hubScene?.can_sleep) {
        this.showToast('这里睡不着')
        return
      }
      wsClient.send({ type: 'game.sleep' })
    },

    /** 进入 Hub（行动枢纽）：清空叙事区、拉取按钮列表 */
    enterHub(
      source: UiTransitionSource = 'user',
      reason = 'enter-hub',
    ): void {
      this.clearOverlay(source, 'enter-hub')
      this.resetMode('hub', source, reason)
      this.textFlow = []
      this.resetPresentation()
      this.choice = null
      this.input = null
      this.eventFinished = false
      this.cgImage = null
      this.characters.clear()
      this.panel = null
      this.detailChar = null
      this.giftChar = null
      this.shopInfo = null
      this.shopGoods = []
      this.autoAdvance = false
      this.companionBubble = null
      // 关键：中止可能仍挂起的脚本。
      // 玩家从对话中途点「返回」时，后端脚本还等在 ask_choice 上，
      // 不中止的话后续所有操作都会被 "对话进行中" 挡住。
      wsClient.send({ type: 'game.abort' })
      // 后端在 game.hub 时会清空对话快照：Hub 里存档 = 无对话可恢复
      wsClient.send({ type: 'game.hub' })
    },

    /** 选中/取消选中某个角色（Hub 角色卡片） */
    selectHubChar(charId: string): void {
      this.hubSelectedChar = this.hubSelectedChar === charId ? null : charId
    },

    /** 点 Hub 上的角色行动按钮 → 播对应剧本 */
    chooseHubButton(btn: HubButton): void {
      if (!btn.available) {
        this.showToast(btn.reason ?? '该行动当前不可用')
        return
      }
      playSfx('click', 0.55)
      this.autoAdvance = true      // 事件内对话连续播放，不用一段一点
      this.eventFinished = false
      // 新事件是独立场景：清掉上一段的文本/背景/立绘，避免累积成一团
      this.resetMode('game', 'user', 'hub-action')
      this.textFlow = []
      this.resetPresentation()
      this.choice = null
      this.input = null
      this.cgImage = null
      this.characters.clear()
      this.pendingEvent = { name: btn.event, epoch: this.uiEpoch }
      wsClient.send({ type: 'game.emit_event', payload: { event: btn.event } })
    },

    /** 点击 Hub 顶部统一事件提示框条目 */
    triggerStoryAlert(alert: HubStoryAlert): void {
      if (!alert.here) {
        this.showToast(`请先前往「${alert.scene_name}」触发`)
        return
      }
      if (!alert.available) {
        this.showToast(alert.reason ?? '该剧情当前不可用')
        return
      }
      const btn = this.hubButtons.find((b) => b.event === alert.event)
        ?? this.hubSceneActions.find((b) => b.event === alert.event)
      if (btn) {
        this.chooseHubButton(btn)
        return
      }
      playSfx('click', 0.55)
      this.autoAdvance = true
      this.eventFinished = false
      this.resetMode('game', 'user', 'story-alert')
      this.textFlow = []
      this.resetPresentation()
      this.choice = null
      this.input = null
      this.cgImage = null
      this.characters.clear()
      this.pendingEvent = { name: alert.event, epoch: this.uiEpoch }
      wsClient.send({ type: 'game.emit_event', payload: { event: alert.event } })
    },

    /** ── 同行者（ADR-0013）────────────────────────────── */

    /** 邀请同场景的角色同行（好感门槛由后端判定，失败给原因） */
    inviteCompanion(charId: string): void {
      wsClient.send({ type: 'game.companion_invite', payload: { char: charId } })
    },

    /** 结束同行（传 charId 时仅令该角色离开，不传时全员回去） */
    leaveCompanion(charId?: string): void {
      wsClient.send({
        type: 'game.companion_leave',
        payload: charId ? { char: charId } : {},
      })
    },

    /** 点同行者头像：随机招呼一句（气泡显示，不进入叙事界面） */
    greetCompanion(charId: string): void {
      wsClient.send({ type: 'game.greet', payload: { char: charId } })
    },

    /** 关闭气泡（点击其他位置 / 自动消失 / 打开面板） */
    clearCompanionBubble(): void {
      this.companionBubble = null
    },

    /**
     * 主角行动栏的约会按钮：与剧本按钮同一条通路（后端扣体力/次数/时段），
     * 只是入口位置不同。
     */
    chooseDate(date: HubDate): void {
      if (!date.available) {
        this.showToast(date.reason ?? '这会儿约不到她')
        return
      }
      this.chooseHubButton(date)
    },

    /** 「与她同寝」：睡觉 + 给第二天早晨开强制叫醒（恋爱档门槛由后端判） */
    doSleepTogether(): void {
      if (!this.sleepTogether?.ok) {
        this.showToast(this.sleepTogether?.reason ?? '现在不行')
        return
      }
      this.eventFinished = false
      this.autoAdvance = true
      this.resetMode('game', 'user', 'sleep-together')
      this.textFlow = []
      this.resetPresentation()
      this.choice = null
      this.input = null
      this.characters.clear()
      this.companionBubble = null
      this.pendingEvent = { name: 'day_advance', epoch: this.uiEpoch }
      wsClient.send({ type: 'game.sleep', payload: { together: true } })
    },

    /** 工具条「下一天」：推进一天，触发 on_day_end → on_day_begin 日常事件 */
    advanceDay(): void {
      if (!this.canPersist) {
        this.showToast('对话进行中，请先完成当前对话')
        return
      }
      this.eventFinished = false
      // 新的一天：清掉前一天残留的文本/背景/立绘
      this.resetMode('game', 'user', 'day-advance')
      this.textFlow = []
      this.resetPresentation()
      this.choice = null
      this.input = null
      this.characters.clear()
      this.pendingEvent = { name: 'day_advance', epoch: this.uiEpoch }
      wsClient.send({ type: 'game.day_advance' })
    },

    /** 工具条「自检」：触发 DSL 全指令自检剧本（custom:run_selftest） */
    runSelftest(): void {
      if (!this.canPersist) {
        this.showToast('对话进行中，请先完成当前对话')
        return
      }
      // 自检剧本会先弹选项；Hub 不渲染 ChoiceMenu，必须切到叙事界面
      this.resetMode('game', 'user', 'selftest')
      this.textFlow = []
      this.resetPresentation()
      this.choice = null
      this.input = null
      this.cgImage = null
      this.characters.clear()
      this.eventFinished = false
      this.autoAdvance = true
      this.pendingEvent = { name: 'custom:run_selftest', epoch: this.uiEpoch }
      wsClient.send({
        type: 'game.emit_event',
        payload: { event: 'custom:run_selftest' },
      })
    },

    openSettings(): void {
      this.panel = 'settings'
    },

    openMinigame(): void {
      // 主菜单测试入口（无 requestId，结果不回传脚本）
      this.openOverlay(
        'minigame',
        { gameId: 'slime_battle' },
        null,
        'user',
        'minigame-test',
      )
    },

    /** 兼容旧调用：小游戏结束统一走 completeOverlay（幂等） */
    finishMinigame(result: Record<string, unknown>): void {
      this.completeOverlay(result, 'completed', 'user')
    },

    /** 兼容旧调用：小游戏取消统一走 cancelOverlay */
    cancelMinigame(): void {
      this.cancelOverlay('user', 'minigame-cancel')
    },

    saveToSlot(slotId: number): void {
      wsClient.send({
        type: 'game.save',
        payload: { slot_id: slotId, description: `第${this.status?.day ?? 1}天存档` },
      })
      this.panel = null      // 关面板，留在当前界面（Hub 或叙事）
    },

    quickSave(): void {
      wsClient.send({ type: 'game.quick_save' })
    },

    loadFromSlot(slotId: number): void {
      // 目标界面由 load.result 决定（有对话快照→叙事，无→Hub）
      // 记录发起时的界面代际：迟到的结果不会覆盖后来切换的界面
      this.pendingLoadEpoch = this.uiEpoch
      wsClient.send({ type: 'game.load', payload: { slot_id: slotId } })
    },

    quickLoad(): void {
      this.pendingLoadEpoch = this.uiEpoch
      wsClient.send({ type: 'game.quick_load' })
    },

    deleteSave(slotId: number): void {
      wsClient.send({ type: 'game.delete_save', payload: { slot_id: slotId } })
    },

    /** 玩家点击游戏画面：推进文本（背景/文本区委托） */
    advanceText(): void {
      this.textAdvanceTick++
      playSfx('page', 0.45)
    },

    /** 玩家选择选项（1-based index） */
    choose(index: number): void {
      if (!this.choice) return
      playSfx('click', 0.55)
      wsClient.send({
        type: 'choice.made',
        requestId: this.choice.requestId,
        payload: { index },
      })
      this.choice = null
      this.awaitingChoice = false
      this.autoAdvance = true // 选择后对话自动连续播放
    },

    /** 提交文字输入 */
    submitInput(text: string): void {
      if (!this.input) return
      wsClient.send({
        type: 'input.submit',
        requestId: this.input.requestId,
        payload: { text },
      })
      this.input = null
      this.autoAdvance = true
    },

    scrollToBottom(): void {
      // 由 TextFlow 组件通过 watch 处理滚动
    },

    /** 将前端偏好设置（如每日最大早安事件数）同步到服务端 */
    syncSettings(): void {
      const settings = useSettingsStore()
      wsClient.send({
        type: 'game.settings',
        payload: { max_morning_events: settings.maxMorningEvents },
      })
    },
  },
})
