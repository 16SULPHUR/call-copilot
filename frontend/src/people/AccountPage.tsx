// Your own account, and how the app looks on this computer.

import type { Me } from "../api/backend.ts";
import type { Theme } from "../shell/theme.ts";
import { PasswordForm } from "./ChoosePassword.tsx";

type Props = {
  me: Me;
  onChanged: (me: Me) => void;
  theme: Theme;
  setTheme: (theme: Theme) => void;
  onLeave: () => void;
  onTour: (() => void) | null; // it needs the simulated phone
};

const THEMES: Record<Theme, string> = { system: "Like my computer", light: "Light", dark: "Dark" };

export function AccountPage({ me, onChanged, theme, setTheme, onLeave, onTour }: Props) {
  const visitor = me.role === "visitor";
  return (
    <div className="page narrow">
      <h1>{visitor ? "Settings" : me.name}</h1>
      {!visitor && (
        <p className="lead">
          {me.email} · {me.role === "admin" ? "Admin" : "Support person"}
        </p>
      )}
      <section className="panel">
        <h2>Look</h2>
        <fieldset className="switch">
          <legend className="for-screen-readers">Light or dark</legend>
          {(Object.keys(THEMES) as Theme[]).map((name) => (
            <label key={name}>
              <input type="radio" name="theme" checked={theme === name} onChange={() => setTheme(name)} />
              {THEMES[name]}
            </label>
          ))}
        </fieldset>
      </section>
      {visitor ? (
        <section className="panel">
          <h2>About this demo</h2>
          <p>
            Everything here is made up, and only you can see your copy of it. It is deleted after a day,
            or soon after you leave.
          </p>
        </section>
      ) : (
        <section className="panel">
          <h2>Change your password</h2>
          <PasswordForm onChanged={onChanged} currentLabel="Current password" />
        </section>
      )}
      {onTour && (
        <section className="panel">
          <h2>How does this work?</h2>
          <p>Take a call with a made-up customer, and see step by step what the copilot does.</p>
          <div className="choices">
            <button type="button" onClick={onTour}>
              Show me around
            </button>
          </div>
        </section>
      )}
      {/* Also in the menu, but there is no room for it there on a phone. */}
      <button type="button" onClick={onLeave}>
        {visitor ? "Leave the demo" : "Sign out"}
      </button>
    </div>
  );
}
