<script setup lang="ts">
import { computed, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { useGameStore } from '../stores/game'
import { getSemanticColor } from '../utils/themeColors'
import StatusBar from './StatusBar.vue'
import BackgroundLayer from './BackgroundLayer.vue'
import CompanionBar from './CompanionBar.vue'

const store = useGameStore()
const {
  hubCharacters, hubCharButtons, hubCharStoryButtons, hubCharRoutineButtons,
  hubSceneActions, hubSelectedChar, hubScene, hubStoryAlerts, status, toast,
  hubDates, sleepTogether, selectedHubChar, companion, companions,
} = storeToRefs(store)

const timeOfDay = computed(() => status.value?.time_of_day ?? 'morning')

function semanticVars(category?: string | null): Record<string, string> {
  return { '--item-rgb': `var(${getSemanticColor(category).cssVar})` }
}

/** 是否展开"移动"面板 */
const moveOpen = ref(false)

const selectedName = computed(
  () => hubCharacters.value.find((c) => c.char_id === hubSelectedChar.value)?.name ?? '',
)

/** 移动目标分组：同区域 / 跨区域 */
const sameRegion = computed(() => (hubScene.value?.adjacent ?? []).filter((s) => s.same_region))
const otherRegion = computed(() => (hubScene.value?.adjacent ?? []).filter((s) => !s.same_region))

/** 按钮上的消耗标注：⚡20 / 1/3 */
function costLabel(b: { stamina_cost: number; daily_limit: number; used_today: number | null }): string {
  const parts: string[] = []
  if (b.daily_limit > 0) parts.push(`${b.used_today ?? 0}/${b.daily_limit}`)
  if (b.stamina_cost > 0) parts.push(`⚡${b.stamina_cost}`)
  return parts.join(' ')
}
</script>

<template>
  <div class="hub">
    <!-- Hub 也显示当前地点背景；移动时由 WS 立即推送 ui.background_set -->
    <BackgroundLayer />
    <div class="hub-scrim" />
    <StatusBar />

    <div class="hub-body">
      <!-- 当前场景 -->
      <header class="hub-head">
        <h2>
          {{ hubScene?.name ?? '未知地点' }}
          <span
            v-if="hubScene?.region_name && hubScene.region_name !== hubScene.name"
            class="region"
          >{{ hubScene.region_name }}</span>
        </h2>
        <p v-if="hubScene?.desc" class="hint">{{ hubScene.desc }}</p>
      </header>

      <!-- 统一 RGB 事件提示框（区分主线 / 中长篇 / 日常剧情，支持跨地点定位） -->
      <section v-if="hubStoryAlerts.length" class="story-alerts">
        <div class="actions-title">当前可触发剧情</div>
        <div class="story-alerts-list">
          <button
            v-for="a in hubStoryAlerts"
            :key="a.event"
            class="story-alert-item"
            :class="{ away: !a.here }"
            :style="semanticVars(a.category)"
            :title="a.here ? (a.reason ?? `点击触发：${a.label}`) : `前往「${a.scene_name}」后可触发`"
            @click="store.triggerStoryAlert(a)"
          >
            <span class="rgb-tag">{{ getSemanticColor(a.category).tag }}</span>
            <span class="alert-main">
              <span v-if="a.char_name" class="alert-char">{{ a.char_name }} · </span>
              <span v-if="a.arc_title" class="alert-arc">{{ a.arc_title }}：</span>
              <span class="alert-label">{{ a.label }}</span>
            </span>
            <span class="alert-loc">
              {{ a.here ? (a.available ? '点击触发' : (a.reason ?? '暂不可用')) : `前往：${a.scene_name}` }}
            </span>
          </button>
        </div>
      </section>

      <!-- 本场景可交互的角色 -->
      <section class="chars">
        <button
          v-for="c in hubCharacters"
          :key="c.char_id"
          class="char-card"
          :class="{ selected: hubSelectedChar === c.char_id }"
          @click="store.selectHubChar(c.char_id)"
        >
          <span class="char-top">
            <span class="char-name">{{ c.name }}</span>
            <span
              v-if="c.story_badge"
              class="char-story-badge"
              :style="semanticVars(c.story_badge)"
            >{{ getSemanticColor(c.story_badge).tag }}</span>
          </span>
          <span class="char-rel">好感 {{ c.relation }}</span>
        </button>
        <p v-if="!hubCharacters.length" class="empty">（这里没有可以互动的人）</p>
      </section>

      <!-- 同行者：角色列表下方的头像横条（点击头像 → 气泡招呼，ADR-0013 / TASK-013 多同行者） -->
      <CompanionBar v-if="companions.length || companion" />

      <!-- 选中角色的行动（剧情入口与日常互动分层展示） -->
      <section v-if="hubSelectedChar" class="actions">
        <div class="actions-title">{{ selectedName }} 的行动</div>

        <div v-if="hubCharStoryButtons.length" class="action-group">
          <div class="group-label">剧情事件</div>
          <div class="actions-row">
            <button
              v-for="b in hubCharStoryButtons"
              :key="b.event"
              class="action-btn rgb-btn story-btn"
              :style="semanticVars(b.category)"
              :disabled="!b.available"
              :title="b.available ? (b.arc_title ? `${b.arc_title} · ${b.label}` : b.label) : (b.reason ?? '当前不可用')"
              @click="store.chooseHubButton(b)"
            >
              <span class="rgb-tag">{{ getSemanticColor(b.category).tag }}</span>
              {{ b.label }}
              <span v-if="costLabel(b)" class="cost">{{ costLabel(b) }}</span>
              <span v-if="!b.available" class="lock">锁</span>
            </button>
          </div>
        </div>

        <div class="action-group">
          <div v-if="hubCharStoryButtons.length" class="group-label">日常互动</div>
          <div class="actions-row">
            <button
              v-for="b in hubCharRoutineButtons"
              :key="b.event"
              class="action-btn rgb-btn"
              :style="semanticVars(b.category)"
              :disabled="!b.available"
              :title="b.available ? '' : (b.reason ?? '当前不可用')"
              @click="store.chooseHubButton(b)"
            >
              {{ b.label }}
              <span v-if="costLabel(b)" class="cost">{{ costLabel(b) }}</span>
              <span v-if="!b.available" class="lock">锁</span>
            </button>
            <!-- 引擎通用行动：送礼 / 邀请同行（不属于剧本按钮） -->
            <button class="action-btn" @click="store.openGift(hubSelectedChar!)">送礼</button>
            <button
              v-if="selectedHubChar && !selectedHubChar.companion"
              class="action-btn"
              :disabled="selectedHubChar.invite_reason !== null"
              :title="selectedHubChar.invite_reason
                ?? '请她跟你一起走：可以带她去别处、也能约她出去'"
              @click="store.inviteCompanion(selectedHubChar.char_id)"
            >
              邀请同行
              <span v-if="selectedHubChar.invite_reason" class="lock">锁</span>
            </button>
          </div>
        </div>

        <p v-if="!hubCharButtons.length" class="empty">
          （该角色暂无可用行动；约会入口在下方主角栏）
        </p>
      </section>

      <!-- 当前地点的独立行动（如采集 / 自主锻炼 / 打零工，不绑定 NPC） -->
      <section v-if="hubSceneActions.length" class="actions scene-actions">
        <div class="actions-title">{{ hubScene?.name ?? '当前地点' }} · 行动</div>
        <div class="actions-row">
          <button
            v-for="b in hubSceneActions"
            :key="b.event"
            class="action-btn"
            :disabled="!b.available"
            :title="b.available ? '' : (b.reason ?? '当前不可用')"
            @click="store.chooseHubButton(b)"
          >
            {{ b.label }}
            <span v-if="costLabel(b)" class="cost">{{ costLabel(b) }}</span>
            <span v-if="!b.available" class="lock">锁</span>
          </button>
        </div>
      </section>

      <!-- 主角特殊功能栏 -->
      <section class="hero-bar">
        <span class="bar-label">主角</span>
        <!-- 约会：特殊地点才出现，可用时高亮（ADR-0013） -->
        <button
          v-for="d in hubDates"
          :key="d.event"
          class="hero-btn date-btn"
          :class="{ ready: d.available, withHer: d.with_companion }"
          :disabled="!d.available"
          :title="d.available
            ? `约会：${d.label}${d.stamina_cost ? `（体力 -${d.stamina_cost}）` : ''}`
            : (d.reason ?? '这会儿约不到')"
          @click="store.chooseDate(d)"
        >
          <span class="date-tag">约会</span>{{ d.label }}
        </button>
        <button class="hero-btn" @click="moveOpen = !moveOpen">
          移动{{ moveOpen ? ' ▲' : ' ▼' }}
        </button>
        <button
          class="hero-btn rest-btn"
          :disabled="hubScene?.can_rest === false || timeOfDay === 'night'"
          :title="hubScene?.can_rest === false
            ? '这里不适合休息'
            : (timeOfDay === 'night'
              ? '已入夜，请睡觉进入明天'
              : '休息一会：跳过当前时段，恢复 13% 最大生命与体力（向上取整）')"
          @click="store.doRest()"
        >休息一会</button>
        <button
          class="hero-btn"
          :disabled="!hubScene?.can_sleep"
          :title="hubScene?.can_sleep ? '睡一觉：恢复 40% 最大生命与体力并进入下一天' : '这里睡不着（需要在有床的地方）'"
          @click="store.doSleep()"
        >睡觉</button>
        <!-- 与同行者同寝 / 多人同时入寝（恋爱档 + 能睡觉） -->
        <button
          v-if="sleepTogether?.ok"
          class="hero-btn together-btn"
          :title="sleepTogether.multi
            ? `与${sleepTogether.name ?? '她们'}同时入寝（依双方容忍度进入应对或直接共寝）`
            : `与${sleepTogether.name ?? '她'}同寝：明天早晨她会叫醒你`"
          @click="store.doSleepTogether()"
        >{{ sleepTogether.multi ? '同时入寝' : '与她同寝' }}</button>
        <button
          class="hero-btn"
          :disabled="hubScene?.id === 'home'"
          title="直接回自宅（无视相邻规则）"
          @click="store.goHome()"
        >回家</button>
        <button
          v-if="hubScene?.shop"
          class="hero-btn"
          :title="hubScene.shop.name"
          @click="store.openShop()"
        >购物</button>
        <button class="hero-btn" @click="store.openInventory()">背包</button>
        <button class="hero-btn" @click="store.openCharacters()">信息确认</button>
      </section>

      <!-- 移动面板：区域内 / 跨区域 分组 -->
      <section v-if="moveOpen" class="move-panel">
        <template v-if="sameRegion.length">
          <div class="actions-title">本区域内（{{ hubScene?.region_name }}）</div>
          <div class="actions-row">
            <button
              v-for="s in sameRegion"
              :key="s.id"
              class="action-btn"
              :title="s.desc"
              @click="store.moveTo(s.id)"
            >{{ s.name }}</button>
          </div>
        </template>
        <template v-if="otherRegion.length">
          <div class="actions-title" style="margin-top: 14px">前往其他区域</div>
          <div class="actions-row">
            <button
              v-for="s in otherRegion"
              :key="s.id"
              class="action-btn"
              :title="s.desc"
              @click="store.moveTo(s.id)"
            >
              {{ s.name }}
              <span class="cost">{{ s.region_name }}</span>
            </button>
          </div>
        </template>
        <p v-if="!sameRegion.length && !otherRegion.length" class="empty">（无处可去）</p>
      </section>

      <!-- 游戏功能按钮 -->
      <section class="system">
        <button class="sys-btn" @click="store.openSave()">保存</button>
        <button class="sys-btn" @click="store.openLoad()">读取</button>
        <button class="sys-btn" @click="store.openSettings()">设置</button>
        <button class="sys-btn" @click="store.runSelftest()">自检</button>
        <button class="sys-btn" @click="store.backToMenu()">主菜单</button>
      </section>
    </div>

    <Transition name="toast">
      <div v-if="toast" class="toast">{{ toast }}</div>
    </Transition>
  </div>
</template>

<style scoped>
.hub {
  position: relative;
  height: 100%;
  display: flex;
  flex-direction: column;
  background: radial-gradient(ellipse at 50% 0%, #151b23, #0b0d10 70%);
  overflow: hidden;
}

.hub-scrim {
  position: absolute;
  inset: 0;
  z-index: 0;
  background: rgba(11, 13, 16, 0.74);
  pointer-events: none;
}

.hub-body {
  position: relative;
  z-index: 1;
  flex: 1;
  overflow-y: auto;
  /* 顶部让出 52px：StatusBar 是 position:absolute，不占文档流 */
  padding: 68px 32px 40px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.hub-head h2 {
  margin: 0 0 6px;
  font-size: 20px;
  letter-spacing: 0.08em;
  color: var(--fg);
  font-weight: 500;
}
.hint {
  margin: 0;
  font-size: 12px;
  line-height: 1.7;
  color: var(--fg-dim);
  letter-spacing: 0.04em;
}
.region {
  margin-left: 10px;
  font-size: 11px;
  color: var(--fg-dim);
  letter-spacing: 0.08em;
  padding: 2px 8px;
  border-radius: 4px;
  background: #1d232c;
  font-weight: 400;
}

.chars {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.char-card {
  min-width: 132px;
  padding: 14px 18px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: flex-start;
  background: #14181e;
  border: 1px solid var(--border);
  border-radius: 10px;
  cursor: pointer;
  transition: all 0.16s ease;
  font-family: var(--font-mono);
}
.char-card:hover {
  border-color: var(--accent);
  background: #17202a;
  transform: translateY(-2px);
}
.char-card.selected {
  border-color: var(--accent);
  background: color-mix(in srgb, var(--accent) 12%, #14181e);
  box-shadow: 0 0 0 1px var(--accent) inset;
}
.char-top {
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.char-story-badge {
  font-size: 10px;
  letter-spacing: 0.08em;
  padding: 1px 6px;
  border-radius: 4px;
  color: rgb(var(--item-rgb));
  background: rgba(var(--item-rgb), 0.16);
  border: 1px solid rgba(var(--item-rgb), 0.5);
}
.char-name {
  font-size: 14px;
  color: var(--fg);
  letter-spacing: 0.06em;
}
.char-rel {
  font-size: 11px;
  color: var(--fg-dim);
}

/* 统一 RGB 事件提示框 */
.story-alerts {
  padding: 14px 18px;
  background: #101419;
  border: 1px solid var(--border);
  border-radius: 10px;
}
.story-alerts-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.story-alert-item {
  width: 100%;
  padding: 9px 12px;
  display: flex;
  align-items: center;
  gap: 10px;
  text-align: left;
  background: rgba(var(--item-rgb), 0.08);
  border: 1px solid rgba(var(--item-rgb), 0.45);
  border-left-width: 3px;
  border-radius: 7px;
  color: var(--fg);
  cursor: pointer;
  font-family: var(--font-mono);
  font-size: 12px;
  transition: all 0.15s ease;
}
.story-alert-item:hover {
  background: rgba(var(--item-rgb), 0.15);
  border-color: rgb(var(--item-rgb));
}
.story-alert-item.away {
  opacity: 0.85;
  border-style: dashed;
}
.alert-main {
  flex: 1;
  min-width: 0;
}
.alert-char {
  color: var(--fg-dim);
}
.alert-arc {
  color: rgb(var(--item-rgb));
}
.alert-loc {
  font-size: 11px;
  color: rgb(var(--item-rgb));
  white-space: nowrap;
}
.rgb-tag {
  font-size: 10px;
  letter-spacing: 0.08em;
  padding: 1px 6px;
  border-radius: 4px;
  background: rgb(var(--item-rgb));
  color: #0e1116;
  font-weight: 600;
  flex-shrink: 0;
}
.action-group + .action-group {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed rgba(255, 255, 255, 0.08);
}
.group-label {
  font-size: 11px;
  color: var(--fg-dim);
  letter-spacing: 0.08em;
  margin-bottom: 8px;
}
.action-btn.rgb-btn {
  border-color: rgba(var(--item-rgb), 0.35);
}
.action-btn.rgb-btn:hover:not(:disabled) {
  border-color: rgb(var(--item-rgb));
  color: rgb(var(--item-rgb));
}
.action-btn.story-btn {
  background: rgba(var(--item-rgb), 0.1);
  border-color: rgba(var(--item-rgb), 0.55);
}
.hero-btn.rest-btn {
  border-color: rgba(var(--rgb-rest), 0.45);
  color: rgb(var(--rgb-rest));
}
.hero-btn.rest-btn:hover:not(:disabled) {
  border-color: rgb(var(--rgb-rest));
  background: rgba(var(--rgb-rest), 0.1);
}

.actions,
.move-panel {
  padding: 16px 18px;
  background: #101419;
  border: 1px solid var(--border);
  border-radius: 10px;
}
.actions-title {
  font-size: 12px;
  color: var(--fg-dim);
  letter-spacing: 0.1em;
  margin-bottom: 12px;
}
.actions-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}
.action-btn {
  padding: 9px 16px;
  font-size: 13px;
  letter-spacing: 0.06em;
  color: var(--fg);
  background: #1a2129;
  border: 1px solid var(--border);
  border-radius: 7px;
  cursor: pointer;
  font-family: var(--font-mono);
  transition: all 0.15s ease;
  display: inline-flex;
  align-items: center;
  gap: 7px;
}
.action-btn:hover:not(:disabled) {
  border-color: var(--accent);
  color: var(--accent);
}
.action-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.cost {
  font-size: 10px;
  color: var(--fg-dim);
  padding: 1px 5px;
  border-radius: 3px;
  background: #232a33;
}
.lock {
  font-size: 10px;
  color: var(--fg-dim);
}

.hero-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;   /* 约会按钮多时换行，别把「回家」挤出去 */
  gap: 10px;
  padding: 12px 16px;
  background: #101419;
  border: 1px solid var(--border);
  border-radius: 10px;
}
.bar-label {
  font-size: 11px;
  letter-spacing: 0.14em;
  color: var(--fg-dim);
  padding: 2px 8px;
  border-radius: 4px;
  background: #1d232c;
}
.hero-btn {
  padding: 7px 16px;
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--fg-dim);
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 6px;
  cursor: pointer;
  font-family: var(--font-mono);
  transition: all 0.15s ease;
}
.hero-btn:hover:not(:disabled) {
  color: var(--accent);
  border-color: var(--accent);
}
.hero-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

/* 约会按钮：可用时高亮（accent 描边 + 呼吸感），不可用的保持灰但仍有「约会」标签 */
.hero-btn.date-btn {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border-color: var(--accent-dim);
  color: var(--fg);
}
.hero-btn.date-btn .date-tag {
  font-size: 10px;
  letter-spacing: 0.1em;
  padding: 1px 5px;
  border-radius: 3px;
  background: var(--accent-dim);
  color: #12161b;
}
.hero-btn.date-btn.ready {
  border-color: var(--accent);
  color: var(--accent);
  box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent) 35%, transparent) inset,
    0 0 14px color-mix(in srgb, var(--accent) 18%, transparent);
  animation: datePulse 2.6s ease-in-out infinite;
}
.hero-btn.date-btn.ready.withHer {
  box-shadow: 0 0 0 1px var(--accent) inset,
    0 0 18px color-mix(in srgb, var(--accent) 26%, transparent);
}
.hero-btn.date-btn.ready .date-tag {
  background: var(--accent);
}
.hero-btn.date-btn:disabled {
  border-color: var(--border);
  color: var(--fg-dim);
}
.hero-btn.date-btn:disabled .date-tag {
  background: #2a2f38;
  color: var(--fg-dim);
}

/* 同寝：比普通按钮更有分量，但不抢约会的高亮 */
.hero-btn.together-btn {
  border-color: #b06a8f;
  color: #e89ac8;
}
.hero-btn.together-btn:hover:not(:disabled) {
  border-color: #e89ac8;
  color: #f3b8d8;
}

@keyframes datePulse {
  0%, 100% {
    box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent) 35%, transparent) inset,
      0 0 12px color-mix(in srgb, var(--accent) 14%, transparent);
  }
  50% {
    box-shadow: 0 0 0 1px color-mix(in srgb, var(--accent) 55%, transparent) inset,
      0 0 18px color-mix(in srgb, var(--accent) 26%, transparent);
  }
}

.system {
  margin-top: auto;
  padding-top: 18px;
  border-top: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
.sys-btn {
  padding: 9px 18px;
  font-size: 13px;
  letter-spacing: 0.06em;
  color: var(--fg-dim);
  background: transparent;
  border: 1px solid var(--border);
  border-radius: 7px;
  cursor: pointer;
  font-family: var(--font-mono);
  transition: all 0.15s ease;
}
.sys-btn:hover {
  color: var(--accent);
  border-color: var(--accent);
}

.empty {
  margin: 0;
  font-size: 12px;
  color: var(--fg-dim);
  letter-spacing: 0.05em;
}

.toast {
  position: absolute;
  left: 50%;
  bottom: 28px;
  transform: translateX(-50%);
  padding: 8px 18px;
  background: rgba(22, 26, 32, 0.95);
  border: 1px solid var(--border);
  border-radius: 7px;
  font-size: 12px;
  color: var(--fg);
  z-index: 40;
}
.toast-enter-active,
.toast-leave-active {
  transition: opacity 0.2s ease;
}
.toast-enter-from,
.toast-leave-to {
  opacity: 0;
}
</style>
