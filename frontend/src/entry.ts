export interface Invitation {
  code: string
  key: string
}

export interface InvitationDetails {
  name: string
  has_password: boolean
}

export function readInvitation(url = new URL(window.location.href)): Invitation | null {
  const code = url.searchParams.get('room')?.trim().toLowerCase() ?? ''
  if (!/^[a-z0-9]{6}$/.test(code)) return null
  return { code, key: new URLSearchParams(url.hash.slice(1)).get('guest') ?? '' }
}

export function classicHref(invitation: Invitation | null): string {
  const target = new URL('/', window.location.origin)
  if (invitation) target.searchParams.set('room', invitation.code)
  if (invitation?.key) target.hash = new URLSearchParams({ guest: invitation.key }).toString()
  return target.pathname + target.search + target.hash
}

export async function request<T>(path: string, body?: object, token?: string): Promise<T> {
  const response = await fetch(path, {
    method: body ? 'POST' : 'GET',
    headers: {
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: 'Bearer ' + token } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  }).catch(() => {
    throw new RequestError('暂时连不上游戏，请稍后重试。', 0)
  })
  const result = await response.json().catch(() => null)
  if (!response.ok || result === null) {
    const message = typeof result?.detail === 'string' ? result.detail : '暂时连不上游戏，请稍后重试。'
    throw new RequestError(message, response.status)
  }
  return result as T
}

export class RequestError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}
