// Finds the customer from an order number they read out.

import { type FormEvent, useState } from "react";
import { findByOrder } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";

export function FindByOrder({ callId }: { callId: string }) {
  const [orderNumber, setOrderNumber] = useState("");
  const { busy, problem, run } = useAction();

  function submit(event: FormEvent) {
    event.preventDefault(); // otherwise the browser would reload the page
    void run(() => findByOrder(callId, orderNumber));
  }

  return (
    <form onSubmit={submit}>
      <label>
        Order number
        <input
          value={orderNumber}
          onChange={(event) => setOrderNumber(event.target.value)}
          placeholder="HA1002"
          minLength={3}
          maxLength={40}
          required
          autoComplete="off"
        />
      </label>
      <button type="submit" disabled={busy}>
        Find
      </button>
      {problem && <p role="alert">{problem}</p>}
    </form>
  );
}
