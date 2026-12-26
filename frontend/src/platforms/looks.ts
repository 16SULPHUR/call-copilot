// What differs between the systems when we draw them: their own words for the same things. The colours
// and shapes are in styles/platforms.css.
//
// A system that isn't in this list still works. It is drawn plainly.

import type { Preview } from "../api/backend.ts";

export type Shown = Preview["records"][number];

export type Look = {
  list: string; // the heading above the list
  about: string; // the heading above the facts of one record
  story: string; // the heading above its text
  facts: (record: Shown) => [label: string, value: string | null | undefined][];
};

const HUBSPOT: Look = {
  list: "Tickets",
  about: "About this ticket",
  story: "Description",
  facts: ({ status, since, due, customer }) => [
    ["Ticket status", status],
    ["Create date", since],
    ["Due date", due],
    ["Contact", customer],
  ],
};

const ZOHO: Look = {
  list: "All Tickets",
  about: "Ticket Properties",
  story: "Conversation",
  facts: ({ status, since, due, customer }) => [
    ["Contact Name", customer],
    ["Status", status],
    ["Created Time", since],
    ["Due Date", due],
    ["Channel", "Phone"],
  ],
};

const SHOPIFY: Look = {
  list: "Orders",
  about: "Customer",
  story: "Items",
  facts: ({ customer, since, notes }) => [
    ["Name", customer],
    ["Date", since],
    ["Delivery", notes],
  ],
};

const PLAIN: Look = { ...HUBSPOT, about: "Facts" };

export const lookOf = (service: string): Look =>
  ({ hubspot: HUBSPOT, zoho: ZOHO, shopify: SHOPIFY })[service] ?? PLAIN;

/** The coloured label of an order. Shopify only knows two: still here, or sent. */
export function parcel(state: string): { text: string; tone: string } {
  if (state === "placed") return { text: "Unfulfilled", tone: "waiting" };
  if (state === "cancelled") return { text: "Canceled", tone: "over" };
  if (state === "returned") return { text: "Returned", tone: "over" };
  return { text: "Fulfilled", tone: "over" };
}

export const initials = (name: string | null) =>
  (name ?? "?")
    .split(" ")
    .map((part) => part[0])
    .slice(0, 2)
    .join("");
