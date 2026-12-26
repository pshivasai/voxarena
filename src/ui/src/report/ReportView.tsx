import { useCallback, useEffect, useState } from 'react'

import { generateReport, getSession } from '../arena/api'
import type { Report, SessionDetail } from '../arena/types'
import { HUMAN_ID, MODERATOR_ID } from '../arena/types'

interface Props {
  sessionId: string
  onBack: () => void
}

const AGENT_METRIC_LABELS: Record<string, string> = {
  relevance: 'Relevance',
  position_consistency: 'Stayed on position',
  personality_adherence: 'Stayed in character',
  reasoning: 'Reasoning',
  participation: 'Participation',
  responsiveness: 'Responsiveness',
}

function ScoreBar({ score }: { score: number }) {
  return (
    <div className="score-bar" aria-label={`${score} out of 10`}>
      <div className="score-fill" style={{ width: `${score * 10}%` }} />
    </div>
  )
}

export function ReportView({ sessionId, onBack }: Props) {
  const [session, setSession] = useState<SessionDetail | null>(null)
  const [report, setReport] = useState<Report | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const fetchAll = useCallback(
    (regenerate: boolean) => Promise.all([getSession(sessionId), generateReport(sessionId, regenerate)]),
    [sessionId],
  )

  const show = useCallback(([detail, result]: [SessionDetail, Report]) => {
    setSession(detail)
    setReport(result)
  }, [])

  const fail = useCallback((e: unknown) => {
    setError(e instanceof Error ? e.message : 'Could not load the report.')
  }, [])

  useEffect(() => {
    let current = true
    fetchAll(false)
      .then((data) => current && show(data))
      .catch((e: unknown) => current && fail(e))
      .finally(() => current && setLoading(false))
    return () => {
      current = false
    }
  }, [fetchAll, show, fail])

  const reload = (regenerate: boolean) => {
    setLoading(true)
    setError(null)
    fetchAll(regenerate)
      .then(show)
      .catch(fail)
      .finally(() => setLoading(false))
  }

  if (loading) {
    return (
      <section className="report">
        <p className="eyebrow">Report</p>
        <h2>Analysing your discussion…</h2>
        <p className="hint">This takes about 10–30 seconds.</p>
      </section>
    )
  }
  if (error || !report || !session) {
    return (
      <section className="report">
        <p className="notice">{error ?? 'Report unavailable.'}</p>
        <button onClick={() => reload(false)}>Try again</button> <button onClick={onBack}>Back</button>
      </section>
    )
  }

  const names: Record<string, string> = {
    [HUMAN_ID]: session.config.user_name,
    [MODERATOR_ID]: 'Moderator',
    ...Object.fromEntries(session.config.agents.map((a) => [a.id, a.name])),
  }

  return (
    <section className="report">
      <header className="arena-header">
        <div>
          <p className="eyebrow">Report · {new Date(session.created_at).toLocaleString()}</p>
          <h2>{session.config.topic.title}</h2>
        </div>
        {report.overall_score !== null && (
          <div className="overall">
            <span className="overall-score">{report.overall_score.toFixed(1)}</span>
            <span className="hint">/ 10</span>
          </div>
        )}
      </header>

      <p className="summary">{report.summary}</p>
      {!report.ai_available && report.overall_score === null && (
        <button onClick={() => reload(true)}>Generate the AI evaluation again</button>
      )}

      {(report.strengths.length > 0 || report.improvements.length > 0) && (
        <div className="two-col">
          <div>
            <h3>Strengths</h3>
            <ul>{report.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul>
          </div>
          <div>
            <h3>To improve</h3>
            <ul>{report.improvements.map((s, i) => <li key={i}>{s}</li>)}</ul>
          </div>
        </div>
      )}

      {report.metrics.length > 0 && <h3>Your scores</h3>}
      <div className="metrics">
        {report.metrics.map((m) => (
          <article key={m.key} className="metric">
            <div className="metric-head">
              <strong>{m.label}</strong>
              <span>{m.score}/10</span>
            </div>
            <ScoreBar score={m.score} />
            <p>{m.explanation}</p>
            {m.evidence.map((e, i) => (
              <blockquote key={i}>“{e.quote}”</blockquote>
            ))}
            <p className="suggestion">Tip: {m.suggestion}</p>
          </article>
        ))}
      </div>

      {report.ranking.length > 0 && (
        <>
          <h3>Ranking</h3>
          <ol className="ranking">
            {report.ranking.map((r) => (
              <li key={r.participant_id} className={r.participant_id === HUMAN_ID ? 'me' : ''}>
                <strong>{r.name}</strong> · {r.score.toFixed(1)} — {r.reason}
              </li>
            ))}
          </ol>
        </>
      )}

      <h3>Measured stats</h3>
      <table className="stats">
        <thead>
          <tr>
            <th>Participant</th><th>Turns</th><th>Talk time</th><th>Share</th><th>Words/min</th>
            <th>Fillers</th><th>Interrupted others</th><th>Was interrupted</th>
          </tr>
        </thead>
        <tbody>
          {report.stats.map((s) => (
            <tr key={s.participant_id} className={s.participant_id === HUMAN_ID ? 'me' : ''}>
              <td>{s.name}{s.spoke_first ? ' (opened)' : ''}</td>
              <td>{s.turns}</td>
              <td>{Math.round(s.talk_time_s)} s</td>
              <td>{Math.round(s.talk_share * 100)}%</td>
              <td>{Math.round(s.words_per_minute)}</td>
              <td>{s.filler_count}</td>
              <td>{s.interruptions_made}</td>
              <td>{s.times_interrupted}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {report.agent_reviews.length > 0 && (
        <>
          <h3>How the AI participants did</h3>
          <div className="metrics">
            {report.agent_reviews.map((a) => (
              <article key={a.agent_id} className="metric">
                <strong>{a.name}</strong>
                <p className="hint">{a.note}</p>
                <ul className="agent-scores">
                  {Object.entries(a.scores).map(([k, v]) => (
                    <li key={k}>{AGENT_METRIC_LABELS[k] ?? k}: {v}/10</li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        </>
      )}

      <h3>Transcript</h3>
      <div className="transcript">
        {session.transcript.length === 0 && <p className="hint">No transcript recorded.</p>}
        {session.transcript.map((u, i) => (
          <p key={i} className={u.speaker_id === HUMAN_ID ? 'line me' : 'line'}>
            <strong>{names[u.speaker_id] ?? u.speaker_id}:</strong> {u.text}
            {u.interrupted && <em> (cut off)</em>}
          </p>
        ))}
      </div>

      <div className="controls">
        <button onClick={onBack}>Back</button>
      </div>
    </section>
  )
}
