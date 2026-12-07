/**
 * 客户端设置（纯前端偏好，localStorage 持久化）
 */
import { defineStore } from 'pinia'

export interface Settings {
  /** 逐字打印速度（每字毫秒数） */
  textSpeed: number
  /** 自动播放时每行播完后的停顿（毫秒），让读者看完再翻下一行 */
  lineDelay: number
  /** 是否启用逐字打印 */
  typewriterEnabled: boolean
  /** 正文字号 */
  fontSize: 'small' | 'medium' | 'large'
  /** 音乐音量 0-1 */
  musicVolume: number
  /** 是否开启 QTE 限时倒计时 */
  qteTimerEnabled: boolean
  /** 每日最大早安事件触发数量（0 = 不限） */
  maxMorningEvents: number
}

const STORAGE_KEY = 'etera-settings'

export const DEFAULT_SETTINGS: Settings = {
  textSpeed: 18,
  lineDelay: 600,
  typewriterEnabled: true,
  fontSize: 'medium',
  musicVolume: 0.8,
  qteTimerEnabled: true,
  maxMorningEvents: 2,
}

function load(): Settings {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { ...DEFAULT_SETTINGS }
    return { ...DEFAULT_SETTINGS, ...(JSON.parse(raw) as Partial<Settings>) }
  } catch {
    return { ...DEFAULT_SETTINGS }
  }
}

export const useSettingsStore = defineStore('settings', {
  state: (): Settings => load(),

  actions: {
    set<K extends keyof Settings>(key: K, value: Settings[K]): void {
      this.$patch({ [key]: value } as Partial<Settings>)
      this.persist()
    },

    reset(): void {
      Object.assign(this, { ...DEFAULT_SETTINGS })
      this.persist()
    },

    persist(): void {
      try {
        localStorage.setItem(STORAGE_KEY, JSON.stringify({
          textSpeed: this.textSpeed,
          lineDelay: this.lineDelay,
          typewriterEnabled: this.typewriterEnabled,
          fontSize: this.fontSize,
          musicVolume: this.musicVolume,
          qteTimerEnabled: this.qteTimerEnabled,
          maxMorningEvents: this.maxMorningEvents,
        }))
      } catch {
        // localStorage 不可用时静默
      }
    },
  },
})
