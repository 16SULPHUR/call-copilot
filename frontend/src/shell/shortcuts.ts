// Working without the mouse.
//
// How it works: a button says which key it belongs to with a `data-key` attribute. A key press looks
// for such a button on the page and clicks it. So a key can never do more than the button could: when
// the button is missing or disabled, nothing happens. And no list of actions has to be kept up to date.

import { useEffect } from "react";

export const SHORTCUTS = [
  { key: "answer", keys: "A", does: "Answer the phone" },
  { key: "hang-up", keys: "Shift + X", does: "Decline, or end the call" },
  { key: "finish", keys: "Ctrl + Enter", does: "Approve the form, or save the summary" },
  { key: "search", keys: "Ctrl + K", does: "Search, or jump to anything" },
  { key: "help", keys: "?", does: "Show this list" },
] as const;

function shortcutFor(event: KeyboardEvent): string | null {
  const ctrl = event.ctrlKey || event.metaKey; // metaKey is Cmd on a Mac
  if (ctrl && event.key.toLowerCase() === "k") return "search";
  if (ctrl && event.key === "Enter") return "finish";
  if (ctrl || event.altKey) return null;
  // Single letters must not do anything while you are typing them into a field.
  if (event.target instanceof Element && event.target.closest("input, textarea, select")) return null;
  if (event.key === "?") return "help";
  if (event.key === "X") return "hang-up"; // a capital, so Shift is needed: nobody hangs up by accident
  if (event.key === "a") return "answer";
  return null;
}

export function useShortcuts() {
  useEffect(() => {
    function pressed(event: KeyboardEvent) {
      const key = shortcutFor(event);
      if (!key || event.repeat) return;
      // An open window in front of the page comes first: nothing behind it may react.
      if (document.querySelector("dialog[open]") && key !== "search") return;
      // With a form and a summary on the page, take the one you are working in.
      const near = event.target instanceof Element ? event.target.closest("form") : null;
      const button =
        near?.querySelector<HTMLElement>(`[data-key="${key}"]`) ??
        document.querySelector<HTMLElement>(`[data-key="${key}"]`);
      if (!button) return;
      event.preventDefault();
      button.click();
    }
    document.addEventListener("keydown", pressed);
    return () => document.removeEventListener("keydown", pressed);
  }, []);
}
