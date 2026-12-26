// Which systems of their own a company works with: a store, and a help desk. Only for admins.
//
// The backend describes every service it knows: what to read, what to do there, and which keys it needs.
// This page only draws that description. So a new service needs no change here.

import { useState } from "react";
import {
  checkConnection,
  type Choice,
  type ConnectionCheck,
  type ConnectionsPage as Connections,
  disconnectService,
  getConnections,
  type Offer,
} from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { day } from "../format.ts";
import { ConnectWindow } from "./ConnectWindow.tsx";
import { Previews } from "./Previews.tsx";

const TITLES: Record<Choice["kind"], string> = {
  store: "Customers and orders",
  help_desk: "Requests and tickets",
};

/** `onChanged` is for the rest of the app, which also shows the name of the help desk. */
export function ConnectionsPage({ onChanged }: { onChanged: () => void }) {
  const { data, problem } = useLoaded(getConnections, "connections");
  const [newer, setNewer] = useState<Connections | null>(null); // the answer to the last change
  const page = newer ?? data;

  function show(changed: Connections) {
    setNewer(changed);
    onChanged();
  }

  return (
    <div className="page connections">
      <h1>Connections</h1>
      <p className="lead">Choose which of your company's own systems the copilot works with.</p>
      {problem && <p role="alert">{problem}</p>}
      {page && !page.can_save && <NoSecretKey />}
      {page?.choices.map((choice) => (
        <Section key={choice.kind} choice={choice} canSave={page.can_save} onChanged={show} />
      ))}
      {page && (
        // The key makes it load again after another system was connected.
        <Previews key={page.choices.map(({ now }) => `${now?.service} ${now?.since}`).join()} title="What arrives there">
          The newest records in your own systems, so that you can see that it works.
        </Previews>
      )}
      {page?.can_save && (
        <p className="small">
          Keys are saved encrypted, and nobody can look at them again, not even you. A change has to wait while
          somebody in your team is on the phone, because a call must end with the system it started with.
        </p>
      )}
    </div>
  );
}

function NoSecretKey() {
  return (
    <div className="note">
      <h2>One step is missing</h2>
      <p>
        Keys are only saved encrypted, and the backend has no secret key for that yet. Whoever runs the backend
        types this in the project folder, and then restarts the backend:
      </p>
      <code className="to-copy">uv run --directory backend python -m call_copilot secret-key</code>
    </div>
  );
}

type SectionProps = { choice: Choice; canSave: boolean; onChanged: (page: Connections) => void };

function Section({ choice, canSave, onChanged }: SectionProps) {
  const { kind, now, offers } = choice;
  const { busy, problem, run } = useAction();
  const [result, setResult] = useState<ConnectionCheck | null>(null);
  const [connecting, setConnecting] = useState<Offer | null>(null);

  function change(page: Connections) {
    setResult(null); // it was about the old connection
    onChanged(page);
  }

  function disconnect(name: string) {
    const next = choice.falls_back_to
      ? `Then ${choice.falls_back_to} is used, as set up in backend/.env.`
      : "Then the copilot's own tables are used, with made-up data.";
    if (confirm(`Disconnect ${name}? ${next} Everything in ${name} stays there.`)) {
      void run(async () => change(await disconnectService(kind)));
    }
  }

  return (
    <section aria-labelledby={kind}>
      <h2 id={kind}>{TITLES[kind]}</h2>
      <div className="connected">
        <p>
          <span className="small">Used now</span>
          <strong>{now ? now.name : "Our own, with made-up data"}</strong>
          {now && <span>{describe(now)}</span>}
        </p>
        {now && (
          <div className="buttons">
            <button
              type="button"
              disabled={busy}
              aria-label={`Check ${now.name}`}
              onClick={() =>
                run(async () => {
                  setResult(null);
                  setResult(await checkConnection(kind));
                })
              }
            >
              Check
            </button>
            {/* What comes from backend/.env can only be taken away there. */}
            {now.account !== null && (
              <button
                type="button"
                disabled={busy}
                aria-label={`Disconnect ${now.name}`}
                onClick={() => disconnect(now.name)}
              >
                Disconnect
              </button>
            )}
          </div>
        )}
        {/* Always there, because screen readers only announce changes in something they know already. */}
        <output>{result?.works && result.message}</output>
        {result && !result.works && <p role="alert">{result.message}</p>}
        {problem && <p role="alert">{problem}</p>}
      </div>
      <ul className="offers">
        {offers.map((offer) => (
          <li key={offer.key}>
            <strong>{offer.name}</strong>
            <p className="small">{offer.about}</p>
            {!offer.fits ? (
              <p className="small">This doesn't suit what your company does.</p>
            ) : (
              canSave && (
                <button type="button" disabled={busy} onClick={() => setConnecting(offer)}>
                  {wording(offer, now)}
                </button>
              )
            )}
          </li>
        ))}
      </ul>
      {connecting && (
        <ConnectWindow
          offer={connecting}
          onClose={() => setConnecting(null)}
          onConnected={(page) => {
            setConnecting(null);
            change(page);
          }}
        />
      )}
    </section>
  );
}

function describe({ account, since, by }: NonNullable<Choice["now"]>): string {
  if (account === null) return "Set up in backend/.env";
  const when = since ? ` · Connected on ${day(since)}` : "";
  return `${account}${when}${when && by ? ` by ${by}` : ""}`;
}

function wording(offer: Offer, now: Choice["now"]): string {
  if (!now || now.account === null) return `Connect ${offer.name}`;
  return now.service === offer.key ? `Enter new keys for ${offer.name}` : `Use ${offer.name} instead`;
}
