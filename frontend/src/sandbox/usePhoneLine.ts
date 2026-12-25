// The sound of the call, in both directions. It has a connection of its own, apart from the live
// updates about the call. What travels on it is described in the backend's sandbox/line.py.

import { useCallback, useEffect, useRef, useState } from "react";
import type { Call } from "../api/backend.ts";
import { stayConnected } from "../api/live.ts";
import { Loudspeaker } from "./loudspeaker.ts";
import { listen } from "./microphone.ts";

export type PhoneLine = {
  audible: boolean;
  listening: boolean;
  problem: string | null;
  loudness: () => number;
};

/** `enabled` is false outside the sandbox, where the sound goes through a real phone. */
export function usePhoneLine(call: Call | null, enabled: boolean): PhoneLine {
  const loudspeaker = useRef<Loudspeaker | null>(null);
  const [audible, setAudible] = useState(false); // false while the browser waits for a click
  const [listening, setListening] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const status = call?.status;

  useEffect(() => {
    if (!enabled) return;
    const speaker = new Loudspeaker(setAudible);
    loudspeaker.current = speaker;
    document.addEventListener("click", speaker.allow);

    // Switching the microphone on takes a moment. If it must go off again in the meantime, `wish`
    // has changed, and it is switched off as soon as it is on.
    let wish = 0;
    let off = () => {};
    async function microphoneOn() {
      microphoneOff();
      const mine = wish;
      setProblem(null);
      try {
        const switchOff = await listen(line.send);
        if (mine !== wish) return switchOff();
        off = switchOff;
        setListening(true);
      } catch (error) {
        if (mine === wish) setProblem(error instanceof Error ? error.message : String(error));
      }
    }
    function microphoneOff() {
      wish++;
      off();
      off = () => {};
      setListening(false);
    }

    const line = stayConnected("/api/sandbox/line", {
      onMessage: (data) => {
        if (typeof data !== "string") speaker.play(data);
        else if (data === "hush") speaker.hush();
        else if (data === "listen") void microphoneOn();
        else if (data === "stop listening") microphoneOff();
        else setProblem(data);
      },
      onLost: () => {
        speaker.hush();
        microphoneOff(); // when it is back, the backend asks for it again
      },
    });
    return () => {
      line.close();
      microphoneOff();
      document.removeEventListener("click", speaker.allow);
      speaker.close();
      loudspeaker.current = null;
    };
  }, [enabled]);

  useEffect(() => {
    const speaker = loudspeaker.current;
    if (!speaker) return;
    if (status === "ringing" && audible) {
      speaker.startRinging();
      return () => speaker.stopRinging();
    }
    if (status === "active") {
      return () => {
        // Runs when the call is no longer active, so somebody has hung up.
        speaker.hush();
        speaker.beep();
        setProblem(null);
      };
    }
  }, [status, audible]);

  const loudness = useCallback(() => loudspeaker.current?.loudness() ?? 0, []);
  return { audible, listening, problem, loudness };
}
