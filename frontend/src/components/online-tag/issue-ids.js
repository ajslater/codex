/*
 * What an issue id typed beside one source says about itself.
 *
 * Cheap mirrors of the backend parser's self-identifying forms
 * (``codex/views/admin/identifier_parse.py``), so a field can move a pasted
 * url to the right source and flag what it cannot read before the server
 * does. The server stays the judge: it parses every id again.
 */
import { SUPPORTED_SOURCES } from "@/components/online-tag/source-labels";

// How a checked source is used: searched, or tagged by an issue id.
export const SEARCH = "search";
export const BY_ID = "id";

const BARE_ID_RE = /^\d+$/u;
// A bare 4000-NNN is Comic Vine's issue code.
const COMICVINE_ISSUE_RE = /^4000-\d+$/u;

/**
The source a token names on its own, or null.

A source's name is in its own urls and ``source:`` prefixes. Null for a
bare number, which belongs to whichever field it was typed in, and for
anything unrecognizable.
*/
export function detectSource(token) {
  const t = String(token ?? "")
    .trim()
    .toLowerCase();
  if (!t) return null;
  const named = SUPPORTED_SOURCES.find((source) => t.includes(source));
  if (named) return named;
  if (COMICVINE_ISSUE_RE.test(t)) return "comicvine";
  return null;
}

/**
Where a token typed in ``source``'s field belongs.

``{ source }`` names the field it belongs in, which is ``source`` itself
for a bare number or a token naming it. ``{ source: null }`` is a token
that is neither a number nor any source's. An empty token belongs nowhere.
*/
export function tokenSource(token, source) {
  const t = String(token ?? "").trim();
  if (!t) return { source: null, empty: true };
  if (BARE_ID_RE.test(t)) return { source, empty: false };
  return { source: detectSource(t), empty: false };
}
