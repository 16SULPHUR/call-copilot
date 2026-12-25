// The first decision: who is looking? A stranger sees what this is about, or signs in. Everybody else
// gets the app itself, which is in shell/Workspace.tsx.

import { useEffect, useState } from "react";
import { type AppInfo, getInfo, type Me, session, startDemo, whoAmI } from "./api/backend.ts";
import { Landing } from "./landing/Landing.tsx";
import { ChoosePassword } from "./people/ChoosePassword.tsx";
import { SignIn } from "./people/SignIn.tsx";
import { navigate, usePath } from "./router.ts";
import { Workspace } from "./shell/Workspace.tsx";

const TRY_AGAIN_MS = 3000;

export function App() {
  const path = usePath();
  const [info, setInfo] = useState<AppInfo | null>(null);
  // undefined: we don't know yet. null: nobody is signed in.
  const [me, setMe] = useState<Me | null | undefined>(undefined);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let retry: ReturnType<typeof setTimeout>;
    let stopped = false;
    async function begin() {
      try {
        const [appInfo, person] = await Promise.all([getInfo(), whoAmI()]);
        if (stopped) return;
        setInfo(appInfo);
        setMe(person);
        setProblem(null);
      } catch (error) {
        if (stopped) return;
        // The page that explains the idea works without the backend. Keep trying behind it.
        setMe(null);
        setProblem((error as Error).message);
        retry = setTimeout(begin, TRY_AGAIN_MS);
      }
    }
    void begin();
    session.onLost = () => {
      setMe(null); // the sign-in page appears, and the address stays the same
      window.scrollTo(0, 0);
    };
    return () => {
      stopped = true;
      clearTimeout(retry);
      session.onLost = () => {};
    };
  }, []);

  async function tryDemo(company: string) {
    setMe(await startDemo(company));
    navigate("/");
    window.scrollTo(0, 0); // the address may already be "/", and then nothing moves by itself
  }

  if (me === undefined) return null; // for a blink
  if (path === "/about" || (path === "/" && !me)) {
    return <Landing info={info} me={me} problem={problem} tryDemo={tryDemo} />;
  }
  if (!me || !info) {
    return <SignIn info={info} problem={problem} onSignedIn={setMe} tryDemo={tryDemo} />;
  }
  if (me.must_change_password) return <ChoosePassword me={me} onChanged={setMe} />;
  // The key: a different person must not find anything the last one left on the screen.
  return <Workspace key={me.id} me={me} info={info} onChanged={setMe} />;
}
