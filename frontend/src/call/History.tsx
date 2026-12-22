// The customer's orders, requests and earlier contact.

import type { ReactNode } from "react";
import type { Customer, Order, ServiceRequest } from "../api/backend.ts";
import { day, rupees, words } from "../format.ts";

export function History({ customer }: { customer: Customer }) {
  return (
    <div className="history">
      <Panel title="Orders" empty="No orders yet.">
        {customer.orders.map((order) => (
          <OrderItem key={order.number} order={order} />
        ))}
      </Panel>
      <div>
        <Panel title="Requests" empty="No requests.">
          {customer.requests.map((request) => (
            <RequestItem key={request.reference} request={request} />
          ))}
        </Panel>
        <Panel title="Earlier contact" empty="No earlier contact.">
          {customer.contacts.map((contact) => (
            <li key={contact.happened_on + contact.summary}>
              <p>{contact.summary}</p>
              <p className="small">
                {contact.channel} · {day(contact.happened_on)}
              </p>
            </li>
          ))}
        </Panel>
      </div>
    </div>
  );
}

/** A titled list that says so when it has nothing in it, so an empty space never looks like a fault. */
function Panel({ title, empty, children }: { title: string; empty: string; children: ReactNode[] }) {
  return (
    <section className="panel">
      <h2>{title}</h2>
      {children.length > 0 ? <ul>{children}</ul> : <p className="small">{empty}</p>}
    </section>
  );
}

function OrderItem({ order }: { order: Order }) {
  const total = order.items.reduce((sum, item) => sum + item.price_paise * item.quantity, 0);
  return (
    <li>
      <p className="line">
        <strong>
          {order.items
            .map((item) => (item.quantity > 1 ? `${item.title} × ${item.quantity}` : item.title))
            .join(", ")}
        </strong>
        <span>{rupees(total)}</span>
      </p>
      <p>{orderState(order)}</p>
      <p className="small">
        {order.number} · {order.bought_through} · Ordered {day(order.placed_on)}
      </p>
    </li>
  );
}

function orderState(order: Order): string {
  if (order.delivered_on && order.status === "delivered") return `Delivered ${day(order.delivered_on)}`;
  if (order.status === "placed" || order.status === "shipped") {
    return `${words(order.status)}, promised by ${day(order.promised_on)}`;
  }
  return words(order.status);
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
