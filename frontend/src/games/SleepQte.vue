<script setup lang="ts">
/**
 * 修罗场应对 QTE（TASK-013 多人同时入寝）：
 * - 3 轮限时作答（每轮提供：偏向 A / 偏向 B / 均衡安抚 / 失言踩雷 4 个随机顺序选项）
 * - 超时或选错踩雷计入 wrong；结束时将 { won, wrong, bias_a, bias_b, balanced } 回传后端裁决
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useSettingsStore } from '../stores/settings'

interface CharPairItem {
  id: string
  name: string
}

interface QteOption {
  kind: 'bias_a' | 'bias_b' | 'balance' | 'wrong'
  text: string
}

const props = defineProps<{
  options?: Record<string, unknown>
}>()

const emit = defineEmits<{
  finish: [result: { won: boolean; wrong: number; bias_a: number; bias_b: number; balanced: boolean }]
}>()

const chars = computed<CharPairItem[]>(() => {
  const raw = props.options?.chars
  if (Array.isArray(raw) && raw.length >= 2) {
    return raw.slice(0, 2).map((c) => {
      const obj = c as { id?: unknown; name?: unknown }
      return { id: String(obj.id ?? ''), name: String(obj.name ?? obj.id ?? '') }
    })
  }
  return [
    { id: 'reimu', name: '博丽灵梦' },
    { id: 'marisa', name: '雾雨魔理沙' },
  ]
})

const timeLimitMs = computed(() => {
  const v = Number(props.options?.time_limit_ms ?? 6000)
  return Number.isFinite(v) && v >= 2500 ? v : 6000
})

const settings = useSettingsStore()
const timerEnabled = computed(() => settings.qteTimerEnabled)

const stateLabel = computed(() => {
  const s = String(props.options?.state ?? 'wary')
  return s === 'tolerant' ? '默许' : s === 'harmonious' ? '融洽' : '警惕'
})

const rounds = computed(() => {
  const [a, b] = chars.value
  return [
    {
      prompt: `${a.name}与${b.name}同时盯着床铺与你：为什么今晚两个人都没回去？`,
      options: [
        { kind: 'balance' as const, text: '先别站着吹风，大家坐下喝口热茶' },
        { kind: 'bias_a' as const, text: `其实主要还是想多陪陪${a.name}` },
        { kind: 'bias_b' as const, text: `主要是担心${b.name}一个人走夜路` },
        { kind: 'wrong' as const, text: '反正床够大，你们自己商量着办吧' },
      ],
    },
    {
      prompt: `${b.name}抱起手臂追问：枕头只有两只，你打算怎么安排？`,
      options: [
        { kind: 'balance' as const, text: '我睡外侧守夜，你们两个靠里边休息' },
        { kind: 'bias_a' as const, text: `把里侧留给${a.name}，她今天辛苦了` },
        { kind: 'bias_b' as const, text: `先照顾${b.name}休息，她路途远些` },
        { kind: 'wrong' as const, text: '要不猜拳决定谁睡地板？' },
      ],
    },
    {
      prompt: `灯快熄了，${a.name}伸手搭在门栓上：最后给你一次开口的机会。`,
      options: [
        { kind: 'balance' as const, text: '明天一起早起吃早饭，今晚安心睡下' },
        { kind: 'bias_a' as const, text: `拉住${a.name}的手腕留她下来` },
        { kind: 'bias_b' as const, text: `拍拍${b.name}的肩请她先躺下` },
        { kind: 'wrong' as const, text: '别吵了，我困得要命先睡了' },
      ],
    },
  ]
})

const step = ref(0)
const remainMs = ref(timeLimitMs.value)
const wrong = ref(0)
const biasA = ref(0)
const biasB = ref(0)
const settled = ref(false)
const shuffledRounds = ref<QteOption[][]>([])
let timer: ReturnType<typeof setInterval> | null = null

function shuffleList<T>(arr: T[]): T[] {
  const copy = [...arr]
  for (let i = copy.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[copy[i], copy[j]] = [copy[j], copy[i]]
  }
  return copy
}

function rebuildShuffled(): void {
  shuffledRounds.value = rounds.value.map((r) => shuffleList(r.options))
}

watch(rounds, rebuildShuffled, { immediate: true })

const currentOptions = computed<QteOption[]>(() => shuffledRounds.value[step.value] ?? [])

const progressPct = computed(() =>
  Math.max(0, Math.min(100, (remainMs.value / timeLimitMs.value) * 100)),
)

function stopTimer(): void {
  if (timer) {
    clearInterval(timer)
    timer = null
  }
}

function finishGame(): void {
  if (settled.value) return
  settled.value = true
  stopTimer()
  emit('finish', {
    won: wrong.value === 0,
    wrong: wrong.value,
    bias_a: biasA.value,
    bias_b: biasB.value,
    balanced: wrong.value === 0 && biasA.value === biasB.value,
  })
}

function nextRound(): void {
  if (step.value + 1 >= rounds.value.length) {
    finishGame()
    return
  }
  step.value++
  remainMs.value = timeLimitMs.value
}

function pick(opt: QteOption): void {
  if (settled.value) return
  if (opt.kind === 'bias_a') biasA.value++
  else if (opt.kind === 'bias_b') biasB.value++
  else if (opt.kind === 'wrong') wrong.value++
  nextRound()
}

onMounted(() => {
  remainMs.value = timeLimitMs.value
  if (!timerEnabled.value) return
  timer = setInterval(() => {
    if (settled.value || !timerEnabled.value) return
    remainMs.value -= 100
    if (remainMs.value <= 0) {
      wrong.value++
      nextRound()
    }
  }, 100)
})

onUnmounted(() => {
  stopTimer()
})
</script>

<template>
  <div class="qte-backdrop">
    <div class="qte-card">
      <header class="qte-head">
        <span class="badge">修罗场应对 · 第 {{ step + 1 }}/{{ rounds.length }} 轮</span>
        <span class="meta">当前关系：{{ stateLabel }}</span>
      </header>

      <div v-if="timerEnabled" class="timer-track">
        <div class="timer-fill" :style="{ width: `${progressPct}%` }" />
      </div>
      <div v-else class="timer-off">不限时模式（可在设置中开启 QTE 限时）</div>

      <p class="prompt">{{ rounds[step]?.prompt }}</p>

      <div class="options">
        <button
          v-for="(opt, idx) in currentOptions"
          :key="`${step}-${idx}-${opt.kind}`"
          class="opt-btn"
          @click="pick(opt)"
        >
          {{ opt.text }}
        </button>
      </div>

      <p class="tip">
        {{ timerEnabled
          ? '提示：均衡安抚可积累容忍度；明显偏心会只留一人；失言或超时将耗损体力。'
          : '提示：均衡安抚可积累容忍度；明显偏心会只留一人；失言将耗损体力。' }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.qte-backdrop {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: rgba(8, 10, 14, 0.88);
  backdrop-filter: blur(4px);
}
.qte-card {
  width: min(560px, 92vw);
  padding: 24px 26px;
  background: #131820;
  border: 1px solid #b06a8f;
  border-radius: 12px;
  font-family: var(--font-mono);
  display: flex;
  flex-direction: column;
  gap: 14px;
  box-shadow: 0 18px 40px rgba(0, 0, 0, 0.55);
}
.qte-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  font-size: 12px;
}
.badge {
  color: #e89ac8;
  letter-spacing: 0.08em;
}
.meta {
  color: var(--fg-dim);
}
.timer-track {
  height: 6px;
  background: #232a35;
  border-radius: 999px;
  overflow: hidden;
}
.timer-fill {
  height: 100%;
  background: linear-gradient(90deg, #e07a6a, #e89ac8);
  transition: width 0.09s linear;
}
.timer-off {
  font-size: 12px;
  color: var(--fg-dim);
}
.prompt {
  margin: 4px 0;
  font-size: 14px;
  line-height: 1.7;
  color: var(--fg);
}
.options {
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.opt-btn {
  padding: 11px 14px;
  text-align: left;
  background: #1b222c;
  border: 1px solid var(--border);
  border-radius: 7px;
  color: var(--fg);
  font-family: var(--font-mono);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.14s ease;
}
.opt-btn:hover {
  border-color: #e89ac8;
  color: #f3b8d8;
  transform: translateX(3px);
}
.tip {
  margin: 2px 0 0;
  font-size: 11px;
  color: var(--fg-dim);
  line-height: 1.5;
}
</style>
