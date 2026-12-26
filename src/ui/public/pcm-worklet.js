// Converts mic audio to 16 kHz mono PCM16 and posts 100 ms chunks (1600 samples).
const TARGET_RATE = 16000
const CHUNK = 1600

class PcmWorklet extends AudioWorkletProcessor {
  constructor() {
    super()
    this.ratio = sampleRate / TARGET_RATE
    this.pos = 0
    this.sum = 0
    this.count = 0
    this.out = new Int16Array(CHUNK)
    this.idx = 0
  }

  process(inputs) {
    const channel = inputs[0] && inputs[0][0]
    if (!channel) return true
    for (let i = 0; i < channel.length; i++) {
      this.sum += channel[i]
      this.count += 1
      this.pos += 1
      if (this.pos < this.ratio) continue
      this.pos -= this.ratio
      const v = Math.max(-1, Math.min(1, this.sum / this.count))
      this.sum = 0
      this.count = 0
      this.out[this.idx++] = v < 0 ? v * 0x8000 : v * 0x7fff
      if (this.idx === CHUNK) {
        this.port.postMessage(this.out.buffer, [this.out.buffer])
        this.out = new Int16Array(CHUNK)
        this.idx = 0
      }
    }
    return true
  }
}

registerProcessor('pcm-worklet', PcmWorklet)
