import { defineStore } from "pinia";

import { HTTP } from "@/api/v4/base";

/*
 * The comics an answer speaks for: the ones it writes or skips. Mirrors the
 * daemon's ``answered_comics``.
 *
 * A skip, or a Pick that names a volume, speaks for every comic waiting on
 * the question. A Pick with no volume, or an id entered by hand, names one
 * issue: it answers the representative and the rest is asked again. On a
 * prompt that was itself asked again, a Pick with no volume answers none.
 */
export function answeredComics(prompt, action, chosenVolumeId) {
  const comics = promptComics(prompt);
  const isWithVolume = (chosenVolumeId ?? "") !== "";
  if (action === "skip" || (action === "choose" && isWithVolume)) return comics;
  if (action === "choose" && prompt?.requeued) return [];
  return comics.slice(0, 1);
}

/*
 * The document title with a "(N) " prefix while N matches wait for review, so
 * a background tab announces them. No title, nothing to prefix.
 */
export function pendingTitle(count, title) {
  return title && count > 0 ? `(${count}) ${title}` : title;
}

/*
 * Every comic one match-review prompt answers for, representative first.
 *
 * Comicbox fingerprints a deferred prompt at series level on purpose, so one
 * question stands for every issue of that series in the batch. Prompts cached
 * before the list existed carry only the representative, which reads as a
 * one-comic list.
 */
export function promptComics(prompt) {
  const comics = prompt?.comics;
  if (comics?.length) return comics;
  return prompt?.pk == undefined ? [] : [{ pk: prompt.pk, path: prompt.path }];
}

/*
 * One asking of a prompt: its fingerprint and its representative comic.
 *
 * An answer that names one issue (a Pick with no volume, or an id entered by
 * hand) writes the representative, and the rest of the series is asked again
 * under the same fingerprint with its first follower as the representative.
 * A fingerprint alone would keep that re-asked prompt hidden as answered.
 */
export function promptKey(prompt) {
  return `${prompt?.fingerprint ?? ""}:${prompt?.pk ?? ""}`;
}

export const useOnlineTagStore = defineStore("onlineTag", {
  state: () => ({
    activeSessionId: null,
    pendingPrompts: [],
    promptDialogOpen: false,
    // Prompts the admin just answered, by promptKey. The daemon removes
    // answered prompts from its cache only when it gets a chance (a busy scan
    // defers that to between comics), so a re-fetch can briefly resurrect
    // one. We suppress these until the backend stops returning them — see
    // loadPrompts.
    recentlyResolved: [],
    // Live (or last-finished) status snapshot for the admin Tagging-tab
    // status table: batch progress, per-source rate state, and a capped
    // per-comic list. Null until a scan has run.
    snapshot: null,
    // Optimistic per-comic resolution overlay for the status table, shaped
    // like the server's record: {pk: {status, sources: {source: status}}} of
    // user_matched|user_skipped. The daemon can't record a resolution until it
    // drains the task queue (stalled during a rate-limit wait), so without
    // this the table lagged a full resolution behind. Pruned in loadSnapshot
    // once the server snapshot reflects the same outcome.
    locallyResolved: {},
    // The in-flight snapshot GET, so a burst of notifications coalesces into
    // one request instead of a pile of redundant ones. Not rendered.
    _snapshotRequest: null,
    // Monotonic id of the newest prompt fetch. Notifications arrive faster
    // than the round trip (every deferral pushes one), and responses can land
    // out of order, so an older list must never overwrite a newer one. Not
    // rendered.
    _promptsRequestId: 0,
  }),
  getters: {
    pendingComicCount(state) {
      // Comics, not questions: one question can hold a whole series, and the
      // Tagging tab counts the rows it will mark for review. A prompt that
      // names no comic at all still counts as one thing to look at, so a
      // malformed cache entry can't make a visible queue read as empty.
      return state.pendingPrompts.reduce(
        (total, prompt) => total + Math.max(promptComics(prompt).length, 1),
        0,
      );
    },
  },
  actions: {
    async startSession({
      collection,
      pks,
      sources,
      mode,
      effort,
      promptsMode,
      deleteOriginal,
      mergeAllSources,
      rename,
      ids,
      rematch,
    }) {
      // ``ids`` pins an issue id per source ({metron: "metron:123"}, single
      // comic only): those sources are fetched by id and the rest are
      // searched, in one lookup, so a mixed run still merges. ``rematch``
      // searches the rest even where the comic holds their issue id.
      const response = await HTTP.post("/admin/tag-sessions/start", {
        collection,
        pks: pks.map(String),
        sources,
        mode,
        effort,
        promptsMode,
        deleteOriginal,
        mergeAllSources,
        rename,
        ids: ids || {},
        rematch: Boolean(rematch),
      });
      this.activeSessionId = response.data.sessionId;
      return response.data;
    },
    async discoverSession() {
      const response = await HTTP.get("/admin/tag-sessions");
      const sid = response.data.sessionId;
      this.activeSessionId = sid || null;
      return sid;
    },
    async loadPrompts() {
      /*
       * Pending prompts persist in the cache independently of any running
       * scan, so they're fetched globally — no active session required. They
       * survive daemon restarts and page reloads until answered or skipped.
       */
      const requestId = ++this._promptsRequestId;
      const response = await HTTP.get("/admin/tag-prompts", {
        params: { ts: Date.now() },
      });
      // A newer fetch already landed; this one is stale by definition.
      if (requestId !== this._promptsRequestId) return;
      const raw = response.data.prompts || [];
      // Reconcile against optimistic local resolutions. Drop any
      // recently-answered prompt the backend still echoes (it's lagging),
      // and forget the suppression once it's actually gone — a drifted
      // re-queue returns under a *new* fingerprint, and the rest of a series
      // asked again under a new representative, so both surface normally.
      const rawKeys = new Set(raw.map((p) => promptKey(p)));
      this.recentlyResolved = this.recentlyResolved.filter((key) =>
        rawKeys.has(key),
      );
      this.pendingPrompts = raw.filter(
        (p) => !this.recentlyResolved.includes(promptKey(p)),
      );
      /*
       * Only ever closes the dialog; it opens from a click on a Review
       * button. Opening it on every deferral interrupted browsing in every
       * admin tab for the length of a large run.
       *
       * Nothing left to review: close rather than leave the dialog sitting
       * on an empty list. The queue empties behind this tab's back all the
       * time — another tab answered, or the daemon resolved the last one —
       * and the dialog used to stay open showing a spinner that no
       * notification would ever end.
       */
      if (this.pendingPrompts.length === 0) {
        this.promptDialogOpen = false;
      }
    },
    rememberResolved(prompt) {
      const key = promptKey(prompt);
      if (prompt?.fingerprint && !this.recentlyResolved.includes(key)) {
        this.recentlyResolved.push(key);
      }
    },
    rememberLocalOutcome(pk, status, source) {
      // Optimistic status-table overlay until the daemon records it. Merged
      // per source rather than replaced: under merge-all-sources one comic can
      // raise a prompt per source, and resolving the second must not blank the
      // first source's column. A match outranks a skip, as on the server.
      if (pk === undefined || pk === null) return;
      const previous = this.locallyResolved[pk];
      const sources = { ...previous?.sources };
      if (source) sources[source] = status;
      const seen = [...Object.values(sources), previous?.status, status];
      this.locallyResolved = {
        ...this.locallyResolved,
        [pk]: {
          status: seen.includes("user_matched") ? "user_matched" : status,
          sources,
        },
      };
    },
    // Callers pass null for "no volume"; a default parameter only catches
    // undefined and would post the string "null".
    async resolvePrompt(fingerprint, action, payload, chosenVolumeId) {
      // Answering a prompt is decoupled from any scan: the server applies the
      // chosen match in a fresh session and writes that one comic.
      const prompt = this.pendingPrompts.find(
        (p) => p.fingerprint === fingerprint,
      );
      await HTTP.post(`/admin/tag-prompts/${fingerprint}`, {
        action,
        payload: String(payload ?? ""),
        chosenVolumeId: String(chosenVolumeId ?? ""),
      });
      const answered = answeredComics(prompt, action, chosenVolumeId);
      // A re-asked prompt picked with no volume answers none of its comics
      // and is asked again as it stands: suppressing it would hide it.
      if (!prompt?.requeued || answered.length > 0) {
        this.rememberResolved(prompt);
      }
      // A skip, or a pick with a volume, covers every comic of the series
      // that asked, so every one of their rows leaves "needs review" at once
      // rather than one per click. A pick that names one issue covers one.
      const status = action === "skip" ? "user_skipped" : "user_matched";
      for (const comic of answered) {
        this.rememberLocalOutcome(comic.pk, status, prompt?.source);
      }
      this.dropPrompt(fingerprint);
    },
    async resolvePromptByIds(fingerprint, ids) {
      /*
       * None of the candidates was right: the admin entered the issue by id
       * or URL, beside its source ({metron: "123", comicvine: "4000-5"}).
       * An id names one issue, so it answers the representative alone; the
       * rest of a series is asked again, first in the queue. A 400 (an id
       * that isn't one, or a source with no key) throws and changes nothing
       * here, so the prompt and its text stay for another try.
       */
      const prompt = this.pendingPrompts.find(
        (p) => p.fingerprint === fingerprint,
      );
      await HTTP.post(`/admin/tag-prompts/${fingerprint}`, {
        action: "manual",
        ids,
      });
      this.rememberResolved(prompt);
      // Only the representative: its followers go back to needs-review, so
      // an optimistic match on them would never agree with the server. Each
      // entered source matched, and the source that asked, given no id of
      // its own, skipped.
      const [representative] = answeredComics(prompt, "manual", null);
      for (const source of Object.keys(ids)) {
        this.rememberLocalOutcome(representative?.pk, "user_matched", source);
      }
      if (prompt?.source && !Object.hasOwn(ids, prompt.source)) {
        this.rememberLocalOutcome(
          representative?.pk,
          "user_skipped",
          prompt.source,
        );
      }
      this.dropPrompt(fingerprint);
    },
    dropPrompt(fingerprint) {
      this.pendingPrompts = this.pendingPrompts.filter(
        (p) => p.fingerprint !== fingerprint,
      );
      if (this.pendingPrompts.length === 0) {
        this.promptDialogOpen = false;
      }
    },
    async pauseSession() {
      // Stops the in-flight scan, keeping the unprocessed comics resumable;
      // lingering prompts are left intact. The status-table pause has no
      // activeSessionId in hand (that's only set on start/reconnect discovery),
      // so fall back to the snapshot's id.
      const sessionId = this.activeSessionId || this.snapshot?.sessionId;
      if (!sessionId) return;
      await HTTP.delete(`/admin/tag-sessions/${sessionId}`);
      this.activeSessionId = null;
    },
    async resumeSession() {
      // Re-run the comics a paused/interrupted scan never reached. The server
      // rebuilds the batch from its stored resume descriptor (remaining pks +
      // original params) and returns a fresh session id.
      const response = await HTTP.post("/admin/tag-sessions/resume");
      this.activeSessionId = response.data.sessionId || null;
      return response.data;
    },
    async dismissSession() {
      // Clear the status table for a paused/finished session. Optimistically
      // drop the local snapshot; the daemon clears the cache + resume state.
      await HTTP.post("/admin/tag-sessions/dismiss");
      this.snapshot = null;
      this.activeSessionId = null;
    },
    async skipAllPrompts() {
      await HTTP.post("/admin/tag-prompts/skip-all");
      for (const p of this.pendingPrompts) {
        this.rememberResolved(p);
        for (const comic of promptComics(p)) {
          this.rememberLocalOutcome(comic.pk, "user_skipped", p.source);
        }
      }
      this.pendingPrompts = [];
      this.promptDialogOpen = false;
    },
    async loadSnapshot() {
      /*
       * The daemon publishes a JSON snapshot of the running (or last-finished)
       * scan to the tagging cache on each status update; this reads that single
       * key. Independent of any in-memory session, so it survives reloads and
       * keeps the final tally after a batch ends (snapshot.active === false).
       *
       * Coalesced: notifications can arrive faster than the round trip (a
       * source starting a lookup pushes one), and each request re-reads the
       * prompt cache and re-walks every row server-side. Callers awaiting
       * during a fetch get that fetch's result rather than a second one.
       */
      if (this._snapshotRequest) return this._snapshotRequest;
      const request = HTTP.get("/admin/tag-sessions/snapshot", {
        params: { ts: Date.now() },
      });
      this._snapshotRequest = (async () => {
        try {
          const response = await request;
          this.snapshot = response.data.snapshot || null;
          this.pruneLocallyResolved();
          return this.snapshot;
        } finally {
          this._snapshotRequest = null;
        }
      })();
      return this._snapshotRequest;
    },
    pruneLocallyResolved() {
      // Forget an optimistic overlay once the authoritative snapshot agrees
      // (or the comic is gone); keep it while the server is still catching up.
      const byPk = new Map(
        (this.snapshot?.comics || []).map((c) => [c.pk, c.status]),
      );
      const next = {};
      for (const [pk, entry] of Object.entries(this.locallyResolved)) {
        const serverStatus = byPk.get(Number(pk));
        if (serverStatus !== undefined && serverStatus !== entry.status) {
          next[pk] = entry;
        }
      }
      this.locallyResolved = next;
    },
    async refresh() {
      // Sync transient tagging state after a (re)connect: which scan (if any)
      // is live, plus any prompts still awaiting an answer and the status
      // snapshot for the Tagging-tab table.
      await this.discoverSession();
      await this.loadPrompts();
      await this.loadSnapshot();
    },
    onPromptNotification() {
      // A prompt change (new deferral, or a resolution the daemon just
      // processed) also moves the status table — refresh both. Skips produce
      // no write activity, so this notification is the only signal the table
      // gets that a skip landed.
      this.loadPrompts();
      // Best-effort: a failed refresh is dropped.
      void this.loadSnapshot().catch(() => {});
    },
  },
});
