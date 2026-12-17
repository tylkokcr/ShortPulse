/**
 * Keeps the site alive under browser translation.
 *
 * Google Translate (built into Chrome, offered to anyone whose browser
 * language differs from the page's) replaces each text node with a
 * <font> wrapping a translated copy. React still holds the original node,
 * and the next time it removes or inserts next to it — a plan appearing,
 * a button changing its label — the DOM call throws "The node to be
 * removed is not a child of this node" and the whole page falls to the
 * error screen. Found 2026-12-17 on /pl translated to Turkish: asking for
 * a plan took the studio down. A Turkish visitor on the English page, or
 * anyone in a language we do not have, hit the same.
 *
 * The usual workaround (facebook/react#11538): when the node has already
 * been moved, do nothing instead of throwing. React's own bookkeeping
 * does not depend on the call succeeding, and the stale translated text is
 * replaced on the next render of that part. Inlined in the head so it is in
 * place before React's first commit; plain string, like ACCENT_BOOT_SCRIPT.
 */
export const TRANSLATE_GUARD_SCRIPT = `
try {
  if (typeof Node === "function" && Node.prototype) {
    var rc = Node.prototype.removeChild;
    Node.prototype.removeChild = function (child) {
      if (child.parentNode !== this) return child;
      return rc.apply(this, arguments);
    };
    var ib = Node.prototype.insertBefore;
    Node.prototype.insertBefore = function (node, ref) {
      if (ref && ref.parentNode !== this) return ib.call(this, node, null);
      return ib.apply(this, arguments);
    };
  }
} catch (e) {}
`.trim();
