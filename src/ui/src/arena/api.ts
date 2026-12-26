import type {
  Options,
  Report,
  SessionConfig,
  SessionDetail,
  SessionRequest,
  SessionSummary,
  Topic,
  TopicRequest,
} from './types'

export interface SessionCreated {
  session_id: string
  config: SessionConfig
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  if (!res.ok) {
    const body = await res.json().catch(() => ({}))
    throw new Error(typeof body.detail === 'string' ? body.detail : `Request failed (${res.status})`)
  }
  return res.json() as Promise<T>
}

export function createSession(body: SessionRequest): Promise<SessionCreated> {
  return request('/api/sessions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function getOptions(): Promise<Options> {
  return request('/api/options')
}

export function generateTopic(body: TopicRequest): Promise<Topic> {
  return request('/api/topics/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export function listSessions(): Promise<SessionSummary[]> {
  return request('/api/sessions')
}

export function getSession(sessionId: string): Promise<SessionDetail> {
  return request(`/api/sessions/${sessionId}`)
}

/** Returns the saved report, generating it first if needed (can take 10-30 s). */
export function generateReport(sessionId: string, regenerate = false): Promise<Report> {
  return request(`/api/sessions/${sessionId}/report${regenerate ? '?regenerate=true' : ''}`, { method: 'POST' })
}

export function sessionSocketUrl(sessionId: string): string {
  const protocol = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${protocol}://${location.host}/ws/sessions/${sessionId}`
}
