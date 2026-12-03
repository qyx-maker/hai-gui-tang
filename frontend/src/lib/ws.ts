/**
 * WS 客户端：/ws?token=...
 * 只负责连接、心跳、断线重连、消息转发；协议解释放在 store 里。
 */

type Handlers = {
  onMessage: (msg: any) => void
  onOpen?: () => void
  onClose?: (code: number) => void
}

export class GameSocket {
  private ws: WebSocket | null = null
  private retry = 0
  private pingTimer: number | null = null
  private reconnectTimer: number | null = null
  private closedByUs = false
  private opened = false

  constructor(
    private token: string,
    private handlers: Handlers,
    /** 打开后要立刻发的消息（enter / tutorial） */
    private hello: Record<string, unknown> | null = null,
  ) {}

  get connected() {
    return this.opened
  }

  connect() {
    this.closedByUs = false
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const ws = new WebSocket(`${proto}://${location.host}/ws?token=${encodeURIComponent(this.token)}`)
    this.ws = ws

    ws.onopen = () => {
      this.opened = true
      this.retry = 0
      if (this.hello) ws.send(JSON.stringify(this.hello))
      this.startedPing()
      this.handlers.onOpen?.()
    }

    ws.onmessage = (ev) => {
      if (this.ws !== ws) return
      let msg: any
      try {
        msg = JSON.parse(ev.data as string)
      } catch {
        return
      }
      if (msg?.type === 'pong') return
      this.handlers.onMessage(msg)
    }

    ws.onclose = (ev) => {
      if (this.ws !== ws) return
      this.opened = false
      this.stoppedPing()
      this.ws = null
      // 4002 = 账号在别处打开；4401 = 登录失效。这两个不重连。
      const fatal = ev.code === 4002 || ev.code === 4401 || ev.code === 4003
      this.handlers.onClose?.(ev.code)
      if (this.closedByUs || fatal) return
      this.retry += 1
      const delay = Math.min(8000, 800 * this.retry)
      this.reconnectTimer = window.setTimeout(() => {
        if (!this.closedByUs) this.connect()
      }, delay)
    }
  }

  send(payload: Record<string, unknown>) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN) return false
    this.ws.send(JSON.stringify(payload))
    return true
  }

  close() {
    this.closedByUs = true
    this.stoppedPing()
    if (this.reconnectTimer) window.clearTimeout(this.reconnectTimer)
    const ws = this.ws
    this.ws = null
    if (ws) {
      ws.onclose = null
      ws.onmessage = null
      try {
        ws.close()
      } catch {
        /* ignore */
      }
    }
  }

  private startedPing() {
    this.stoppedPing()
    this.pingTimer = window.setInterval(() => this.send({ type: 'ping' }), 25000)
  }

  private stoppedPing() {
    if (this.pingTimer) window.clearInterval(this.pingTimer)
    this.pingTimer = null
  }
}
