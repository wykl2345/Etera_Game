/**
 * 音频播放 —— 处理引擎推送的 audio.* 消息（HTMLAudioElement）
 *
 * 四个要点：
 * 1. 素材后缀按 mp3 → wav → ogg 回退（子代理产出的音频可能是 wav/ogg）。
 * 2. BGM 按曲名去重：同一首重复下发不重头播（移动/进 Hub 会重复推）。
 * 3. 浏览器自动播放限制：被拦时不静默丢弃，挂到下一次点击/按键再试。
 * 4. 素材缺失（404）或全部失败时静默忽略，不影响游戏。
 */
import { wsClient } from './ws/client'
import { useSettingsStore } from './stores/settings'
import { ASSET_BASE } from './stores/game'

/** 素材后缀按优先级回退 */
const AUDIO_EXTS = ['mp3', 'wav', 'ogg']

let bgm: HTMLAudioElement | null = null
let bgmName: string | null = null
/** 被自动播放策略拦下后的重试动作（等下一次用户手势） */
let pendingPlay: (() => void) | null = null
let unlockInstalled = false
const sfxPool: HTMLAudioElement[] = []

function clampVolume(v: number): number {
  return Math.max(0, Math.min(1, v))
}

function musicVolume(): number {
  return useSettingsStore().musicVolume
}

/** 等用户下一次点击/按键时再试一次被拦下的播放 */
function installUnlock(): void {
  if (unlockInstalled) return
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

/** 依次尝试 mp3 → wav → ogg；全部失败（404）时静默。 */
function playWithFallback(
  kind: 'music' | 'sfx',
  name: string,
  volume: number,
  loop: boolean,
): HTMLAudioElement {
  const audio = new Audio()
  audio.loop = loop
  audio.volume = clampVolume(volume)
  let idx = 0
  const tryNext = (): void => {
    if (idx >= AUDIO_EXTS.length) {
      // 三种后缀都放不出来：素材缺失或格式不支持，控制台留一行方便排查
      console.warn(`[audio] 无法播放 ${kind}/${name}（试过 ${AUDIO_EXTS.join('/')}）`)
      return
    }
    audio.src = `${ASSET_BASE}/audio/${kind}/${name}.${AUDIO_EXTS[idx++]}`
    audio.play().catch((err: unknown) => {
      // 404 会走 error 事件换下一个后缀；NotAllowedError 等一次用户手势
      if ((err as { name?: string } | null)?.name === 'NotAllowedError') {
        pendingPlay = () => {
          audio.play().catch(() => { /* 还是不行就算了 */ })
        }
        installUnlock()
      }
    })
  }
  audio.addEventListener('error', tryNext)
  tryNext()
  return audio
}

function stopBgm(): void {
  if (bgm) {
    bgm.pause()
    bgm = null
  }
  bgmName = null
  pendingPlay = null
}

/** 播放（或切换）BGM。同名曲目正在播时只调音量，不重头播。 */
function playMusic(name: string, volume: number, loop: boolean): void {
  const target = clampVolume(volume * musicVolume())
  if (bgm && bgmName === name) {
    bgm.volume = target
    if (bgm.paused) bgm.play().catch(() => { /* 拦截交给 playWithFallback */ })
    return
  }
  stopBgm()
  bgmName = name
  bgm = playWithFallback('music', name, volume * musicVolume(), loop)
}

export function initAudioHandlers(): void {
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
    const audio = playWithFallback('sfx', p.name, (p.volume ?? 1) * musicVolume(), false)
    sfxPool.push(audio)
    while (sfxPool.length > 8) {
      sfxPool.shift()?.pause()
    }
  })

  wsClient.on('audio.sound_stop', () => {
    sfxPool.forEach((a) => a.pause())
    sfxPool.length = 0
  })
}
