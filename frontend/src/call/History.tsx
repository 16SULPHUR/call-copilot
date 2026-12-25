// The customer's orders, requests and earlier contact.

import type { ReactNode } from "react";
import type { Call, Contact, Customer, Order, ServiceRequest } from "../api/backend.ts";
import { outcomeName, useCompany } from "../company.ts";
import { day, rupees, words } from "../format.ts";
import { OrderActions } from "./OrderActions.tsx";

/** With a call, there are also buttons for what can be done now. */
export function History({ customer, call }: { customer: Customer; call?: Call }) {
  const { things } = useCompany().profile;
  return (
    <>
      <Panel title={words(things.many)} empty={`No ${things.many} yet.`}>
        {customer.orders.map((order) => (
          <OrderItem key={order.number} order={order} call={call} />
        ))}
      </Panel>
      {/* The help desk is another system than the shop, so it can be down on its own. */}
      {customer.problem && <p className="warning">{customer.problem}</p>}
      <Panel title="Requests" empty="No requests.">
        {customer.requests.map((request) => (
          <RequestItem key={request.reference} request={request} />
        ))}
      </Panel>
      <Panel title="Earlier contact" empty="No earlier contact.">
        {customer.contacts.map((contact) => (
          <ContactItem key={contact.id ?? contact.summary} contact={contact} />
        ))}
      </Panel>
    </>
  );
}

/** A titled list that says so when it has nothing in it, so an empty space never looks like a fault. */
export function Panel({ title, empty, children }: { title: string; empty: string; children: ReactNode[] }) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      {children.length > 0 ? <ul>{children}</ul> : <p className="small">{empty}</p>}
    </section>
  );
}

function OrderItem({ order, call }: { order: Order; call: Call | undefined }) {
  const { things } = useCompany().profile;
  const total = order.items.reduce((sum, item) => sum + item.price_paise * item.quantity, 0);
  return (
    <li>
      <p className="line">
        <strong>
          {order.items
            .map((item) => (item.quantity > 1 ? `${item.title} × ${item.quantity}` : item.title))
            .join(", ")}
        </strong>
        <span>
          {rupees(total)}
          {things.price_note}
        </span>
      </p>
      {/* The backend writes these sentences, because it knows which facts this company keeps. */}
      <p>{order.line}</p>
      <p className="small">{order.details}</p>
      {order.items.map(
        (item) =>
          item.details && (
            <p key={item.title} className="small">
              {order.items.length > 1 && `${item.title}: `}
              {item.details}
            </p>
          ),
      )}
      {call && <OrderActions call={call} number={order.number} />}
    </li>
  );
}

function RequestItem({ request }: { request: ServiceRequest }) {
  const details = [
    request.reference,
    request.order_number,
    // A closed request's due date no longer matters.
    request.due_on && request.status !== "closed" && `Due ${day(request.due_on)}`,
  ].filter(Boolean);
  return (
    <li>
      <p className="line">
        <strong>{request.subject}</strong>
        <span>{words(request.status)}</span>
      </p>
      <p>{request.notes}</p>
      <p className="small">{details.join(" · ")}</p>
    </li>
  );
}

function ContactItem({ contact }: { contact: Contact }) {
  const { profile } = useCompany();
  const { promise, promise_on, outcome } = contact;
  const details = [contact.channel, day(contact.happened_on), outcome && outcomeName(profile, outcome)];
  return (
    <li>
      <p>{contact.summary}</p>
      {promise && (
        <p>
          We promised: {promise}
          {promise_on && ` (by ${day(promise_on)})`}
          {contact.promise_kept_on && ". Done."}
        </p>
      )}
      <p className="small">{details.filter(Boolean).join(" · ")}</p>
    </li>
  );
}
