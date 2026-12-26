// What arrives in the connected systems: the newest tickets and orders, one card for each system.
//
// An admin sees real ones. A visitor of the demo sees their own made-up ones as an example, and next to
// it whether our real test account works. The page says which is which, because an example that looks
// real would be a lie. More about this in connections/previews.py in the backend.

import { getPreviews, type Preview } from "../api/backend.ts";
import { useLoaded } from "../api/useLoaded.ts";

type Props = { title: string; children: string };

export function Previews({ title, children }: Props) {
  const { data, problem } = useLoaded(getPreviews, "previews");
  if (problem) return <p role="alert">{problem}</p>;
  if (!data || data.length === 0) return null;
  return (
    <section className="previews" aria-labelledby="previews">
      <h2 id="previews">{title}</h2>
      <p className="lead">{children}</p>
      <ul>
        {data.map((preview) => (
          <Card key={preview.service} preview={preview} />
        ))}
      </ul>
    </section>
  );
}

function Card({ preview: { name, kind, is_example, works, records } }: { preview: Preview }) {
  const what = kind === "store" ? "Orders" : "Tickets";
  return (
    <li>
      <p className="preview-head">
        <strong>{name}</strong>
        <Health works={works} />
      </p>
      <p className="small">{is_example ? `${what}, as an example` : `Newest ${what.toLowerCase()}`}</p>
      {records.length === 0 && works !== false && (
        <p>{kind === "store" ? "No orders yet." : "Nothing open. Approve a form in a call, and it appears here."}</p>
      )}
      <ul>
        {records.map((record) => (
          <li key={record.number}>
            <strong>{record.title}</strong>
            <span className="small">
              {record.number} · {record.details}
            </span>
          </li>
        ))}
      </ul>
    </li>
  );
}

/** In words and not only as a coloured dot, which would tell some people nothing. */
function Health({ works }: { works: Preview["works"] }) {
  if (works === null) return <span className="health">No account connected</span>;
  return works ? (
    <span className="health works">Works</span>
  ) : (
    <span className="health broken">Doesn't answer</span>
  );
}
