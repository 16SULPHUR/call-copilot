// What arrives in the connected systems: the newest tickets and orders, each drawn like the system it is in.
//
// An admin sees real ones. A visitor of the demo sees their own made-up ones as an example, and next to
// it whether our real test account works. The page says which is which, because an example that looks
// real would be a lie. More about this in connections/previews.py in the backend.

import { getPreviews, type Preview } from "../api/backend.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { BrandLogo } from "../platforms/BrandLogo.tsx";
import { Platform } from "../platforms/Platform.tsx";

type Props = {
  title: string;
  children: string;
  keepRoom?: boolean; // for a place above other things, which would jump down when this arrives
};

export function Previews({ title, children, keepRoom }: Props) {
  const { data, problem } = useLoaded(getPreviews, "previews");
  if (problem) return <p role="alert">{problem}</p>;
  if (!data) return keepRoom ? <p className="previews-room">Looking at your systems…</p> : null;
  if (data.length === 0) return null;
  return (
    <section className="previews" aria-labelledby="previews">
      <div>
        <h2 id="previews">{title}</h2>
        <p className="small">{children}</p>
      </div>
      <ul>
        {data.map((preview) => (
          <li key={preview.service}>
            <p className="preview-head">
              <BrandLogo service={preview.service} />
              <strong>{preview.name}</strong>
              <Health works={preview.works} />
            </p>
            <Platform preview={preview} empty={nothing(preview)} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function nothing({ kind, works }: Preview): string {
  if (works === false) return "We can't look inside right now.";
  return kind === "store" ? "No orders yet." : "Nothing open. Approve a form in a call, and it appears here.";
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
