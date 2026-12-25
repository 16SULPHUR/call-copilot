// Gets something from the backend when a page opens, and again when `key` changes.
//
// The function to load with is a new one at each redraw, so it can't say when to load again. `key` does,
// and that is why the two rules about effects are off in this file.
// oxlint-disable react/exhaustive-effect-dependencies, react-hooks/exhaustive-deps

import { useEffect, useState } from "react";

type Loaded<Data> = { data: Data | null; problem: string | null; reload: () => void };

/** The old data stays visible while the new is on its way, so a search doesn't make the list flicker. */
export function useLoaded<Data>(load: () => Promise<Data>, key: string, wait = 0): Loaded<Data> {
  const [data, setData] = useState<Data | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [round, setRound] = useState(0);

  useEffect(() => {
    // Answers can overtake each other. Only the one to the newest question counts.
    let outdated = false;
    const timer = setTimeout(() => {
      load().then(
        (answer) => {
          if (outdated) return;
          setData(answer);
          setProblem(null);
        },
        (error: Error) => {
          if (!outdated) setProblem(error.message);
        },
      );
    }, wait); // while someone types a search, wait for a pause
    return () => {
      outdated = true;
      clearTimeout(timer);
    };
  }, [key, round]);

  return { data, problem, reload: () => setRound((number) => number + 1) };
}
