import type { AgentRequest, Option } from '../arena/types'

const PRESET_HINTS: Record<string, string> = {
  beginner: 'Basic arguments, a little unsure',
  intermediate: 'Sensible points, balanced',
  advanced: 'Data, examples, sharp rebuttals',
}

const STANCES: { id: AgentRequest['stance']; label: string }[] = [
  { id: 'oppose_user', label: 'Disagrees with you' },
  { id: 'support_user', label: 'Agrees with you' },
  { id: 'independent', label: 'Let the AI decide' },
]

interface Props {
  index: number
  agent: AgentRequest
  presets: Option[]
  personalities: Option[]
  showStance: boolean
  onChange: (agent: AgentRequest) => void
  onRemove?: () => void
}

export function AgentCard({ index, agent, presets, personalities, showStance, onChange, onRemove }: Props) {
  const set = <K extends keyof AgentRequest>(key: K, value: AgentRequest[K]) => onChange({ ...agent, [key]: value })
  return (
    <article className="agent-card">
      <div className="agent-card-head">
        <strong>Participant {index + 1}</strong>
        {onRemove && (
          <button className="link" onClick={onRemove} aria-label={`Remove participant ${index + 1}`}>
            Remove
          </button>
        )}
      </div>

      <label>
        Level
        <select value={agent.preset} onChange={(e) => set('preset', e.target.value as AgentRequest['preset'])}>
          {presets.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
        <span className="hint">{PRESET_HINTS[agent.preset]}</span>
      </label>

      <label>
        Personality
        <select
          value={agent.personality}
          onChange={(e) => set('personality', e.target.value as AgentRequest['personality'])}
        >
          {personalities.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
        </select>
      </label>

      <label>
        Aggression · {Math.round(agent.aggression * 100)}%
        <input
          type="range"
          min={0}
          max={1}
          step={0.1}
          value={agent.aggression}
          onChange={(e) => set('aggression', Number(e.target.value))}
        />
        <span className="range-ends"><span>Calm</span><span>Confrontational</span></span>
      </label>

      {showStance && (
        <label>
          Position
          <select value={agent.stance} onChange={(e) => set('stance', e.target.value as AgentRequest['stance'])}>
            {STANCES.map((s) => <option key={s.id} value={s.id}>{s.label}</option>)}
          </select>
        </label>
      )}
    </article>
  )
}
