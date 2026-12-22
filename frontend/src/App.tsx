// The whole page.

import { useEffect, useState } from "react";
import { type AppInfo, getInfo } from "./api/backend.ts";

export function App() {
  const [info, setInfo] = useState<AppInfo | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  // Runs once, after the page first appears.
  useEffect(() => {
    getInfo().then(setInfo, (error: Error) => setProblem(error.message));
  }, []);

  return (
    <main>
      {problem && <p role="alert">{problem}</p>}
      {info && <h1>{info.company_name}</h1>}
    </main>
  );
}
