/**
 * 音频播放 —— 处理引擎推送的 audio.* 消息（HTMLAudioElement）
 * 素材缺失（404）或浏览器自动播放限制时静默忽略，不影响游戏。
 */
import { wsClient } from './ws/client'
import { useSettingsStore } from './stores/settings'
import { ASSET_BASE } from './stores/game'

let bgm: HTMLAudioElement | null = null
const sfxPool: HTMLAudioElement[] = []

/** 素材后缀按优先级回退：子代理产出的音频可能是 wav/ogg，不强制先转 mp3。 */
const AUDIO_EXTS = ['mp3', 'wav', 'ogg']

function stopBgm(): void {
  if (bgm) {
    bgm.pause()
    bgm = null
  }
}

/** 依次尝试 mp3 → wav → ogg；全部失败（404）时静默。 */
function createAudio(kind: 'music' | 'sfx', name: string): HTMLAudioElement {
  const audio = new Audio()
  let idx = 0
  const tryNext = (): void => {
    if (idx >= AUDIO_EXTS.length) return
    audio.src = `${ASSET_BASE}/audio/${kind}/${name}.${AUDIO_EXTS[idx++]}`
    audio.play().catch(() => { /* 404 或自动播放限制 */ })
  }
  audio.addEventListener('error', tryNext)
  tryNext()
  return audio
}

export function initAudioHandlers(): void {
  wsClient.on('audio.music_play', (m) => {
    const p = (m.payload ?? {}) as { name?: string; volume?: number; loop?: boolean }
    if (!p.name) return
    stopBgm()
    const settings = useSettingsStore()
    const audio = createAudio('music', p.name)
    audio.loop = !!p.loop
    audio.volume = Math.max(0, Math.min(1, (p.volume ?? 0.8) * settings.musicVolume))
    bgm = audio
  })

  wsClient.on('audio.music_stop', () => {
    stopBgm()
  })

  wsClient.on('audio.sound_play', (m) => {
    const p = (m.payload ?? {}) as { name?: string; volume?: number }
    if (!p.name) return
    const settings = useSettingsStore()
    const audio = createAudio('sfx', p.name)
    audio.volume = Math.max(0, Math.min(1, (p.volume ?? 1) * settings.musicVolume))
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
