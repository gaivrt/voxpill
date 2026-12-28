// Batch microphone samples into 40 ms frames. The output stays silent.
class Capture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.frame = new Float32Array(640)
    this.used = 0
  }
  process([input]) {
    if (input[0]) for (const sample of input[0]) {
      this.frame[this.used++] = sample
      if (this.used === this.frame.length) {
        this.port.postMessage(this.frame)
        this.used = 0
      }
    }
    return true
  }
}
registerProcessor('capture', Capture)
