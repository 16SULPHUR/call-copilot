// Who may use the copilot. Only admins see this page, and the backend checks that, too.

import { type FormEvent, useState } from "react";
import {
  addColleague,
  type Colleague,
  changeColleague,
  getTeam,
  type Me,
  type NewPassword,
  resetPassword,
  type Role,
} from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { Window } from "../shell/Window.tsx";

export function TeamPage({ me }: { me: Me }) {
  const { data: team, problem: loadProblem, reload } = useLoaded(getTeam, "team");
  const { busy, problem, run } = useAction();
  const [adding, setAdding] = useState(false);
  const [given, setGiven] = useState<(NewPassword & { name: string }) | null>(null);

  const change = (person: Colleague, role: Role, active: boolean) =>
    run(async () => {
      await changeColleague(person.id, role, active);
      reload();
    });

  return (
    <div className="page">
      <header className="page-top">
        <h1>Team</h1>
        <button type="button" className="main" onClick={() => setAdding(true)}>
          Add a colleague
        </button>
      </header>
      {(problem ?? loadProblem) && <p role="alert">{problem ?? loadProblem}</p>}
      <ul className="people">
        {team?.map((person) => (
          <li key={person.id} className={person.active ? undefined : "off"}>
            <div className="who">
              <strong>
                {person.name}
                {person.id === me.id && " (you)"}
              </strong>
              <span className="small">
                {person.email} · {person.calls === 1 ? "1 call" : `${person.calls} calls`}
                {!person.active ? " · Switched off" : person.must_change_password && " · Not signed in yet"}
              </span>
            </div>
            {person.id === me.id ? (
              <span>Admin</span>
            ) : (
              <>
                <select
                  aria-label={`Role of ${person.name}`}
                  value={person.role}
                  disabled={busy || !person.active}
                  onChange={(event) => change(person, event.target.value as Role, person.active)}
                >
                  <option value="support">Support person</option>
                  <option value="admin">Admin</option>
                </select>
                <button
                  type="button"
                  disabled={busy || !person.active}
                  onClick={() =>
                    run(async () => {
                      setGiven({ ...(await resetPassword(person.id)), name: person.name });
                      reload();
                    })
                  }
                >
                  New password
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => change(person, person.role, !person.active)}
                >
                  {person.active ? "Switch off" : "Switch on"}
                </button>
              </>
            )}
          </li>
        ))}
      </ul>
      <p className="small">
        A support person takes calls and sees their own. An admin also sees everybody's calls and manages
        the team. Whoever is switched off is signed out at once, and their old calls stay.
      </p>
      {adding && (
        <AddColleague
          onClose={() => setAdding(false)}
          onAdded={(password, name) => {
            setAdding(false);
            setGiven({ ...password, name });
            reload();
          }}
        />
      )}
      {given && (
        <Window title={`Password for ${given.name}`} onClose={() => setGiven(null)}>
          <p>Pass this on. It is shown only now, and {given.name} will replace it at the first sign-in.</p>
          <p className="password">{given.password}</p>
          <button type="button" className="main" onClick={() => setGiven(null)}>
            I have passed it on
          </button>
        </Window>
      )}
    </div>
  );
}

type AddProps = { onClose: () => void; onAdded: (password: NewPassword, name: string) => void };

function AddColleague({ onClose, onAdded }: AddProps) {
  const { busy, problem, run } = useAction();
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    const { name = "", email = "", role } = typed;
    void run(async () => onAdded(await addColleague(name, email, role as Role), name));
  }
  return (
    <Window title="Add a colleague" onClose={onClose}>
      <form onSubmit={submit}>
        <label>
          Name
          <input name="name" required maxLength={80} autoComplete="off" />
        </label>
        <label>
          Email
          <input name="email" type="email" required maxLength={254} autoComplete="off" />
        </label>
        <label>
          Role
          <select name="role">
            <option value="support">Support person</option>
            <option value="admin">Admin</option>
          </select>
        </label>
        <button type="submit" className="main" disabled={busy}>
          Add
        </button>
        {problem && <p role="alert">{problem}</p>}
      </form>
    </Window>
  );
}
