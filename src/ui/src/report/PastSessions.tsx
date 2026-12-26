import { useEffect, useState } from 'react'

import { listSessions } from '../arena/api'
import type { SessionSummary } from '../arena/types'

interface Props {
  onOpen: (sessionId: string) => void
}

export function PastSessions({ onOpen }: Props) {
  const [sessions, setSessions] = useState<SessionSummary[] | null>(null)

  useEffect(() => {
    listSessions()
      .then((all) => setSessions(all.filter((s) => s.ended_reason !== null)))
      .catch(() => setSessions([]))
  }, [])

  if (!sessions || sessions.length === 0) return null
  return (
    <section className="past">
      <h3>Past sessions</h3>
      <ul>
        {sessions.map((s) => (
          <li key={s.session_id}>
            <button className="past-item" onClick={() => onOpen(s.session_id)}>
              <span className="past-topic">{s.topic}</span>
              <span className="hint">
                {new Date(s.created_at).toLocaleString()} · {s.duration_minutes} min
                {s.overall_score !== null ? ` · ${s.overall_score.toFixed(1)}/10` : ' · no report yet'}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
