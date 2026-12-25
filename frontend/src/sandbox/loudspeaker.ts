// The loudspeaker of the simulated phone: the ringing, the voices, and the beeps at the end.

/** Samples per second, as on a real phone line. The same number is in the backend's recordings.py. */
const RATE = 8000;
const RING_MS = 3000;

export class Loudspeaker {
  private readonly context = new AudioContext();
  /** The voices pass through here on their way out, so we can see how loud they are. */
  private readonly meter = this.context.createAnalyser();
  private readonly wave = new Float32Array(this.meter.fftSize);
  private readonly voices = new Set<AudioBufferSourceNode>();
  /** When everything received so far has been played, on the clock of `context`. */
  private free = 0;
  private ringing: ReturnType<typeof setInterval> | undefined;

  constructor(onAllowed: (allowed: boolean) => void) {
    // A browser stays silent until you have clicked somewhere, so that no page can surprise you.
    this.context.onstatechange = () => onAllowed(this.allowed);
    this.meter.connect(this.context.destination);
  }

  get allowed() {
    return this.context.state === "running";
  }

  /** Works only during a click or a key press. */
  readonly allow = () => void this.context.resume();

  /** Play samples after what is still playing. */
  play(sound: ArrayBuffer) {
    if (!this.allowed || sound.byteLength < 2) return; // or it would all be played later, too late
    const samples = new Int16Array(sound);
    const buffer = this.context.createBuffer(1, samples.length, RATE);
    // The backend counts from -32768 to 32767, and the browser from -1 to 1.
    buffer.getChannelData(0).set(Float32Array.from(samples, (sample) => sample / 32768));
    const voice = this.context.createBufferSource();
    voice.buffer = buffer;
    voice.connect(this.meter);
    voice.onended = () => this.voices.delete(voice);
    this.voices.add(voice);
    this.free = Math.max(this.free, this.context.currentTime);
    voice.start(this.free);
    this.free += buffer.duration;
  }

  /** How loud it is right now, from 0 to 1. For the moving wave at the top of a call. */
  loudness(): number {
    this.meter.getFloatTimeDomainData(this.wave);
    let sum = 0;
    for (const sample of this.wave) sum += sample * sample;
    return Math.min(1, Math.sqrt(sum / this.wave.length) * 4); // voices rarely get above a quarter
  }

  /** Stop the voices in the middle of a word. */
  hush() {
    for (const voice of this.voices) voice.stop();
    this.voices.clear();
    this.free = 0;
  }

  startRinging() {
    const ring = () => {
      this.tone(0, 0.4);
      this.tone(0.6, 0.4);
    };
    this.stopRinging();
    ring();
    this.ringing = setInterval(ring, RING_MS);
  }

  stopRinging() {
    clearInterval(this.ringing);
  }

  beep() {
    for (const start of [0, 0.4, 0.8]) this.tone(start, 0.2);
  }

  close() {
    this.stopRinging();
    void this.context.close();
  }

  /** Two tones close together sound like a phone. One alone sounds like a machine. */
  private tone(start: number, length: number) {
    if (!this.allowed) return;
    for (const frequency of [400, 450]) {
      const tone = this.context.createOscillator();
      const volume = this.context.createGain();
      tone.frequency.value = frequency;
      volume.gain.value = 0.06;
      tone.connect(volume).connect(this.context.destination);
      tone.start(this.context.currentTime + start);
      tone.stop(this.context.currentTime + start + length);
    }
  }
}
