/**
 * Times for planned posts, between an `<input type="datetime-local">` and
 * the API.
 *
 * The input speaks the browser's local time without a zone; the API wants
 * a zone, so "19:00" reaches the server as the user's 19:00. Converting via
 * Date does exactly that: it reads the string as local and writes UTC.
 */

const pad = (n: number) => String(n).padStart(2, "0");

/** A Date as the value a datetime-local input shows. */
export function toLocalInput(date: Date): string {
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

/** A datetime-local value as an ISO time the API accepts; null if empty. */
export function fromLocalInput(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date.toISOString();
}

/** Where the picker starts: 19:00 today, or tomorrow once that is near. */
export function defaultPlanTime(now = new Date()): string {
  const at = new Date(now);
  at.setHours(19, 0, 0, 0);
  if (at.getTime() - now.getTime() < 60 * 60 * 1000) at.setDate(at.getDate() + 1);
  return toLocalInput(at);
}

/** The earliest a picker allows: a couple of minutes from now. */
export function minPlanTime(now = new Date()): string {
  return toLocalInput(new Date(now.getTime() + 2 * 60 * 1000));
}

/** How a planned time reads in a list: "Sat 20 Dec, 19:00". */
export function formatPlanTime(iso: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

/** Whether a planned time is far enough ahead for the server to take it. */
export function isFutureEnough(iso: string | null): iso is string {
  return iso !== null && new Date(iso).getTime() >= Date.now() + 60_000;
}
