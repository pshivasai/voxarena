import { useEffect, useRef } from 'react'

import type { SessionConfig } from './types'
import { HUMAN_ID, MODERATOR_ID } from './types'
import { useArena } from './useArena'

interface Props {
  sessionId: string
  config: SessionConfig
  onLeave: () => void
  onReport: () => void
}

function formatTime(seconds: number | null): string {
  if (seconds === null) return '--:--'
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  return `${m}:${s.toString().padStart(2, '0')}`
}

export function Arena({ sessionId, config, onLeave, onReport }: Props) {
  const { state, start, toggleMic, end } = useArena(sessionId)
  const names: Record<string, string> = {
    [HUMAN_ID]: config.user_name,
    [MODERATOR_ID]: 'Moderator',
    ...Object.fromEntries(config.agents.map((a) => [a.id, a.name])),
  }
  const people = [
    { id: MODERATOR_ID, detail: 'Moderator' },
    { id: HUMAN_ID, detail: `You · ${config.user_stance}` },
    ...config.agents.map((a) => ({ id: a.id, detail: `${a.preset} · ${a.personality} · ${a.stance}` })),
  ]
  const bottom = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // Block body on purpose: scrollIntoView returns a Promise in newer browsers, and an
    // effect must return nothing or a cleanup function.
    bottom.current?.scrollIntoView({ behavior: 'smooth' })
  }, [state.transcript, state.partial])

  return (
    <section className="arena">
      <header className="arena-header">
        <div>
          <p className="eyebrow">Group discussion</p>
          <h2>{config.topic.title}</h2>
        </div>
        <div className="timer" aria-label="Time remaining">{formatTime(state.remaining)}</div>
      </header>

      <ul className="participants">
        {people.map((p) => {
          const speaking = state.speaking === p.id || (p.id === HUMAN_ID && state.floor === HUMAN_ID)
          return (
            <li key={p.id} className={`participant${speaking ? ' speaking' : ''}`}>
              <span className="avatar">{names[p.id][0]}</span>
              <span className="name">{names[p.id]}</span>
              <span className="detail">{p.detail}</span>
            </li>
          )
        })}
      </ul>

      <div className="controls">
        {state.status === 'ready' && (
          <button className="primary" onClick={() => void start()}>Enter the arena</button>
        )}
        {state.status === 'connecting' && <span>Connecting…</span>}
        {state.status === 'live' && (
          <>
            <button className={state.micOn ? 'mic on' : 'mic'} onClick={() => void toggleMic()}>
              {state.micOn ? 'Mic on · click to mute' : 'Mic off · click to speak'}
            </button>
            <button onClick={end}>End discussion</button>
          </>
        )}
        {state.status === 'ended' && (
          <>
            <span>Discussion ended ({state.endReason?.replace('_', ' ')}).</span>
            <button className="primary" onClick={onReport}>View report</button>
            <button onClick={onLeave}>Back</button>
          </>
        )}
      </div>
      {state.status === 'live' && <p className="hint">Use headphones so the mic doesn't pick up the other voices.</p>}
      {state.notices.map((n, i) => <p key={i} className="notice">{n}</p>)}

      <div className="transcript">
        {state.transcript.filter(Boolean).map((u, i) => (
          <p key={i} className={u.speaker_id === HUMAN_ID ? 'line me' : 'line'}>
            <strong>{names[u.speaker_id] ?? u.speaker_id}:</strong> {u.text}
            {u.interrupted && <em> (cut off)</em>}
          </p>
        ))}
        {state.partial && (
          <p className="line me partial">
            <strong>{config.user_name}:</strong> {state.partial}…
          </p>
        )}
        <div ref={bottom} />
      </div>
    </section>
  )
}
