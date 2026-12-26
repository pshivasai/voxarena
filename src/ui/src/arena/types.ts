// Mirrors src/shared/protocol.py and the session API (see docs/engineering/API_SPEC.md).

export type Stance = 'for' | 'against' | 'independent'

export interface Topic {
  title: string
  category: string
  kind: 'binary' | 'open'
  difficulty?: 'easy' | 'medium' | 'hard'
}

export interface AgentRequest {
  preset: 'beginner' | 'intermediate' | 'advanced'
  aggression: number
  personality: 'assertive' | 'aggressive' | 'passive' | 'neutral'
  stance: 'support_user' | 'oppose_user' | 'independent'
}

export interface SessionRequest {
  topic: Topic
  duration_minutes: 5 | 10
  user_stance: Stance
  user_name: string
  agents: AgentRequest[]
}

export interface AgentConfig {
  id: string
  name: string
  voice: string
  preset: AgentRequest['preset']
  aggression: number
  personality: AgentRequest['personality']
  stance: Stance
}

export interface SessionConfig {
  topic: Topic
  duration_minutes: number
  user_stance: Stance
  user_name: string
  agents: AgentConfig[]
}

export interface Utterance {
  speaker_id: string
  text: string
  start_s: number
  end_s: number
  interrupted: boolean
}

export interface PhraseMsg {
  type: 'phrase'
  phrase_id: string
  speaker_id: string
  text: string
  audio_b64: string | null
  mime: string | null
}

export type ServerMessage =
  | PhraseMsg
  | { type: 'stop_speaker'; speaker_id: string; after_phrase_id: string | null }
  | { type: 'floor'; speaker_id: string | null }
  | { type: 'user_partial'; text: string }
  | { type: 'utterance'; index: number; utterance: Utterance }
  | { type: 'timer'; remaining_s: number }
  | { type: 'notice'; message: string }
  | { type: 'session_ended'; reason: 'time_up' | 'user_ended' | 'error' }

export const HUMAN_ID = 'user'
export const MODERATOR_ID = 'moderator'

export interface Evidence {
  line: number
  quote: string
}

export interface MetricScore {
  key: string
  label: string
  score: number
  explanation: string
  evidence: Evidence[]
  suggestion: string
}

export interface ParticipantStats {
  participant_id: string
  name: string
  turns: number
  words: number
  talk_time_s: number
  talk_share: number
  words_per_minute: number
  filler_count: number
  fillers_per_100_words: number
  interruptions_made: number
  times_interrupted: number
  spoke_first: boolean
}

export interface AgentReview {
  agent_id: string
  name: string
  scores: Record<string, number>
  note: string
}

export interface RankEntry {
  participant_id: string
  name: string
  score: number
  reason: string
}

export interface Report {
  generated_at: string
  ai_available: boolean
  overall_score: number | null
  summary: string
  strengths: string[]
  improvements: string[]
  metrics: MetricScore[]
  stats: ParticipantStats[]
  agent_reviews: AgentReview[]
  ranking: RankEntry[]
}

export interface SessionSummary {
  session_id: string
  created_at: string
  topic: string
  user_name: string
  duration_minutes: number
  ended_reason: string | null
  overall_score: number | null
}

export interface SessionDetail {
  session_id: string
  created_at: string
  config: SessionConfig
  transcript: Utterance[]
  ended_reason: string | null
  has_report: boolean
}

export interface Option {
  id: string
  label: string
}

export interface Options {
  categories: Option[]
  presets: Option[]
  personalities: Option[]
  durations: number[]
  max_agents: number
}

export interface TopicRequest {
  category: string
  difficulty: 'easy' | 'medium' | 'hard'
  kind: Topic['kind']
}
