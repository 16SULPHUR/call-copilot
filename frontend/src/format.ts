// Turns the backend's values into text for people.

const dayFormat = new Intl.DateTimeFormat("en-IN", {
  day: "numeric",
  month: "short",
  year: "numeric",
  // "2026-12-22" is a day, not a moment. JavaScript reads it as midnight UTC, so it must also be
  // written in UTC. In a time zone behind UTC it would otherwise show the day before.
  timeZone: "UTC",
});

const rupeeFormat = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

/** "2026-12-22" becomes "22 Dec 2026". */
export const day = (value: string) => dayFormat.format(new Date(value));

/** 349900 paise becomes "₹3,499". */
export const rupees = (paise: number) => rupeeFormat.format(paise / 100);

/** "in_progress" becomes "In progress". */
export function words(value: string): string {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** The time between two moments, as minutes and seconds: "4:07". */
export function duration(from: string, to: string | number): string {
  const milliseconds = new Date(to).getTime() - new Date(from).getTime();
  // Never below zero, in case this computer's clock is slightly behind the backend's.
  const seconds = Math.max(0, Math.floor(milliseconds / 1000));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
}
