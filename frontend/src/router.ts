// Which page is shown, taken from the address in the browser. Then the back button works, and you can
// refresh a page or send somebody its address.
//
// Libraries do this too. We have a handful of pages, and this is all that it takes.

import { type MouseEvent, useSyncExternalStore } from "react";

const listeners = new Set<() => void>();
const tellEveryone = () => listeners.forEach((listener) => listener());
window.addEventListener("popstate", tellEveryone); // the back and forward buttons

/** Go to another page without loading everything again. */
export function navigate(path: string) {
  if (path === location.pathname + location.search) return;
  history.pushState(null, "", path);
  window.scrollTo(0, 0);
  tellEveryone();
}

/** The current path, such as "/calls". The component redraws when it changes. */
export function usePath(): string {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => location.pathname,
  );
}

/** What a link needs: <a {...link("/calls")}>. It stays a real link, so Ctrl+click opens a new tab. */
export function link(path: string) {
  return {
    href: path,
    onClick(event: MouseEvent) {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0) return;
      event.preventDefault();
      navigate(path);
    },
  };
}
