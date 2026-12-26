// The tickets and orders on the first page. Made up, like everything there.

import type { Platform } from "../platforms/Platform.tsx";

type Example = Parameters<typeof Platform>[0]["preview"];

const ticket = { price_paise: null };
const order = { due: null };

export const EXAMPLES: Example[] = [
  {
    service: "shopify",
    name: "Shopify",
    kind: "store",
    is_example: true,
    records: [
      { ...order, number: "HA1001", title: "Mixer grinder 750 W", customer: "Sunita Rao", state: "shipped", status: "Shipped", since: "16 Dec", notes: "Shipped, four days late", price_paise: 349900 },
      { ...order, number: "HA1005", title: "Induction cooktop", customer: "Anil Mehta", state: "placed", status: "Placed", since: "24 Dec", notes: "Not shipped yet", price_paise: 299900 },
      { ...order, number: "HA0998", title: "Electric kettle 1.5 L", customer: "Imran Qureshi", state: "returned", status: "Returned", since: "9 Dec", notes: "Returned, refund on its way", price_paise: 119900 },
    ],
  },
  {
    service: "hubspot",
    name: "HubSpot",
    kind: "help_desk",
    is_example: true,
    records: [
      { ...ticket, number: "101", title: "Complaint: Late delivery", customer: "Sunita Rao", state: "open", status: "New", since: "26 Dec", due: "27 Dec", notes: "Product: Mixer grinder 750 W\nCustomer wants: Fast delivery, no refund\nCall back from: 5:00 pm" },
      { ...ticket, number: "98", title: "Return of Electric kettle 1.5 L", customer: "Imran Qureshi", state: "in_progress", status: "Waiting on us", since: "18 Dec", due: "23 Dec", notes: "Reason: Defective\nCustomer wants: Refund\nNotes: The kettle leaks at the base." },
    ],
  },
  {
    service: "zoho",
    name: "Zoho Desk",
    kind: "help_desk",
    is_example: true,
    records: [
      { ...ticket, number: "204", title: "Fault: Nothing works", customer: "Neha Kulkarni", state: "open", status: "Open", since: "26 Dec", due: "27 Dec", notes: "Since: Yesterday evening\nAlready tried: Restarted the router\nTechnician from: 10:00 am" },
      { ...ticket, number: "203", title: "Moving house", customer: "Rohit Banerjee", state: "open", status: "Open", since: "24 Dec", due: "2 Jan", notes: "New address: 8 Example Road, Pune\nConnect on: 2 Jan" },
      { ...ticket, number: "199", title: "Bill or payment", customer: "Vikram Chauhan", state: "in_progress", status: "On Hold", since: "22 Dec", due: null, notes: "Topic: Paid, but switched off\nNotes: Waiting for the bank to confirm the payment." },
    ],
  },
];
