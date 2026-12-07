<script setup lang="ts">
/**
 * 同行者横条（ADR-0013）—— 角色列表下方的一条头像列表。
 *
 * 交互：点头像 → 后端随机给一句招呼 → 以**气泡**形式冒在头像上方。
 * 防文字层叠的做法（Hub 里已经有角色卡/行动栏/主角栏/移动面板，气泡不能糊上去）：
 *   1. 气泡进 <Teleport to="body"> 的独立层，`position: fixed`，不参与 Hub 文档流；
 *   2. 位置由头像的 getBoundingClientRect() 现算：优先放上方，上方放不下翻到下方，
 *      左右钳在视口内（12px 安全边距），高度上限两行 + line-clamp；
 *   3. 同一时间只允许一个气泡（store 单例），新消息覆盖旧气泡；
 *   4. 打开任何面板/覆盖层、或切界面时清掉气泡；滚动/缩放时按头像重新测量（不悬浮在原地）。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useGameStore, ASSET_BASE } from '../stores/game'

const store = useGameStore()
const { companion, companions, companionBubble, panel, overlay } = storeToRefs(store)

const activeCompanions = computed(() =>
  companions.value.length ? companions.value : (companion.value ? [companion.value] : []),
)

/** 头像元素的定位基准：char_id → element（滚动/缩放时重新测量用） */
const tileEls = new Map<string, HTMLElement>()
/** 气泡锚点（点击时的头像矩形；滚动/缩放会刷新） */
const anchor = ref<{ x: number; y: number; w: number; h: number } | null>(null)
const failed = ref<Record<string, boolean>>({})
const bubbleVisible = ref(false)

let hideTimer: ReturnType<typeof setTimeout> | null = null

const avatarOf = (charId: string): string =>
  `${ASSET_BASE}/images/avatars/${charId}/normal.png`

/**
 * 函数式 ref：只用元素自己身上的 data-char-id 登记。
 *
 * 不要在 ref 回调里写 `companion!.char_id` —— 元素**卸载**时 Vue 也会调用回调，
 * 那一刻 store 里的同行者已经是 null，求值会抛 TypeError，进而中断 Vue 的
 * patch，整块 DOM 就留在页面上（"结束同行后那一栏还挂着"的根因）。
 */
function setTileEl(el: unknown): void {
  if (!(el instanceof HTMLElement)) return
  const id = el.dataset.charId ?? ''
  if (id) tileEls.set(id, el)
}

function measure(charId: string): void {
  const el = tileEls.get(charId)
  if (!el) return
  const r = el.getBoundingClientRect()
  anchor.value = { x: r.left, y: r.top, w: r.width, h: r.height }
}

function onTileClick(event: MouseEvent, charId: string, hasGreetings: boolean): void {
  const el = event.currentTarget
  if (el instanceof HTMLElement) tileEls.set(charId, el)
  measure(charId)
  if (!hasGreetings) {
    store.showToast('（她没打算说话）')
    return
  }
  store.greetCompanion(charId)
}

// ── 气泡生命周期 ──
function scheduleHide(ms = 4200): void {
  if (hideTimer) clearTimeout(hideTimer)
  hideTimer = setTimeout(() => {
    bubbleVisible.value = false
    store.clearCompanionBubble()
  }, ms)
}

watch(
  () => companionBubble.value?.seq,
  (seq) => {
    if (!seq) {
      bubbleVisible.value = false
      return
    }
    if (companionBubble.value) measure(companionBubble.value.charId)
    bubbleVisible.value = true
    scheduleHide()
  },
)

/** 面板/覆盖层/切界面 → 立刻收掉气泡（不然会浮在弹窗上面） */
watch([panel, overlay, activeCompanions], () => {
  if (hideTimer) clearTimeout(hideTimer)
  bubbleVisible.value = false
})

function onViewportChange(): void {
  if (bubbleVisible.value && companionBubble.value) measure(companionBubble.value.charId)
}

window.addEventListener('resize', onViewportChange)
window.addEventListener('scroll', onViewportChange, true)

onBeforeUnmount(() => {
  tileEls.clear()
  if (hideTimer) clearTimeout(hideTimer)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
})

/**
 * 气泡几何：**优先贴头像右侧**（同行者是一条横排，右边本来就是空白，
 * 放这里不会盖住角色卡、行动栏、主角栏），右侧放不下才退到左侧，
 * 两侧都没地方（窄屏）再退到上方/下方。所有方向都钳进视口。
 */
const bubbleGeo = computed(() => {
  const a = anchor.value
  if (!a) return { style: {}, placement: 'right' as const }
  const margin = 12
  const gap = 12
  const estHeight = 96        // 两行文本 + 内边距的保守估计
  const estWidth = 240        // 估算宽度用于判断左右是否有位置
  const tileCenterY = a.y + a.h / 2
  const roomRight = window.innerWidth - (a.x + a.w) - gap - margin
  const roomLeft = a.x - gap - margin
  const viewportMax = Math.min(320, window.innerWidth - margin * 2)

  // 尾巴位置直接在各分支里算好（避免 TS 把联合类型收窄后比较报错）
  let left = 0
  let top = 0
  let maxWidth = viewportMax
  let placement = 'right'
  let tailKey = '--tail-y'
  let tailValue = 0

  if (roomRight >= Math.min(estWidth, viewportMax * 0.6)) {
    // ① 右侧：竖向与头像对齐（气泡落在同行者这一条内，不越界到角色卡/行动栏）
    placement = 'right'
    maxWidth = Math.min(320, roomRight)
    left = a.x + a.w + gap
    top = tileCenterY - estHeight / 2
    tailKey = '--tail-y'
    tailValue = tileCenterY - top
  } else if (roomLeft >= Math.min(estWidth, viewportMax * 0.6)) {
    // ② 左侧
    placement = 'left'
    maxWidth = Math.min(320, roomLeft)
    left = a.x - gap - maxWidth
    top = tileCenterY - estHeight / 2
    tailKey = '--tail-y'
    tailValue = tileCenterY - top
  } else {
    // ③ 窄屏：上下找位置，尾巴改为横向游标
    placement = 'above'
    maxWidth = viewportMax
    left = a.x + a.w / 2 - maxWidth / 2
    const above = a.y - gap - estHeight
    if (above >= margin) {
      top = above
    } else {
      placement = 'below'
      top = a.y + a.h + gap
    }
    tailKey = '--tail-x'
    tailValue = Math.min(Math.max(a.x + a.w / 2 - left, 18), maxWidth - 18)
  }

  left = Math.min(Math.max(left, margin), window.innerWidth - maxWidth - margin)
  top = Math.min(Math.max(top, margin), window.innerHeight - estHeight - margin)

  // 竖向尾巴在钳位后要跟着修：重新按最终 top 计算
  if (tailKey === '--tail-y') {
    tailValue = Math.min(Math.max(tileCenterY - top, 16), estHeight - 16)
  }

  const style: Record<string, string> = {
    left: `${Math.round(left)}px`,
    top: `${Math.round(top)}px`,
    maxWidth: `${Math.round(maxWidth)}px`,
    [tailKey]: `${Math.round(tailValue)}px`,
  }
  return { style, placement }
})

const tailClass = computed(() => `tail-${bubbleGeo.value.placement}`)
</script>

<template>
  <!-- 挂载由父级 v-if 控制（HubScreen）。这里不要再对根节点套 v-if：
       根节点 v-if 翻转时，内含 Teleport 的子树卸载会留下孤儿 DOM（结束同行那一栏不消失）。 -->
  <section class="companions">
    <div class="companions-head">
      <span class="title">同行者</span>
      <span class="hint">点头像听她说一句</span>
      <button class="leave" title="令同行者回自己的地方" @click="store.leaveCompanion()">
        {{ activeCompanions.length > 1 ? '全部离开' : '结束同行' }}
      </button>
    </div>

    <div class="companions-row">
      <div
        v-for="c in activeCompanions"
        :key="c.char_id"
        class="tile-wrap"
      >
        <button
          :ref="setTileEl"
          :data-char-id="c.char_id"
          class="companion-tile"
          :title="`${c.name}（好感 ${c.relation}）`"
          @click="onTileClick($event, c.char_id, c.has_greetings)"
        >
          <span class="avatar">
            <img
              v-if="!failed[c.char_id]"
              :src="avatarOf(c.char_id)"
              :alt="c.name"
              @error="failed[c.char_id] = true"
            >
            <span v-else class="avatar-fallback">{{ c.name.slice(0, 1) }}</span>
          </span>
          <span class="name">{{ c.name }}</span>
        </button>
        <button
          v-if="activeCompanions.length > 1"
          class="tile-leave"
          :title="`让${c.name}先回去`"
          @click="store.leaveCompanion(c.char_id)"
        >×</button>
      </div>
    </div>

    <!-- 气泡：position: fixed，脱离 Hub 文档流，不会压住角色卡/行动栏。
         放在 section 内部（单根节点）：多根 + Teleport/Transition 兄弟节点在
         组件卸载时会漏 DOM（"结束同行后那一栏还挂着"就是这么来的）。 -->
    <Transition name="bubble">
      <div
        v-if="bubbleVisible && companionBubble && anchor"
        class="companion-bubble"
        :class="tailClass"
        :style="bubbleGeo.style"
        role="status"
      >
        <span class="bubble-name">{{ companionBubble.name }}</span>
        <p class="bubble-text">{{ companionBubble.text }}</p>
      </div>
    </Transition>
  </section>
</template>

<style scoped>
.companions {
  padding: 14px 18px;
  background: #101419;
  border: 1px solid var(--border);
  border-radius: 10px;
}

.companions-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 12px;
}

.title {
  font-size: 12px;
  letter-spacing: 0.14em;
  color: var(--fg-dim);
  padding: 2px 8px;
  border-radius: 4px;
  background: #1d232c;
}

.hint {
  font-size: 11px;
  color: var(--fg-dim);
  letter-spacing: 0.04em;
}

.leave {
  margin-left: auto;
  padding: 4px 10px;
  font-size: 11px;
  color: var(--fg-dim);
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 5px;
  cursor: pointer;
  font-family: var(--font-mono);
}

.leave:hover {
  color: var(--danger);
  border-color: var(--danger);
}

.companions-row {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
}

.tile-wrap {
  position: relative;
}

.tile-leave {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 18px;
  height: 18px;
  padding: 0;
  border-radius: 50%;
  border: 1px solid var(--border);
  background: #141920;
  color: var(--fg-dim);
  font-size: 11px;
  line-height: 16px;
  cursor: pointer;
}

.tile-leave:hover {
  color: var(--danger);
  border-color: var(--danger);
}

.companion-tile {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 10px;
  cursor: pointer;
  font-family: var(--font-mono);
  transition: all 0.15s ease;
}

.companion-tile:hover {
  border-color: var(--accent);
  background: #17202a;
  transform: translateY(-2px);
}

.avatar {
  width: 64px;
  height: 64px;
  border-radius: 50%;
  overflow: hidden;
  border: 1px solid var(--border);
  background: #1a2129;
  display: flex;
  align-items: center;
  justify-content: center;
}

.avatar img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: 50% 22%;
}

.avatar-fallback {
  font-size: 20px;
  color: var(--accent);
}

.name {
  font-size: 12px;
  color: var(--fg);
  letter-spacing: 0.06em;
}
</style>

<style>
/**
 * 气泡样式在全局（非 scoped）：fixed 层 + 动画保持简单，
 * 统一 .companion-bubble 前缀避免污染其他组件。
 */
.companion-bubble {
  position: fixed;
  z-index: 45;
  padding: 10px 14px 11px;
  background: #1b222b;
  border: 1px solid var(--accent-dim);
  border-radius: 10px;
  box-shadow: 0 10px 26px rgba(0, 0, 0, 0.45);
  /* 永不拦截点击：气泡自己会消失，不能挡住下面的按钮 */
  pointer-events: none;
  animation: companionBubbleIn 0.16s ease-out;
}

/* 尾巴：border 三角，横向位置来自组件算出的 --tail-x，朝向由 class 决定 */
.companion-bubble::after {
  content: '';
  position: absolute;
  left: var(--tail-x, 50%);
  transform: translateX(-50%);
  border: 6px solid transparent;
}

.companion-bubble.tail-down::after {
  top: -12px;
  border-bottom-color: var(--accent-dim);
}

.companion-bubble.tail-up::after {
  bottom: -12px;
  border-top-color: var(--accent-dim);
}

/* 贴右侧：尾巴在左缘，竖向位置来自 --tail-y */
.companion-bubble.tail-right::after {
  left: -12px;
  top: var(--tail-y, 50%);
  transform: translateY(-50%);
  border-right-color: var(--accent-dim);
}

.companion-bubble.tail-left::after {
  left: auto;
  right: -12px;
  top: var(--tail-y, 50%);
  transform: translateY(-50%);
  border-left-color: var(--accent-dim);
}

.companion-bubble .bubble-name {
  display: block;
  font-size: 11px;
  letter-spacing: 0.08em;
  color: var(--accent);
  margin-bottom: 3px;
}

.companion-bubble .bubble-text {
  margin: 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--fg);
  letter-spacing: 0.03em;
  /* 最多两行：再多就把气泡撑到行动栏上去了 */
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  word-break: break-word;
}

@keyframes companionBubbleIn {
  from {
    opacity: 0;
    transform: translateY(4px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.bubble-leave-active {
  transition: opacity 0.18s ease;
}

.bubble-leave-to {
  opacity: 0;
}
</style>
