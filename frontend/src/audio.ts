/**
 * 音频播放 —— 处理引擎推送的 audio.* 消息（HTMLAudioElement）
 *
 * 五个要点：
 * 1. 素材后缀按 mp3 → wav → ogg 回退（产出的音频可能是 wav/ogg）。
 * 2. BGM 按曲名去重：同一首重复下发只更新音量，不重头播（移动/进 Hub 会重复推）。
 * 3. 实时音量联动：订阅 settingsStore.musicVolume，拖动设置页滑块立即生效。
 * 4. 取消防护：切歌/停止时注销旧元素的 error 监听并置 cancelled，防止异步 404 回退播成“幽灵音乐”。
 * 5. 浏览器自动播放限制：被拦时挂到下一次点击/按键再试；素材全部缺失时静默告警不影响游戏。
 */
import { wsClient } from './ws/client'
import { useSettingsStore } from './stores/settings'
import { ASSET_BASE } from './stores/game'

/** 素材后缀按优先级回退 */
const AUDIO_EXTS = ['mp3', 'wav', 'ogg']

interface PlaybackHandle {
  audio: HTMLAudioElement
  cancel: () => void
  retryPlay: () => void
}

let bgmHandle: PlaybackHandle | null = null
let bgmName: string | null = null
/** 当前 BGM 曲目自身音量（不含全局 settings.musicVolume 乘数） */
let bgmTrackVolume = 0.8
/** 被自动播放策略拦下后的重试动作（等下一次用户手势） */
let pendingPlay: (() => void) | null = null
let unlockInstalled = false
let subscribedSettings: object | null = null
const sfxPool: PlaybackHandle[] = []

function clampVolume(v: number): number {
  return Math.max(0, Math.min(1, v))
}

function musicVolume(): number {
  try {
    return useSettingsStore().musicVolume
  } catch {
    return 0.8
  }
}

/** 根据当前设置同步正在播放的 BGM 音量 */
export function syncBgmVolume(): void {
  if (bgmHandle) {
    bgmHandle.audio.volume = clampVolume(bgmTrackVolume * musicVolume())
  }
}

/** 仅供单测/调试读取当前 BGM 状态 */
export function getAudioDebugState(): { bgmName: string | null; volume: number | null; paused: boolean | null } {
  return {
    bgmName,
    volume: bgmHandle ? bgmHandle.audio.volume : null,
    paused: bgmHandle ? bgmHandle.audio.paused : null,
  }
}

/** 等用户下一次点击/按键时再试一次被拦下的播放 */
function installUnlock(): void {
  if (unlockInstalled || typeof window === 'undefined') return
  unlockInstalled = true
  const kick = (): void => {
    window.removeEventListener('pointerdown', kick, true)
    window.removeEventListener('keydown', kick, true)
    unlockInstalled = false
    const run = pendingPlay
    pendingPlay = null
    run?.()
  }
  window.addEventListener('pointerdown', kick, true)
  window.addEventListener('keydown', kick, true)
}

function scheduleUnlockRetry(audio: HTMLAudioElement, isCancelled: () => boolean): void {
  pendingPlay = () => {
    if (isCancelled()) return
    audio.play().catch((err: unknown) => {
      if ((err as { name?: string } | null)?.name === 'NotAllowedError') {
        scheduleUnlockRetry(audio, isCancelled)
      }
    })
  }
  installUnlock()
}

/** 依次尝试 mp3 → wav → ogg；支持 cancel 避免切歌后幽灵回退播放。 */
function playWithFallback(
  kind: 'music' | 'sfx',
  name: string,
  volume: number,
  loop: boolean,
): PlaybackHandle {
  const audio = new Audio()
  audio.loop = loop
  audio.preload = 'auto'
  audio.volume = clampVolume(volume)
  let idx = 0
  let cancelled = false

  const tryPlay = (): void => {
    if (cancelled) return
    audio.play().catch((err: unknown) => {
      if (cancelled) return
      // 404 会走 error 事件换下一个后缀；NotAllowedError 等一次用户手势
      if ((err as { name?: string } | null)?.name === 'NotAllowedError') {
        scheduleUnlockRetry(audio, () => cancelled)
      }
    })
  }

  const tryNext = (): void => {
    if (cancelled) return
    if (idx >= AUDIO_EXTS.length) {
      console.warn(`[audio] 无法播放 ${kind}/${name}（试过 ${AUDIO_EXTS.join('/')}）`)
      return
    }
    audio.src = `${ASSET_BASE}/audio/${kind}/${name}.${AUDIO_EXTS[idx++]}`
    tryPlay()
  }

  const cancel = (): void => {
    if (cancelled) return
    cancelled = true
    audio.removeEventListener('error', tryNext)
    audio.pause()
    audio.removeAttribute('src')
    try {
      audio.load()
    } catch {
      /* 测试环境可能未实现 load */
    }
  }

  audio.addEventListener('error', tryNext)
  tryNext()
  return { audio, cancel, retryPlay: tryPlay }
}

export function stopBgm(): void {
  if (bgmHandle) {
    bgmHandle.cancel()
    bgmHandle = null
  }
  bgmName = null
  pendingPlay = null
}

/** 播放（或切换）BGM。同名曲目正在播时只调音量，不重头播。 */
export function playMusic(name: string, volume = 0.7, loop = true): void {
  if (!name || typeof Audio === 'undefined') return
  bgmTrackVolume = volume
  const target = clampVolume(volume * musicVolume())
  if (bgmHandle && bgmName === name) {
    bgmHandle.audio.volume = target
    if (bgmHandle.audio.paused) bgmHandle.retryPlay()
    return
  }
  stopBgm()
  bgmName = name
  bgmHandle = playWithFallback('music', name, target, loop)
}

/** 播放一次 UI/场景短音效（供前端按钮/翻页/移动直接触发，无素材时静默） */
export function playSfx(name: string, volume = 0.65): void {
  if (!name || typeof Audio === 'undefined') return
  const handle = playWithFallback('sfx', name, volume * musicVolume(), false)
  sfxPool.push(handle)
  while (sfxPool.length > 8) {
    sfxPool.shift()?.cancel()
  }
}

function ensureVolumeWatcher(): void {
  try {
    const settings = useSettingsStore()
    // 每次 Pinia 实例变化（含单测重置）都重新绑定订阅，避免旧实例残留
    if (subscribedSettings === settings) return
    subscribedSettings = settings
    settings.$subscribe(() => {
      syncBgmVolume()
    })
  } catch {
    // Pinia 尚未挂载时延迟到下一次 initAudioHandlers 再订阅
  }
}

/**
 * 绑定全部 audio.* WS 处理器。
 * 必须由 gameStore.bindHandlers() 调用（保证 wsClient.clearHandlers() 之后重新注册）。
 */
export function initAudioHandlers(): void {
  ensureVolumeWatcher()

  wsClient.on('audio.music_play', (m) => {
    const p = (m.payload ?? {}) as { name?: string; volume?: number; loop?: boolean }
    if (!p.name) return
    playMusic(p.name, p.volume ?? 0.8, p.loop !== false)
  })

  wsClient.on('audio.music_stop', () => {
    stopBgm()
  })

  wsClient.on('audio.sound_play', (m) => {
    const p = (m.payload ?? {}) as { name?: string; volume?: number }
    if (!p.name) return
    const handle = playWithFallback('sfx', p.name, (p.volume ?? 1) * musicVolume(), false)
    sfxPool.push(handle)
    while (sfxPool.length > 8) {
      sfxPool.shift()?.cancel()
    }
  })

  wsClient.on('audio.sound_stop', () => {
    sfxPool.forEach((h) => h.cancel())
    sfxPool.length = 0
  })
}
