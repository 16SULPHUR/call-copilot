// Starting the demo. With several sample companies you choose one, and each button is one of them.

import type { AppInfo } from "../api/backend.ts";
import { Icon } from "../shell/Icon.tsx";

type Props = { samples: AppInfo["samples"]; busy: boolean; onStart: (company: string) => void };

export function DemoButtons({ samples, busy, onStart }: Props) {
  if (samples.length === 1) {
    return samples.map(({ key }) => (
      <button key={key} type="button" className="main" disabled={busy} onClick={() => onStart(key)}>
        Try the demo
        <Icon name="arrow" />
      </button>
    ));
  }
  return (
    <div className="samples">
      <h2 id="try-the-demo">Try the demo. Where do you work?</h2>
      <ul aria-labelledby="try-the-demo">
        {samples.map(({ key, name, about }) => (
          <li key={key}>
            <button type="button" disabled={busy} onClick={() => onStart(key)}>
              <span>
                <strong>{name}</strong>
                <span className="small">{about}</span>
              </span>
              <Icon name="arrow" />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
