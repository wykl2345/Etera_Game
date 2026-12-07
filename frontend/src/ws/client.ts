/**
 * WS 客户端 —— 协议见 docs/architecture.md §四
 * 支持断线退避自动重连与手动重连（TASK-011）。
 */
export interface WsMessage {
  type: string
  requestId?: string
  payload?: Record<string, unknown>
}

type MessageHandler = (msg: WsMessage) => void

export class WsClient {
  private ws: WebSocket | null = null
  private handlers = new Map<string, Set<MessageHandler>>()
  private connected = false
  private lastUrl = ''
  private autoReconnect = false
  private manualClose = false
  private shouldNotifyReconnect = false
  private reconnectAttempt = 0
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null

  get isConnected(): boolean {
    return this.connected
  }

  setAutoReconnect(enabled: boolean): void {
    this.autoReconnect = enabled
    if (!enabled && this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }
  }

  private scheduleReconnect(): void {
    if (!this.autoReconnect || this.manualClose || !this.lastUrl || this.reconnectTimer) return
    const delays = [1000, 2000, 4000]
    const delay = delays[Math.min(this.reconnectAttempt, delays.length - 1)]
    this.reconnectAttempt++
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null
      if (!this.autoReconnect || this.manualClose || this.connected) return
      this.connect(this.lastUrl).catch(() => {
        this.scheduleReconnect()
      })
    }, delay)
  }

  connect(url: string): Promise<void> {
    this.lastUrl = url
    this.manualClose = false
    this.clearReconnectTimer()
    return new Promise((resolve, reject) => {
      let settled = false
      const ws = new WebSocket(url)
      this.ws = ws
      ws.onopen = () => {
        if (this.ws !== ws) return
        this.connected = true
        this.reconnectAttempt = 0
        settled = true
        if (this.shouldNotifyReconnect) {
          this.shouldNotifyReconnect = false
          this.dispatch({ type: '__reconnected' })
        }
        resolve()
      }
      ws.onerror = (ev) => {
        if (!settled) {
          settled = true
          reject(new Error('WS 连接失败: ' + String(ev)))
        }
      }
      ws.onclose = () => {
        if (this.ws !== ws) return
        const wasConnected = this.connected
        this.connected = false
        if (!settled) {
          settled = true
          reject(new Error('WS 连接已关闭'))
        }
        if (wasConnected && !this.manualClose) {
          this.shouldNotifyReconnect = true
          this.dispatch({ type: '__connection_closed' })
          this.scheduleReconnect()
        }
      }
      ws.onmessage = (ev) => {
        try {
          this.dispatch(JSON.parse(ev.data as string) as WsMessage)
        } catch {
          console.warn('[ws] 非法消息', ev.data)
        }
      }
    })
  }

  reconnectNow(): Promise<void> {
    if (!this.lastUrl) return Promise.reject(new Error('无 WS 连接地址'))
    this.clearReconnectTimer()
    this.shouldNotifyReconnect = true
    return this.connect(this.lastUrl).catch((e) => {
      this.scheduleReconnect()
      throw e
    })
  }

  disconnect(): void {
    this.manualClose = true
    this.clearReconnectTimer()
    this.connected = false
    const ws = this.ws
    this.ws = null
    ws?.close()
  }

  /** 注册某类型消息处理器 */
  on(type: string, handler: MessageHandler): () => void {
    if (!this.handlers.has(type)) this.handlers.set(type, new Set())
    this.handlers.get(type)!.add(handler)
    return () => this.handlers.get(type)?.delete(handler)
  }

  /**
   * 清空所有处理器。
   */
  clearHandlers(): void {
    this.handlers.clear()
  }

  /** 发送消息（未连接时丢弃并告警） */
  send(msg: WsMessage): void {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) {
      console.warn('[ws] 未连接，消息丢弃', msg.type)
      return
    }
    this.ws.send(JSON.stringify(msg))
  }

  private dispatch(msg: WsMessage): void {
    this.handlers.get(msg.type)?.forEach((h) => {
      try {
        h(msg)
      } catch (e) {
        console.error('[ws] 处理器异常', msg.type, e)
      }
    })
  }
}

export const wsClient = new WsClient()
