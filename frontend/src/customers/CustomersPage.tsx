// Looking somebody up without a call: search for them, then see everything the call page would show.

import { useState } from "react";
import { getCustomer, searchCustomers } from "../api/backend.ts";
import { useLoaded } from "../api/useLoaded.ts";
import { History } from "../call/History.tsx";
import { Reasons } from "../call/Reasons.tsx";
import { useCompany } from "../company.ts";
import { day } from "../format.ts";
import { PastCallList, Problem } from "../past/PastCallsPage.tsx";
import { link } from "../router.ts";
import { SearchField } from "./SearchField.tsx";

export function CustomersPage() {
  const { things } = useCompany().profile;
  const [search, setSearch] = useState("");
  const { data, problem } = useLoaded(() => searchCustomers(search), search, 200);
  return (
    <div className="page">
      <h1>Customers</h1>
      <SearchField
        label="Search customers"
        placeholder={`A name, a city, a phone number or a number like ${things.example}`}
        value={search}
        onChange={setSearch}
      />
      {problem && <p role="alert">{problem}</p>}
      {data?.length === 0 && <p className="lead">Nobody matches “{search}”.</p>}
      <ul className="cards">
        {data?.map((customer) => (
          <li key={customer.id}>
            <a {...link(`/customers/${customer.id}`)}>
              <strong>{customer.name}</strong>
              <span className="small">{customer.city}</span>
            </a>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function CustomerPage({ id }: { id: number }) {
  const { data, problem } = useLoaded(() => getCustomer(id), String(id));
  if (problem) return <Problem>{problem}</Problem>;
  if (!data) return null;
  const { customer, calls, likely_reasons } = data;
  const facts = [
    customer.city,
    customer.languages && `Speaks ${customer.languages}`,
    customer.email_hint,
    `Customer since ${day(customer.customer_since)}`,
  ];
  return (
    <div className="page">
      <a {...link("/customers")} className="back">
        Customers
      </a>
      <h1>{customer.name}</h1>
      <p className="lead">{facts.filter(Boolean).join(" · ")}</p>
      <div className="two">
        <div className="stack">
          <Reasons reasons={likely_reasons} title="What is going on" />
          <section className="stack">
            <h2>Calls</h2>
            {calls.length > 0 ? <PastCallList calls={calls} /> : <p className="small">No calls yet.</p>}
          </section>
        </div>
        <div className="stack">
          <History customer={customer} />
        </div>
      </div>
    </div>
  );
}
