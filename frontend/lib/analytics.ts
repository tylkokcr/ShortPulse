/**
 * The site's own visit counter (backend routes/analytics.py): a page path
 * and, on a visitor's first page, where they came from. No cookie, no id
 * kept in the browser, nothing sent anywhere but our own API.
 *
 * Not sent at all when the browser asks not to be tracked, or on the
 * browser of someone who runs the site (set by opening /admin), so their
 * own clicking about does not count as visitors.
 */

const NO_COUNT = "sp-no-count";

/** The steps counted towards a purchase; the backend drops anything else. */
export type SiteEvent =
  | "plan_requested"
  | "render_started"
  | "checkout_start"
  | "rating_sent";

function counting(): boolean {
  if (typeof window === "undefined") return false;
  if (navigator.doNotTrack === "1" || (navigator as { globalPrivacyControl?: boolean }).globalPrivacyControl)
    return false;
  try {
    return localStorage.getItem(NO_COUNT) !== "1";
  } catch {
    return true;
  }
}

function send(body: Record<string, string | undefined>) {
  if (!counting()) return;
  const data = JSON.stringify(body);
  try {
    const sent = navigator.sendBeacon?.("/api/t", new Blob([data], { type: "application/json" }));
    if (sent) return;
  } catch {
    // fall through to fetch
  }
  fetch("/api/t", { method: "POST", body: data, headers: { "content-type": "application/json" }, keepalive: true }).catch(
    () => {}
  );
}

let first = true;

/** One page seen. The referrer and campaign go with the first page only. */
export function pageview(path: string, locale: string) {
  const params = new URLSearchParams(window.location.search);
  send({
    k: "v",
    p: path,
    l: locale,
    r: first ? document.referrer || undefined : undefined,
    // utm_source only: ?ref= is somebody's invite code, not a campaign.
    s: first ? params.get("utm_source") || undefined : undefined,
  });
  first = false;
}

/** One step towards a purchase. */
export function track(name: SiteEvent) {
  send({ k: "e", n: name, p: window.location.pathname });
}

/** Stop counting this browser (someone who runs the site). */
export function excludeThisBrowser() {
  try {
    localStorage.setItem(NO_COUNT, "1");
  } catch {
    // private mode: nothing to keep it in
  }
}
