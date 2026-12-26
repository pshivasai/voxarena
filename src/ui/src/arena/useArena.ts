import { useCallback, useEffect, useRef, useState } from 'react'

import { sessionSocketUrl } from './api'
import { Mic } from './mic'
import { PhrasePlayer } from './player'
import type { ServerMessage, Utterance } from './types'

export type ArenaStatus = 'ready' | 'connecting' | 'live' | 'ended'

export interface ArenaState {
  status: ArenaStatus
  transcript: Utterance[]
  partial: string
  floor: string | null
  speaking: string | null
  remaining: number | null
  micOn: boolean
  notices: string[]
  endReason: string | null
}

const initial: ArenaState = {
  status: 'ready',
  transcript: [],
  partial: '',
  floor: null,
  speaking: null,
  remaining: null,
  micOn: false,
  notices: [],
  endReason: null,
}

export function useArena(sessionId: string) {
  const [state, setState] = useState<ArenaState>(initial)
  const ws = useRef<WebSocket | null>(null)
  const ctx = useRef<AudioContext | null>(null)
  const player = useRef<PhrasePlayer | null>(null)
  const mic = useRef<Mic | null>(null)

  const patch = useCallback((update: Partial<ArenaState>) => setState((s) => ({ ...s, ...update })), [])

  const send = useCallback((message: object | ArrayBuffer) => {
    const socket = ws.current
    if (socket?.readyState !== WebSocket.OPEN) return
    socket.send(message instanceof ArrayBuffer ? message : JSON.stringify(message))
  }, [])

  const shutdown = useCallback(() => {
    mic.current?.stop()
    player.current?.clear()
    ws.current?.close()
    void ctx.current?.close()
    mic.current = player.current = ws.current = ctx.current = null
  }, [])

  const onMessage = useCallback(
    (message: ServerMessage) => {
      switch (message.type) {
        case 'phrase':
          player.current?.enqueue(message)
          break
        case 'stop_speaker':
          player.current?.stopSpeaker(message.speaker_id, message.after_phrase_id)
          break
        case 'floor':
          patch({ floor: message.speaker_id })
          break
        case 'user_partial':
          patch({ partial: message.text })
          break
        case 'utterance':
          setState((s) => {
            const transcript = [...s.transcript]
            transcript[message.index] = message.utterance
            const partial = message.utterance.speaker_id === 'user' ? '' : s.partial
            return { ...s, transcript, partial }
          })
          break
        case 'timer':
          patch({ remaining: message.remaining_s })
          break
        case 'notice':
          setState((s) => ({ ...s, notices: [...s.notices.slice(-2), message.message] }))
          break
        case 'session_ended':
          patch({ status: 'ended', endReason: message.reason, micOn: false, speaking: null })
          mic.current?.stop()
          break
      }
    },
    [patch],
  )

  const start = useCallback(async () => {
    patch({ status: 'connecting' })
    const audio = new AudioContext()
    await audio.resume() // needs the user's click, which is why start() runs from a button
    ctx.current = audio
    player.current = new PhrasePlayer(audio, {
      onStart: (id) => send({ type: 'playback', phrase_id: id, state: 'started' }),
      onEnd: (id) => send({ type: 'playback', phrase_id: id, state: 'ended' }),
      onSpeaking: (speaker) => patch({ speaking: speaker }),
    })
    const socket = new WebSocket(sessionSocketUrl(sessionId))
    socket.binaryType = 'arraybuffer'
    socket.onopen = () => {
      patch({ status: 'live' })
      socket.send(JSON.stringify({ type: 'start' }))
    }
    socket.onmessage = (event) => onMessage(JSON.parse(event.data as string) as ServerMessage)
    socket.onclose = () => setState((s) => (s.status === 'ended' ? s : { ...s, status: 'ended', endReason: s.endReason ?? 'disconnected' }))
    ws.current = socket
  }, [onMessage, patch, send, sessionId])

  const toggleMic = useCallback(async () => {
    if (!ctx.current) return
    if (state.micOn) {
      mic.current?.stop()
      send({ type: 'mic', on: false })
      patch({ micOn: false })
      return
    }
    try {
      mic.current = new Mic(ctx.current, (pcm) => send(pcm))
      await mic.current.start()
      send({ type: 'mic', on: true })
      patch({ micOn: true })
    } catch {
      setState((s) => ({ ...s, notices: [...s.notices, 'Microphone access was blocked.'] }))
    }
  }, [patch, send, state.micOn])

  const end = useCallback(() => send({ type: 'end' }), [send])

  useEffect(() => shutdown, [shutdown])

  return { state, start, toggleMic, end }
}
