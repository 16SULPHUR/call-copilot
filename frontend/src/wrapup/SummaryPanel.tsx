// The summary that opens when a call is over. The AI writes it, you correct it, and Save adds it to
// the customer's earlier contact. It works like the form, so read form/FormPanel.tsx first.

import { type Call, editSummary, saveSummary, type Summary, skipSummary } from "../api/backend.ts";
import { useAction } from "../api/useAction.ts";
import { Fields, onScreen } from "../form/Fields.tsx";

export function SummaryPanel({ call }: { call: Call }) {
  const { summary } = call;
  if (!summary) return null; // still talking, or there was nothing to sum up
  if (summary.status === "open") return <OpenSummary call={call} summary={summary} />;
  return (
    <section className="panel">
      <h2>Call summary</h2>
      <p className="saved">
        {summary.status === "saved" ? "Saved under Earlier contact." : "Skipped. Nothing was saved."}
      </p>
    </section>
  );
}

function OpenSummary({ call, summary }: { call: Call; summary: Summary }) {
  const { busy, problem, run } = useAction();
  return (
    <form className="panel form" onSubmit={(event) => event.preventDefault()}>
      <div className="form-top">
        <h2>Call summary</h2>
        <button type="button" className="quiet" disabled={busy} onClick={() => run(() => skipSummary(call.id))}>
          Skip
        </button>
        <button
          type="button"
          className="main"
          data-key="finish"
          disabled={busy}
          onClick={(event) => {
            const values = onScreen(event.currentTarget);
            void run(() => saveSummary(call.id, values));
          }}
        >
          Save
        </button>
      </div>
      {problem && <p role="alert">{problem}</p>}
      {!call.customer && (
        <p className="remark">Pick the customer first, so we know whose call this was. Or skip it.</p>
      )}
      {!summary.written &&
        (call.ai_problem ? (
          <p className="warning">{call.ai_problem}</p>
        ) : (
          <p className="small">The AI is writing it. You can also start yourself.</p>
        ))}
      <Fields
        call={call}
        fields={summary.fields}
        save={(name, value) => editSummary(call.id, name, value)}
      />
    </form>
  );
}
