// A window in front of the page. The browser's own <dialog> does the hard parts: Escape closes it, and
// the Tab key can't leave it.

import { type ReactNode, useEffect, useRef } from "react";
import { Icon } from "./Icon.tsx";

type Props = { title: string; onClose: () => void; className?: string; children: ReactNode };

export function Window({ title, onClose, className, children }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
    // Start in the first field. The browser would start at the first button, which is Close.
    dialog.current?.querySelector<HTMLElement>("input, select, textarea")?.focus();
  }, []);
  return (
    <dialog
      ref={dialog}
      className={className}
      aria-label={title}
      closedby="any" // a click beside the window closes it, too
      onClose={onClose}
    >
      <div className="window">
        <header>
          <h2>{title}</h2>
          <button type="button" className="quiet" aria-label="Close" onClick={onClose}>
            <Icon name="close" />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}
