class ProfileVoiceRecorder extends AudioWorkletProcessor {
  constructor() {
    super();
    this.samples = new Float32Array(30 * sampleRate);
    this.position = 0;
    this.port.onmessage = () => this.finish();
  }

  finish() {
    if (!this.samples) return;
    const result = this.samples.slice(0, this.position);
    this.samples = null;
    this.port.postMessage(result, [result.buffer]);
  }

  process(inputs) {
    if (!this.samples) return false;
    const input = inputs[0]?.[0];
    if (!input) return true;

    if (this.position === 0) this.port.postMessage("started");
    const count = Math.min(input.length, this.samples.length - this.position);
    this.samples.set(input.subarray(0, count), this.position);
    this.position += count;
    if (this.position === this.samples.length) this.finish();
    return this.samples !== null;
  }
}

registerProcessor("profile-voice-recorder", ProfileVoiceRecorder);
