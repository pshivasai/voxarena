// Captures the microphone and emits 16 kHz PCM16 chunks via an AudioWorklet.

const WORKLET_URL = '/pcm-worklet.js'
const loaded = new WeakSet<AudioContext>()

export class Mic {
  private readonly ctx: AudioContext
  private readonly onChunk: (pcm: ArrayBuffer) => void
  private stream: MediaStream | null = null
  private source: MediaStreamAudioSourceNode | null = null
  private node: AudioWorkletNode | null = null
  private sink: GainNode | null = null

  constructor(ctx: AudioContext, onChunk: (pcm: ArrayBuffer) => void) {
    this.ctx = ctx
    this.onChunk = onChunk
  }

  async start(): Promise<void> {
    if (!loaded.has(this.ctx)) {
      await this.ctx.audioWorklet.addModule(WORKLET_URL)
      loaded.add(this.ctx)
    }
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
    })
    this.source = this.ctx.createMediaStreamSource(this.stream)
    this.node = new AudioWorkletNode(this.ctx, 'pcm-worklet')
    this.node.port.onmessage = (event: MessageEvent<ArrayBuffer>) => this.onChunk(event.data)
    // The worklet must reach the destination to be pulled; a muted gain keeps the mic inaudible.
    this.sink = this.ctx.createGain()
    this.sink.gain.value = 0
    this.source.connect(this.node).connect(this.sink).connect(this.ctx.destination)
  }

  stop(): void {
    this.stream?.getTracks().forEach((track) => track.stop())
    this.source?.disconnect()
    this.node?.disconnect()
    this.sink?.disconnect()
    this.stream = this.source = this.node = this.sink = null
  }
}
