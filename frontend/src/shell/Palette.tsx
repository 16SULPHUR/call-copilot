// Ctrl+K: type a few letters and jump to a page, a customer or a past call, without the mouse.
//
// The list is a "combobox": the cursor stays in the field, and the arrow keys move through the list.
// The browser has no ready-made one that can look like this, so the two rules below can't be followed.
// oxlint-disable jsx-a11y/prefer-tag-over-role, jsx-a11y/click-events-have-key-events

import { type KeyboardEvent, useEffect, useRef, useState } from "react";
import { getPastCalls, searchCustomers } from "../api/backend.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { moment } from "../format.ts";
import { navigate } from "../router.ts";

type Choice = { group: string; name: string; detail?: string; run: () => void };
type Props = {
  pages: { path: string; name: string }[];
  commands: { name: string; run: () => void }[];
  onClose: () => void;
};

const AT_MOST = 6; // of each kind
const PAUSE_MS = 200; // while you type

export function Palette({ pages, commands, onClose }: Props) {
  const [text, setText] = useState("");
  const [chosen, setChosen] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);

  const wanted = text.trim();
  const { data } = useLoaded(
    async () => {
      if (wanted.length < 2) return null;
      const [customers, past] = await Promise.all([searchCustomers(wanted), getPastCalls(wanted)]);
      return { customers, calls: past.calls };
    },
    wanted,
    PAUSE_MS,
  );

  const go = (path: string) => () => navigate(path);
  const fits = (name: string) => name.toLowerCase().includes(wanted.toLowerCase());
  const choices: Choice[] = [
    ...pages
      .filter(({ name }) => fits(name))
      .map(({ path, name }) => ({ group: "Go to", name, run: go(path) })),
    ...commands.filter(({ name }) => fits(name)).map((command) => ({ group: "Do", ...command })),
    ...(wanted.length < 2 ? [] : (data?.customers ?? [])).slice(0, AT_MOST).map((customer) => ({
      group: "Customers",
      name: customer.name,
      detail: customer.city ?? undefined,
      run: go(`/customers/${customer.id}`),
    })),
    ...(wanted.length < 2 ? [] : (data?.calls ?? [])).slice(0, AT_MOST).map((call) => ({
      group: "Past calls",
      name: call.customer_name ?? call.phone ?? "Hidden number",
      detail: moment(call.started_at),
      run: go(`/calls/${call.id}`),
    })),
  ];
  const current = Math.min(chosen, choices.length - 1);

  function pick(choice: Choice | undefined) {
    if (!choice) return;
    onClose(); // first, because some commands open a window of their own
    choice.run();
  }

  function pressed(event: KeyboardEvent) {
    if (event.key === "Enter") pick(choices[current]);
    else if (event.key === "ArrowDown") setChosen((current + 1) % choices.length);
    else if (event.key === "ArrowUp") setChosen((current - 1 + choices.length) % choices.length);
    else return;
    event.preventDefault();
  }

  return (
    <dialog
      ref={dialog}
      className="palette"
      aria-label="Search"
      closedby="any" // a click beside it closes it, too
      onClose={onClose}
    >
      <div className="window">
        {/* The cursor stays in the field. aria-activedescendant tells screen readers which line of the
            list is chosen at the moment. */}
        <input
          autoFocus
          role="combobox"
          aria-label="Search customers, calls and pages"
          aria-expanded="true"
          aria-controls="choices"
          aria-activedescendant={choices[current] && `choice-${current}`}
          placeholder="A name, an order number, or what somebody said"
          autoComplete="off"
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setChosen(0);
          }}
          onKeyDown={pressed}
        />
        <div id="choices" className="choices" role="listbox" aria-label="Found" tabIndex={-1}>
          {choices.map((choice, index) => (
            <div
              key={`${choice.group} ${index}`}
              id={`choice-${index}`}
              role="option"
              tabIndex={-1}
              aria-selected={index === current}
              onMouseMove={() => setChosen(index)}
              onClick={() => pick(choice)}
            >
              <span className="group">
                {choice.group !== choices[index - 1]?.group ? choice.group : ""}
              </span>
              <strong>{choice.name}</strong>
              <span className="small">{choice.detail}</span>
            </div>
          ))}
          {choices.length === 0 && <p className="none">Nothing found for “{wanted}”.</p>}
        </div>
      </div>
    </dialog>
  );
}
