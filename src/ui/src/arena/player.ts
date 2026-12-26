// Plays phrases in order and reports when each starts and ends.

import type { PhraseMsg } from './types'

const WORDS_PER_SECOND = 2.5

interface Queued {
  phrase: PhraseMsg
  buffer: Promise<AudioBuffer | null>
}

export interface PlayerEvents {
  onStart: (phraseId: string) => void
  onEnd: (phraseId: string) => void
  onSpeaking: (speakerId: string | null) => void
}

export class PhrasePlayer {
  private readonly ctx: AudioContext
  private readonly events: PlayerEvents
  private queue: Queued[] = []
  private current: { phrase: PhraseMsg; stop: () => void } | null = null

  constructor(ctx: AudioContext, events: PlayerEvents) {
    this.ctx = ctx
    this.events = events
  }

  enqueue(phrase: PhraseMsg): void {
    this.queue.push({ phrase, buffer: this.decode(phrase) })
    if (!this.current) void this.playNext()
  }

  /** Finish `afterPhraseId` (or stop now if null) and drop the speaker's queued phrases. */
  stopSpeaker(speakerId: string, afterPhraseId: string | null): void {
    this.queue = this.queue.filter((q) => q.phrase.speaker_id !== speakerId)
    if (afterPhraseId === null && this.current?.phrase.speaker_id === speakerId) {
      this.current.stop()
    }
  }

  clear(): void {
    this.queue = []
    this.current?.stop()
  }

  private async decode(phrase: PhraseMsg): Promise<AudioBuffer | null> {
    if (!phrase.audio_b64) return null
    try {
      const bytes = Uint8Array.from(atob(phrase.audio_b64), (c) => c.charCodeAt(0))
      return await this.ctx.decodeAudioData(bytes.buffer)
    } catch {
      return null
    }
  }

  private async playNext(): Promise<void> {
    const next = this.queue.shift()
    if (!next) {
      this.current = null
      this.events.onSpeaking(null)
      return
    }
    const { phrase } = next
    let done = false
    const finish = () => {
      if (done) return
      done = true
      this.events.onEnd(phrase.phrase_id)
      void this.playNext()
    }
    this.current = { phrase, stop: finish }
    const buffer = await next.buffer
    this.events.onStart(phrase.phrase_id)
    this.events.onSpeaking(phrase.speaker_id)
    if (!buffer) {
      const ms = (phrase.text.split(/\s+/).length / WORDS_PER_SECOND) * 1000
      const timer = setTimeout(finish, ms)
      this.current = { phrase, stop: () => { clearTimeout(timer); finish() } }
      return
    }
    const source = this.ctx.createBufferSource()
    source.buffer = buffer
    source.connect(this.ctx.destination)
    source.onended = finish
    this.current = { phrase, stop: () => { source.onended = null; source.stop(); finish() } }
    source.start()
  }
}
