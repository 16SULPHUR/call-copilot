// The first thing a new colleague does: replace the password that the admin knows.

import { type FormEvent, useState } from "react";
import { changePassword, type Me, session, signOut } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { Door } from "./SignIn.tsx";

export function ChoosePassword({ me, onChanged }: { me: Me; onChanged: (me: Me) => void }) {
  const leaving = useAction();
  return (
    <Door title={`Welcome, ${me.name}`}>
      <p>Choose your own password, so that nobody else knows it.</p>
      <PasswordForm onChanged={onChanged} currentLabel="Temporary password" />
      <button
        type="button"
        className="quiet"
        onClick={() => leaving.run(async () => (await signOut(), session.onLost()))}
      >
        Sign out
      </button>
    </Door>
  );
}

type FormProps = { currentLabel: string; onChanged: (me: Me) => void };

/** Also used on the account page. */
export function PasswordForm({ currentLabel, onChanged }: FormProps) {
  const { busy, problem, run } = useAction();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);

  function submit(event: FormEvent) {
    event.preventDefault();
    setDone(false);
    void run(async () => {
      onChanged(await changePassword(current, next));
      setCurrent("");
      setNext("");
      setDone(true);
    });
  }

  return (
    <form onSubmit={submit}>
      <label>
        {currentLabel}
        <input
          type="password"
          autoComplete="current-password"
          required
          value={current}
          onChange={(event) => setCurrent(event.target.value)}
        />
      </label>
      <label>
        New password
        <input
          type="password"
          autoComplete="new-password"
          required
          minLength={10}
          aria-describedby="password-help"
          value={next}
          onChange={(event) => setNext(event.target.value)}
        />
      </label>
      <p id="password-help" className="small">
        At least 10 characters. Three random words are easy to remember and hard to guess.
      </p>
      <button type="submit" className="main" disabled={busy}>
        Save password
      </button>
      {problem && <p role="alert">{problem}</p>}
      {done && <output>Saved. You are signed out everywhere else.</output>}
    </form>
  );
}
