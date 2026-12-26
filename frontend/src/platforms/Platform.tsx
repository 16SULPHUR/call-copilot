// Tickets and orders, drawn the way they look in Shopify, HubSpot or Zoho Desk.
//
// These are drawings, not the real websites. You see at a glance which system a ticket ends up in, and
// clicking on one opens it. They keep their own light colours in dark mode, as the real ones do.

import { useState } from "react";
import type { Preview } from "../api/backend.ts";
import { rupees } from "../format.ts";
import { Icon } from "../shell/Icon.tsx";
import { Window } from "../shell/Window.tsx";
import { BrandLogo } from "./BrandLogo.tsx";
import { initials, lookOf, parcel, type Shown } from "./looks.ts";

type Props = { preview: Pick<Preview, "service" | "name" | "kind" | "is_example" | "records">; empty?: string };

export function Platform({ preview, empty }: Props) {
  const { service, name, kind, is_example, records } = preview;
  const [open, setOpen] = useState<Shown | null>(null);
  const look = lookOf(service);
  const Row = kind === "store" ? OrderRow : service === "hubspot" ? BoardCard : TicketRow;
  return (
    <>
      <div className={`platform ${service}`}>
        <Bar service={service} />
        <div className="platform-body">
          <p className="platform-title">
            {look.list} <span>{records.length}</span>
          </p>
          {records.length === 0 && <p className="platform-empty">{empty}</p>}
          <ul>
            {records.map((record) => (
              <li key={record.number}>
                <button type="button" onClick={() => setOpen(record)}>
                  <Row record={record} />
                </button>
              </li>
            ))}
          </ul>
        </div>
      </div>
      {/* Outside of the drawing, because this window belongs to our app and has its look. */}
      {open && (
        <Window
          className="platform-window"
          title={`${kind === "store" ? "Order" : "Ticket"} ${open.number} in ${name}`}
          onClose={() => setOpen(null)}
        >
          <OpenRecord service={service} isOrder={kind === "store"} record={open} />
          <p className="small">
            {is_example
              ? `An example with made-up data. We drew it to look like ${name}.`
              : `This is a real one from your account. We drew it to look like ${name}.`}
          </p>
        </Window>
      )}
    </>
  );
}

/** The bar at the top. Nothing in it can be clicked, so it is hidden from screen readers. */
function Bar({ service }: { service: string }) {
  return (
    <div className="platform-bar" aria-hidden="true">
      <BrandLogo service={service} />
      <span className="platform-search">
        <Icon name="search" />
        Search
      </span>
      <i />
    </div>
  );
}

function OrderRow({ record: { number, title, customer, state, since, price_paise } }: { record: Shown }) {
  const { text, tone } = parcel(state);
  return (
    <>
      <span className="row-ends">
        <strong>#{number}</strong>
        {price_paise != null && <b>{rupees(price_paise)}</b>}
      </span>
      <span>{title}</span>
      <span className="row-ends">
        <span className="faint">
          {customer} · {since}
        </span>
        <em className={tone}>{text}</em>
      </span>
    </>
  );
}

function BoardCard({ record: { number, title, customer, state, status, due } }: { record: Shown }) {
  return (
    <>
      <em className={state}>{status}</em>
      <strong>{title}</strong>
      <span className="faint">Ticket {number}</span>
      <span className="row-who">
        <Face name={customer} />
        {customer}
        {due && <span className="faint">Due {due}</span>}
      </span>
    </>
  );
}

function TicketRow({ record: { number, title, customer, state, status, since, due } }: { record: Shown }) {
  return (
    <>
      <Face name={customer} />
      <span className="row-text">
        <strong>{title}</strong>
        <span className="faint">
          #{number} · {customer} · {since}
        </span>
        <span className="row-ends">
          <em className={state}>{status}</em>
          {due && <span className="faint">Due {due}</span>}
        </span>
      </span>
    </>
  );
}

const Face = ({ name }: { name: string | null }) => (
  <span className="face" aria-hidden="true">
    {initials(name)}
  </span>
);

type OpenProps = { service: string; isOrder: boolean; record: Shown };

/** The whole ticket or order: its text on one side, the facts on the other. */
function OpenRecord({ service, isOrder, record }: OpenProps) {
  const { title, customer, state, status, since, notes, price_paise } = record;
  const look = lookOf(service);
  const label = isOrder ? parcel(state) : { text: status, tone: state };
  return (
    <div className={`platform open ${service}`}>
      <Bar service={service} />
      <div className="platform-body">
        <p className="open-title">
          <strong>{isOrder ? `#${record.number}` : title}</strong>
          <em className={label.tone}>{label.text}</em>
          {!isOrder && <span className="faint">#{record.number}</span>}
        </p>
        <div className="open-parts">
          <section>
            <h3>{look.story}</h3>
            {isOrder ? (
              <p className="row-ends">
                <span>{title}</span>
                {price_paise != null && <b>{rupees(price_paise)}</b>}
              </p>
            ) : (
              <>
                <p className="row-who">
                  <Face name={customer} />
                  <strong>{customer}</strong>
                  <span className="faint">{since}</span>
                </p>
                <p className="open-notes">{notes.replaceAll(" · ", "\n") || "No further notes."}</p>
              </>
            )}
          </section>
          <section>
            <h3>{look.about}</h3>
            <dl>
              {look.facts(record).map(
                ([name, value]) =>
                  value && (
                    <div key={name}>
                      <dt>{name}</dt>
                      <dd>{value}</dd>
                    </div>
                  ),
              )}
            </dl>
          </section>
        </div>
      </div>
    </div>
  );
}
