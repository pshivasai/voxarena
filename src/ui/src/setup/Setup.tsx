import { useEffect, useState } from 'react'

import { createSession, generateTopic, getOptions, type SessionCreated } from '../arena/api'
import type { AgentRequest, Options, Topic, TopicRequest } from '../arena/types'
import { AgentCard } from './AgentCard'

interface Props {
  onStart: (session: SessionCreated) => void
}

const DEFAULT_AGENTS: AgentRequest[] = [
  { preset: 'intermediate', aggression: 0.6, personality: 'assertive', stance: 'oppose_user' },
  { preset: 'beginner', aggression: 0.2, personality: 'passive', stance: 'support_user' },
]

const NEW_AGENT: AgentRequest = { preset: 'advanced', aggression: 0.8, personality: 'aggressive', stance: 'oppose_user' }

const DIFFICULTIES: TopicRequest['difficulty'][] = ['easy', 'medium', 'hard']

export function Setup({ onStart }: Props) {
  const [options, setOptions] = useState<Options | null>(null)
  const [name, setName] = useState('')
  const [mode, setMode] = useState<'generate' | 'custom'>('generate')
  const [category, setCategory] = useState('')
  const [difficulty, setDifficulty] = useState<TopicRequest['difficulty']>('medium')
  const [kind, setKind] = useState<Topic['kind']>('binary')
  const [generated, setGenerated] = useState<Topic | null>(null)
  const [generating, setGenerating] = useState(false)
  const [customTitle, setCustomTitle] = useState('')
  const [duration, setDuration] = useState<5 | 10>(5)
  const [userStance, setUserStance] = useState<'for' | 'against'>('for')
  const [agents, setAgents] = useState<AgentRequest[]>(DEFAULT_AGENTS)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getOptions()
      .then((o) => {
        setOptions(o)
        setCategory(o.categories[0]?.id ?? '')
      })
      .catch(() => setError('Could not reach the server. Is the backend running?'))
  }, [])

  const topic: Topic | null =
    mode === 'generate'
      ? generated
      : customTitle.trim().length >= 5
        ? { title: customTitle.trim(), category: 'custom', kind }
        : null
  const binary = (topic?.kind ?? kind) === 'binary'
  const nobodyDisagrees = binary && agents.every((a) => a.stance === 'support_user')

  async function generate() {
    setGenerating(true)
    setError(null)
    try {
      setGenerated(await generateTopic({ category, difficulty, kind }))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not generate a topic.')
    } finally {
      setGenerating(false)
    }
  }

  async function start() {
    if (!topic) return
    setStarting(true)
    setError(null)
    try {
      onStart(
        await createSession({
          topic,
          duration_minutes: duration,
          user_stance: binary ? userStance : 'independent',
          user_name: name.trim() || 'Guest',
          agents,
        }),
      )
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not start the discussion.')
      setStarting(false)
    }
  }

  if (!options) return error ? <p className="notice">{error}</p> : <p className="hint">Loading…</p>

  return (
    <div className="setup">
      <label className="field">
        Your name
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Priya" maxLength={40} />
      </label>

      <section className="setup-section">
        <h3>1 · Topic</h3>
        <div className="tabs" role="tablist">
          <button role="tab" aria-selected={mode === 'generate'} className={mode === 'generate' ? 'tab active' : 'tab'} onClick={() => setMode('generate')}>
            Generate one
          </button>
          <button role="tab" aria-selected={mode === 'custom'} className={mode === 'custom' ? 'tab active' : 'tab'} onClick={() => setMode('custom')}>
            Write my own
          </button>
        </div>

        <div className="row">
          <label className="field">
            Format
            <select
              value={kind}
              onChange={(e) => {
                setKind(e.target.value as Topic['kind'])
                setGenerated(null)
              }}
            >
              <option value="binary">Debate (for or against)</option>
              <option value="open">Open discussion</option>
            </select>
          </label>
          {mode === 'generate' && (
            <>
              <label className="field">
                Category
                <select value={category} onChange={(e) => setCategory(e.target.value)}>
                  {options.categories.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
                </select>
              </label>
              <label className="field">
                Difficulty
                <select value={difficulty} onChange={(e) => setDifficulty(e.target.value as TopicRequest['difficulty'])}>
                  {DIFFICULTIES.map((d) => <option key={d} value={d}>{d[0].toUpperCase() + d.slice(1)}</option>)}
                </select>
              </label>
            </>
          )}
        </div>

        {mode === 'generate' ? (
          <div className="topic-box">
            {generated ? <p className="topic-title">“{generated.title}”</p> : <p className="hint">No topic yet.</p>}
            <button onClick={() => void generate()} disabled={generating}>
              {generating ? 'Generating…' : generated ? 'Another one' : 'Generate topic'}
            </button>
          </div>
        ) : (
          <label className="field">
            {kind === 'binary' ? 'Statement to debate' : 'Question or theme'}
            <input
              value={customTitle}
              onChange={(e) => setCustomTitle(e.target.value)}
              maxLength={200}
              placeholder={kind === 'binary' ? 'e.g. Remote work is better than office work' : 'e.g. What makes a great leader?'}
            />
          </label>
        )}
      </section>

      <section className="setup-section">
        <h3>2 · Format</h3>
        <div className="row">
          <label className="field">
            Duration
            <select value={duration} onChange={(e) => setDuration(Number(e.target.value) as 5 | 10)}>
              {options.durations.map((d) => <option key={d} value={d}>{d} minutes</option>)}
            </select>
          </label>
          {binary ? (
            <label className="field">
              Your side
              <select value={userStance} onChange={(e) => setUserStance(e.target.value as 'for' | 'against')}>
                <option value="for">For the statement</option>
                <option value="against">Against the statement</option>
              </select>
            </label>
          ) : (
            <p className="hint">Open discussion: everyone brings their own view.</p>
          )}
        </div>
      </section>

      <section className="setup-section">
        <h3>3 · AI participants</h3>
        <div className="agent-grid">
          {agents.map((agent, i) => (
            <AgentCard
              key={i}
              index={i}
              agent={agent}
              presets={options.presets}
              personalities={options.personalities}
              showStance={binary}
              onChange={(next) => setAgents(agents.map((a, j) => (j === i ? next : a)))}
              onRemove={agents.length > 1 ? () => setAgents(agents.filter((_, j) => j !== i)) : undefined}
            />
          ))}
          {agents.length < options.max_agents && (
            <button className="add-agent" onClick={() => setAgents([...agents, NEW_AGENT])}>
              + Add participant
            </button>
          )}
        </div>
        {nobodyDisagrees && <p className="notice">At least one participant should disagree with you.</p>}
      </section>

      <div className="controls">
        <button className="primary" onClick={() => void start()} disabled={!topic || nobodyDisagrees || starting}>
          {starting ? 'Starting…' : 'Start discussion'}
        </button>
        {!topic && <span className="hint">{mode === 'generate' ? 'Generate a topic first.' : 'Write a topic first.'}</span>}
      </div>
      {error && <p className="notice">{error}</p>}
    </div>
  )
}
