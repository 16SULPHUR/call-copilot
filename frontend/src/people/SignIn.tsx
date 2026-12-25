// The door: sign in with an account, or look around without one.

import { type FormEvent, type ReactNode, useEffect, useState } from "react";
import { type AppInfo, type Me, signIn } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { DemoButtons } from "../landing/DemoButtons.tsx";
import { link, navigate } from "../router.ts";
import { Logo } from "../shell/Logo.tsx";

type Props = {
  info: AppInfo | null;
  problem: string | null; // the backend can't be reached
  onSignedIn: (me: Me) => void;
  tryDemo: (company: string) => Promise<void>;
};

export function SignIn({ info, problem: noBackend, onSignedIn, tryDemo }: Props) {
  const { busy, problem, run } = useAction();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      const me = await signIn(email, password);
      if (location.pathname === "/sign-in") navigate("/");
      onSignedIn(me); // otherwise you end up on the page that you wanted to open
    });
  }

  return (
    <Door title="Sign in">
      <form onSubmit={submit}>
        <label>
          Email
          <input
            type="email"
            name="email"
            autoComplete="username"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            name="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        <button type="submit" className="main" disabled={busy}>
          Sign in
        </button>
        {(problem ?? noBackend) && <p role="alert">{problem ?? noBackend}</p>}
      </form>
      {info?.needs_admin && (
        <div className="hint">
          <p>
            <strong>Nobody has an account yet.</strong> Make the first one with this command, in the
            project folder:
          </p>
          <code>uv run --directory backend python -m call_copilot add-admin</code>
        </div>
      )}
      <p className="small">Forgot your password? An admin of your team can give you a new one.</p>
      {info?.demo && (
        <div className="or">
          <p>No account? Look around with made-up customers.</p>
          <DemoButtons samples={info.samples} busy={busy} onStart={(key) => run(() => tryDemo(key))} />
        </div>
      )}
    </Door>
  );
}

/** The frame around everything you see before you are in. */
export function Door({ title, children }: { title: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} · Call Copilot`;
  }, [title]);
  return (
    <div className="door">
      <div className="door-side">
        <a {...link("/")} className="logo-link">
          <Logo />
        </a>
        <p className="door-line">
          People talk to people. <mark>The AI does the typing.</mark>
        </p>
      </div>
      <main className="door-main">
        <h1>{title}</h1>
        {children}
      </main>
    </div>
  );
}
