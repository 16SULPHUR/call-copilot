// The window that leads an admin to the keys of a service, and takes them.
//
// The keys are only in the fields themselves. React never remembers them, nothing is stored in the
// browser, and they are gone when the window closes. The backend tries them before it saves anything.

import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { type ConnectionInput, type ConnectionsPage, connectService, type Offer } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { Window } from "../shell/Window.tsx";

type Props = { offer: Offer; onClose: () => void; onConnected: (page: ConnectionsPage) => void };

export function ConnectWindow({ offer, onClose, onConnected }: Props) {
  const { busy, problem, run } = useAction();
  const start = useRef<HTMLAnchorElement>(null);
  // Window starts in the first field. Here the steps come before it, so go back up to them.
  useEffect(() => start.current?.focus(), []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>;
    void run(async () => onConnected(await connectService(offer.key, typed)));
  }

  return (
    <Window title={`Connect ${offer.name}`} onClose={onClose}>
      <p>
        <a ref={start} href={offer.address} target="_blank" rel="noreferrer">
          Open {offer.name}
        </a>{" "}
        in a new tab, and follow these steps there. This window stays open.
      </p>
      <ol className="key-steps">
        {offer.steps.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      <Permissions text={offer.allow} />
      <form onSubmit={submit}>
        {offer.inputs.map((input) => (
          <KeyField key={input.name} input={input} />
        ))}
        <button type="submit" className="main" disabled={busy}>
          {busy ? `Asking ${offer.name}…` : "Connect"}
        </button>
        {problem && <p role="alert">{problem}</p>}
        <p className="small">
          We try the keys first, and save them encrypted if they work. They can't be shown again afterwards.
        </p>
      </form>
    </Window>
  );
}

function Permissions({ text }: { text: string }) {
  const [said, setSaid] = useState("");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setSaid("Copied.");
    } catch {
      // The browser may refuse, or not offer it at all. One click selects the whole box.
      setSaid("Your browser doesn't allow this. Click the text, then press Ctrl+C.");
    }
  }

  return (
    <div className="permissions">
      <strong>Permissions</strong>
      <button type="button" aria-label="Copy the permissions" onClick={() => void copy()}>
        Copy
      </button>
      <code className="to-copy">{text}</code>
      <output className="small">{said}</output>
    </div>
  );
}

function KeyField({ input }: { input: ConnectionInput }) {
  const hint = useId();
  const options = Object.entries(input.options ?? {});
  const shared = {
    name: input.name,
    required: true,
    "aria-describedby": input.hint ? hint : undefined,
  };
  return (
    <div className="key-field">
      <label>
        {input.label}
        {options.length > 0 ? (
          <select {...shared}>
            {options.map(([value, text]) => (
              <option key={value} value={value}>
                {text}
              </option>
            ))}
          </select>
        ) : (
          <input
            {...shared}
            type={input.secret ? "password" : "text"}
            // "off" is ignored for passwords. This one keeps the browser from filling in a saved one.
            autoComplete={input.secret ? "new-password" : "off"}
            autoCapitalize="none"
            spellCheck={false}
            maxLength={500}
          />
        )}
      </label>
      {input.hint && (
        <p id={hint} className="small">
          {input.hint}
        </p>
      )}
    </div>
  );
}
