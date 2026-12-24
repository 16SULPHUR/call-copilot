// Runs in the browser's sound thread, apart from the page, so a busy page never causes gaps.
// The browser hands over 128 samples at a time. Sending each of those would be 125 messages a
// second, so this collects them first.

const PIECE = 640; // 40 ms at 16,000 samples a second

class Microphone extends AudioWorkletProcessor {
  piece = new Int16Array(PIECE);
  filled = 0;

  process([input]) {
    for (const sample of input[0] ?? []) {
      // The browser counts from -1 to 1, and the backend from -32768 to 32767.
      this.piece[this.filled++] = Math.max(-1, Math.min(1, sample)) * 32767;
      if (this.filled === PIECE) {
        this.port.postMessage(this.piece.buffer, [this.piece.buffer]);
        this.piece = new Int16Array(PIECE);
        this.filled = 0;
      }
    }
    return true; // keep going
  }
}

registerProcessor("microphone", Microphone);
