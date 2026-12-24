// Your microphone, for calls that you answer yourself.

/** Samples per second. Gemini wants exactly this, and the browser converts for us. */
const RATE = 16000;

/** Asks for permission if needed. Throws an error that can be shown when there is no microphone. */
export async function askForMicrophone(): Promise<MediaStream> {
  try {
    return await navigator.mediaDevices.getUserMedia({
      // Echo cancellation removes the customer's voice when it comes out of your loudspeakers.
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
  } catch {
    throw new Error("Can't use the microphone. Allow it in the browser, and check it is connected.");
  }
}

export function release(stream: MediaStream) {
  for (const track of stream.getTracks()) track.stop(); // the browser's red dot disappears
}

/** Switches the microphone on, and reports its sound piece by piece. Returns the "off" function. */
export async function listen(onSound: (sound: ArrayBuffer) => void): Promise<() => void> {
  const stream = await askForMicrophone();
  const context = new AudioContext({ sampleRate: RATE });
  const off = () => {
    release(stream);
    void context.close();
  };
  try {
    await context.audioWorklet.addModule(new URL("./microphone.worklet.js", import.meta.url));
  } catch (error) {
    off();
    throw error;
  }
  const collector = new AudioWorkletNode(context, "microphone");
  collector.port.onmessage = (event: MessageEvent<ArrayBuffer>) => onSound(event.data);
  // It plays nothing itself, but the browser only runs what is connected to the loudspeaker.
  context.createMediaStreamSource(stream).connect(collector).connect(context.destination);
  return off;
}
