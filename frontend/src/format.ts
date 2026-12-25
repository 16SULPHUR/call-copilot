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

/** "17:00" becomes "5:00 pm". */
export function clock(value: string): string {
  const [hour = 0, minute = 0] = value.split(":").map(Number);
  return `${hour % 12 || 12}:${String(minute).padStart(2, "0")} ${hour < 12 ? "am" : "pm"}`;
}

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

const momentFormat = new Intl.DateTimeFormat("en-IN", {
  weekday: "short",
  day: "numeric",
  month: "short",
  hour: "numeric",
  minute: "2-digit",
});

/** A moment, in the time zone of whoever is looking: "Tue, 22 Dec, 4:10 pm". */
export const moment = (value: string) => momentFormat.format(new Date(value));

const weekdayFormat = new Intl.DateTimeFormat("en-IN", { weekday: "short", timeZone: "UTC" });

/** "2026-12-22" becomes "Tue". */
export const weekday = (value: string) => weekdayFormat.format(new Date(value));

/** 75 becomes "1:15". */
export const seconds = (value: number) => duration(new Date(0).toISOString(), value * 1000);

/** 4000 becomes "1 h 7 min". */
export function hours(value: number): string {
  const minutes = Math.round(value / 60);
  return minutes < 60 ? `${minutes} min` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}

/** How far away a day is, seen from today: "3 days late", "Today", "Tomorrow", "In 4 days". */
export function dueIn(value: string | null, today: string): string {
  if (!value) return "No date";
  const days = Math.round((Date.parse(value) - Date.parse(today)) / 86_400_000);
  if (days < 0) return days === -1 ? "1 day late" : `${-days} days late`;
  return days === 0 ? "Today" : days === 1 ? "Tomorrow" : `In ${days} days`;
}
