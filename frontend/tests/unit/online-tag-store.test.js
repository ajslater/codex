/*
 * Tests for the online-tag store's match-review reconciliation.
 *
 * The daemon removes an answered prompt from its cache only when it gets a
 * turn (a busy scan defers that to between comics), so a re-fetch can briefly
 * resurrect a prompt the admin just answered — which flashed stale entries
 * into the match-review dialog. The store suppresses recently-resolved
 * fingerprints until the backend stops echoing them, while letting a drifted
 * re-queue (a *new* fingerprint) through.
 */
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/v4/base", () => ({
  HTTP: { get: vi.fn(), post: vi.fn(), delete: vi.fn() },
}));

import { HTTP } from "@/api/v4/base";
import {
  answeredComics,
  pendingTitle,
  promptKey,
  useOnlineTagStore,
} from "@/stores/online-tag";

const fps = (store) => store.pendingPrompts.map((p) => p.fingerprint);
const key = (fingerprint, pk) => promptKey({ fingerprint, pk });
const promptsResponse = (...fingerprints) => ({
  data: { prompts: fingerprints.map((fingerprint) => ({ fingerprint })) },
});

beforeEach(() => {
  setActivePinia(createPinia());
  vi.clearAllMocks();
});

describe("useOnlineTagStore — resolution reconciliation", () => {
  it("does not resurrect a just-answered prompt that the backend still echoes", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [{ fingerprint: "a" }, { fingerprint: "b" }];
    HTTP.post.mockResolvedValue({});

    await store.resolvePrompt("a", "skip", null, null);
    expect(fps(store)).toEqual(["b"]);
    expect(store.recentlyResolved).toContain(key("a"));

    // Backend lagging: still returns the resolved prompt.
    HTTP.get.mockResolvedValue(promptsResponse("a", "b"));
    await store.loadPrompts();
    expect(fps(store)).toEqual(["b"]); // "a" stays suppressed
    expect(store.recentlyResolved).toEqual([key("a")]); // still echoed → kept

    // Backend catches up and drops it.
    HTTP.get.mockResolvedValue(promptsResponse("b"));
    await store.loadPrompts();
    expect(fps(store)).toEqual(["b"]);
    expect(store.recentlyResolved).toEqual([]); // gone → forgotten
  });

  it("lets a drifted re-queue under a new fingerprint through", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [{ fingerprint: "a" }];
    HTTP.post.mockResolvedValue({});
    await store.resolvePrompt("a", "choose", 0, null);

    // The match drifted; the daemon re-queued a fresh prompt as "a2".
    HTTP.get.mockResolvedValue(promptsResponse("a2"));
    await store.loadPrompts();
    expect(fps(store)).toEqual(["a2"]);
  });

  it("remembers every fingerprint when skipping all", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [{ fingerprint: "x" }, { fingerprint: "y" }];
    store.promptDialogOpen = true;
    HTTP.post.mockResolvedValue({});

    await store.skipAllPrompts();
    expect(store.pendingPrompts).toEqual([]);
    expect(store.promptDialogOpen).toBe(false);
    expect(store.recentlyResolved).toEqual(
      expect.arrayContaining([key("x"), key("y")]),
    );

    // A lagging echo of both is fully suppressed.
    HTTP.get.mockResolvedValue(promptsResponse("x", "y"));
    await store.loadPrompts();
    expect(fps(store)).toEqual([]);
  });

  it("stores the snapshot from loadSnapshot", async () => {
    const store = useOnlineTagStore();
    HTTP.get.mockResolvedValue({ data: { snapshot: { active: true } } });
    await store.loadSnapshot();
    expect(store.snapshot).toEqual({ active: true });
  });

  it("pauses using the snapshot session id when no active session is tracked", async () => {
    const store = useOnlineTagStore();
    store.activeSessionId = null;
    store.snapshot = { sessionId: "sid-9", active: true };
    HTTP.delete.mockResolvedValue({});

    await store.pauseSession();
    expect(HTTP.delete).toHaveBeenCalledWith("/admin/tag-sessions/sid-9");
    expect(store.activeSessionId).toBeNull();
  });

  it("resumes by posting to the resume endpoint and tracks the new session", async () => {
    const store = useOnlineTagStore();
    HTTP.post.mockResolvedValue({
      data: { sessionId: "sid-new", comicCount: 12 },
    });

    const result = await store.resumeSession();
    expect(HTTP.post).toHaveBeenCalledWith("/admin/tag-sessions/resume");
    expect(store.activeSessionId).toBe("sid-new");
    expect(result.comicCount).toBe(12);
  });

  it("dismisses by posting and clearing local snapshot state", async () => {
    const store = useOnlineTagStore();
    store.snapshot = { active: false, resumable: true };
    store.activeSessionId = "sid-1";
    HTTP.post.mockResolvedValue({});

    await store.dismissSession();
    expect(HTTP.post).toHaveBeenCalledWith("/admin/tag-sessions/dismiss");
    expect(store.snapshot).toBeNull();
    expect(store.activeSessionId).toBeNull();
  });

  it("optimistically overlays a resolution and prunes once the server agrees", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [{ fingerprint: "a", pk: 7, source: "metron" }];
    HTTP.post.mockResolvedValue({});

    await store.resolvePrompt("a", "skip", null, null);
    // Table sees the outcome immediately, before any daemon round-trip, and
    // knows which source column it belongs in.
    const skipped = {
      7: { status: "user_skipped", sources: { metron: "user_skipped" } },
    };
    expect(store.locallyResolved).toEqual(skipped);

    // Snapshot still lagging (comic 7 frozen as needs_review) → overlay kept.
    HTTP.get.mockResolvedValue({
      data: { snapshot: { comics: [{ pk: 7, status: "needs_review" }] } },
    });
    await store.loadSnapshot();
    expect(store.locallyResolved).toEqual(skipped);

    // Daemon caught up: server now reports user_skipped → overlay pruned.
    HTTP.get.mockResolvedValue({
      data: { snapshot: { comics: [{ pk: 7, status: "user_skipped" }] } },
    });
    await store.loadSnapshot();
    expect(store.locallyResolved).toEqual({});
  });

  it("keeps each source's outcome when both prompt on one comic", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [
      { fingerprint: "a", pk: 7, source: "metron" },
      { fingerprint: "b", pk: 7, source: "comicvine" },
    ];
    HTTP.post.mockResolvedValue({});

    await store.resolvePrompt("a", "skip", null, null);
    await store.resolvePrompt("b", "choose", 0, null);

    // Resolving the second source must not blank the first source's column,
    // and a match outranks a skip for the row-level status.
    expect(store.locallyResolved).toEqual({
      7: {
        status: "user_matched",
        sources: { metron: "user_skipped", comicvine: "user_matched" },
      },
    });
  });

  it("records the source of every prompt when skipping all", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [
      { fingerprint: "x", pk: 1, source: "metron" },
      { fingerprint: "y", pk: 2, source: "comicvine" },
    ];
    HTTP.post.mockResolvedValue({});

    await store.skipAllPrompts();

    expect(store.locallyResolved).toEqual({
      1: { status: "user_skipped", sources: { metron: "user_skipped" } },
      2: { status: "user_skipped", sources: { comicvine: "user_skipped" } },
    });
  });
});

describe("useOnlineTagStore — the review dialog's lifecycle", () => {
  // Opening it on every deferral interrupted browsing in every admin tab; a
  // Review button opens it instead.
  it("never opens the dialog on its own when prompts arrive", async () => {
    const store = useOnlineTagStore();
    HTTP.get.mockResolvedValue(promptsResponse("a", "b"));

    // A deferral's socket notification: the path that used to open it.
    store.onPromptNotification();
    await vi.waitFor(() => expect(fps(store)).toEqual(["a", "b"]));

    expect(store.promptDialogOpen).toBe(false);
  });

  it("closes the dialog when the queue empties behind its back", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [{ fingerprint: "a" }];
    store.promptDialogOpen = true;

    // Another tab answered the last one, or the daemon resolved it.
    HTTP.get.mockResolvedValue(promptsResponse());
    await store.loadPrompts();

    expect(fps(store)).toEqual([]);
    expect(store.promptDialogOpen).toBe(false);
  });

  it("ignores a slow response that a newer fetch already superseded", async () => {
    const store = useOnlineTagStore();
    let releaseFirst;
    HTTP.get.mockReturnValueOnce(
      new Promise((resolve) => {
        releaseFirst = () => resolve(promptsResponse("stale"));
      }),
    );
    HTTP.get.mockResolvedValueOnce(promptsResponse("fresh"));

    const first = store.loadPrompts();
    await store.loadPrompts();
    releaseFirst();
    await first;

    expect(fps(store)).toEqual(["fresh"]);
  });

  it("records every comic a series-level prompt covers", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [
      {
        fingerprint: "a",
        pk: 1,
        source: "metron",
        comics: [{ pk: 1 }, { pk: 2 }, { pk: 3 }],
      },
    ];
    HTTP.post.mockResolvedValue({});

    await store.resolvePrompt("a", "choose", 0, 55);

    for (const pk of [1, 2, 3]) {
      expect(store.locallyResolved[pk].status).toBe("user_matched");
      expect(store.locallyResolved[pk].sources.metron).toBe("user_matched");
    }
  });

  it("falls back to the representative for a prompt cached before the list", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [{ fingerprint: "a", pk: 7, source: "metron" }];
    HTTP.post.mockResolvedValue({});

    await store.resolvePrompt("a", "skip", null, null);

    expect(store.locallyResolved[7].status).toBe("user_skipped");
  });
});

describe("useOnlineTagStore — startSession", () => {
  const started = { data: { sessionId: "s1", skipped: 0 } };

  it("sends the pinned per-source ids", async () => {
    const store = useOnlineTagStore();
    HTTP.post.mockResolvedValue(started);

    await store.startSession({
      collection: "comics",
      pks: [7],
      sources: ["metron", "comicvine"],
      mode: "auto",
      promptsMode: "ask",
      ids: { metron: "metron:12345" },
    });

    expect(HTTP.post).toHaveBeenCalledWith(
      "/admin/tag-sessions/start",
      expect.objectContaining({
        pks: ["7"],
        sources: ["metron", "comicvine"],
        ids: { metron: "metron:12345" },
      }),
    );
    expect(store.activeSessionId).toBe("s1");
  });

  it("sends a VerseDB pinned id beside the other sources", async () => {
    const store = useOnlineTagStore();
    HTTP.post.mockResolvedValue(started);

    await store.startSession({
      collection: "comics",
      pks: [7],
      sources: ["metron", "comicvine", "versedb"],
      mode: "auto",
      promptsMode: "ask",
      ids: { versedb: "versedb:1215061" },
    });

    expect(HTTP.post).toHaveBeenCalledWith(
      "/admin/tag-sessions/start",
      expect.objectContaining({
        sources: ["metron", "comicvine", "versedb"],
        ids: { versedb: "versedb:1215061" },
      }),
    );
  });

  it("sends rematch when the launcher asks to search past stored ids", async () => {
    const store = useOnlineTagStore();
    HTTP.post.mockResolvedValue(started);

    await store.startSession({
      collection: "comics",
      pks: [7],
      sources: ["comicvine"],
      rematch: true,
    });

    expect(HTTP.post).toHaveBeenCalledWith(
      "/admin/tag-sessions/start",
      expect.objectContaining({ rematch: true }),
    );
  });

  it("sends the effort the launcher picked", async () => {
    const store = useOnlineTagStore();
    HTTP.post.mockResolvedValue(started);

    await store.startSession({
      collection: "comics",
      pks: [7],
      sources: ["comicvine"],
      effort: "thorough",
    });

    expect(HTTP.post).toHaveBeenCalledWith(
      "/admin/tag-sessions/start",
      expect.objectContaining({ effort: "thorough" }),
    );
  });

  it("defaults ids to an empty mapping for a plain search", async () => {
    const store = useOnlineTagStore();
    HTTP.post.mockResolvedValue(started);

    await store.startSession({ collection: "comics", pks: [7] });

    expect(HTTP.post).toHaveBeenCalledWith(
      "/admin/tag-sessions/start",
      expect.objectContaining({ ids: {}, rematch: false }),
    );
  });
});

export default {};

describe("useOnlineTagStore — loadSnapshot", () => {
  it("coalesces concurrent fetches into one request", async () => {
    // A source starting a lookup pushes a notification, so these can arrive
    // faster than the round trip; each one re-reads the prompt cache and
    // re-walks every row server-side.
    const store = useOnlineTagStore();
    const { promise, resolve } = Promise.withResolvers();
    HTTP.get.mockReturnValue(promise);

    const first = store.loadSnapshot();
    const second = store.loadSnapshot();
    resolve({ data: { snapshot: { active: true, comics: [] } } });

    expect(await first).toBe(await second);
    expect(HTTP.get).toHaveBeenCalledTimes(1);
  });

  it("fetches again once the previous request settled", async () => {
    const store = useOnlineTagStore();
    HTTP.get.mockResolvedValue({ data: { snapshot: { comics: [] } } });

    await store.loadSnapshot();
    await store.loadSnapshot();

    expect(HTTP.get).toHaveBeenCalledTimes(2);
  });

  it("does not wedge the coalescer when a fetch fails", async () => {
    const store = useOnlineTagStore();
    HTTP.get.mockRejectedValueOnce(new Error("offline"));
    await expect(store.loadSnapshot()).rejects.toThrow("offline");

    HTTP.get.mockResolvedValue({ data: { snapshot: { comics: [] } } });
    await store.loadSnapshot();
    expect(HTTP.get).toHaveBeenCalledTimes(2);
  });
});

describe("useOnlineTagStore — pending comic count", () => {
  it("counts comics, not questions", () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [
      { fingerprint: "a", pk: 1, comics: [{ pk: 1 }, { pk: 2 }, { pk: 3 }] },
      // Names no comic at all; still one thing to look at.
      { fingerprint: "b" },
    ];

    expect(store.pendingComicCount).toBe(4);
  });

  it("is zero for an empty queue", () => {
    expect(useOnlineTagStore().pendingComicCount).toBe(0);
  });
});

describe("pendingTitle", () => {
  it("leaves the title alone with nothing to review", () => {
    expect(pendingTitle(0, "Browse / Series")).toBe("Browse / Series");
  });

  it("prefixes the count", () => {
    expect(pendingTitle(3, "Admin / Tagging")).toBe("(3) Admin / Tagging");
  });

  it("has nothing to prefix without a title", () => {
    expect(pendingTitle(3, "")).toBe("");
    expect(pendingTitle(3)).toBeUndefined();
  });
});

/*
 * An answer that names one issue (a Pick with no volume, or an id entered by
 * hand) writes the representative; the rest of the series is asked again
 * under the same fingerprint with the next comic as its representative.
 */
const seriesPrompt = (overrides = {}) => ({
  fingerprint: "a",
  pk: 1,
  source: "metron",
  comics: [{ pk: 1 }, { pk: 2 }, { pk: 3 }],
  ...overrides,
});

const pks = (comics) => comics.map((comic) => comic.pk);

describe("answeredComics", () => {
  const prompt = seriesPrompt();

  it("a skip speaks for every comic", () => {
    expect(pks(answeredComics(prompt, "skip", null))).toEqual([1, 2, 3]);
  });

  it("a pick with a volume speaks for every comic", () => {
    expect(pks(answeredComics(prompt, "choose", 55))).toEqual([1, 2, 3]);
  });

  it("a pick with no volume speaks for the representative", () => {
    expect(pks(answeredComics(prompt, "choose", null))).toEqual([1]);
  });

  it("an id entered by hand speaks for the representative", () => {
    expect(pks(answeredComics(prompt, "manual", null))).toEqual([1]);
  });

  it("a re-asked prompt picked with no volume speaks for none", () => {
    const asked = seriesPrompt({ requeued: true });
    expect(answeredComics(asked, "choose", null)).toEqual([]);
    expect(pks(answeredComics(asked, "choose", 55))).toEqual([1, 2, 3]);
    expect(pks(answeredComics(asked, "skip", null))).toEqual([1, 2, 3]);
  });
});

describe("useOnlineTagStore — answering by id", () => {
  it("posts the ids as a manual answer", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [seriesPrompt()];
    HTTP.post.mockResolvedValue({});

    await store.resolvePromptByIds("a", { comicvine: "4000-5" });

    expect(HTTP.post).toHaveBeenCalledWith("/admin/tag-prompts/a", {
      action: "manual",
      ids: { comicvine: "4000-5" },
    });
    expect(store.pendingPrompts).toEqual([]);
  });

  it("matches the entered sources and skips the asking one, representative only", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [seriesPrompt()];
    HTTP.post.mockResolvedValue({});

    await store.resolvePromptByIds("a", { comicvine: "5", versedb: "6" });

    // The followers are asked again: an overlay on them would never prune.
    expect(store.locallyResolved).toEqual({
      1: {
        status: "user_matched",
        sources: {
          comicvine: "user_matched",
          versedb: "user_matched",
          metron: "user_skipped",
        },
      },
    });
  });

  it("an id for the asking source matches it", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [seriesPrompt()];
    HTTP.post.mockResolvedValue({});

    await store.resolvePromptByIds("a", { metron: "123" });

    expect(store.locallyResolved).toEqual({
      1: { status: "user_matched", sources: { metron: "user_matched" } },
    });
  });

  it("keeps the prompt when the server refuses the ids", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [seriesPrompt()];
    store.promptDialogOpen = true;
    const refused = new Error("No versedb credentials configured.");
    HTTP.post.mockRejectedValue(refused);

    await expect(
      store.resolvePromptByIds("a", { versedb: "6" }),
    ).rejects.toThrow(refused);

    expect(fps(store)).toEqual(["a"]);
    expect(store.promptDialogOpen).toBe(true);
    expect(store.recentlyResolved).toEqual([]);
    expect(store.locallyResolved).toEqual({});
  });

  it("shows the rest of the series asked again under the same fingerprint", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [seriesPrompt()];
    HTTP.post.mockResolvedValue({});
    await store.resolvePromptByIds("a", { metron: "123" });

    // A lagging echo of the answered prompt stays hidden...
    HTTP.get.mockResolvedValue({ data: { prompts: [seriesPrompt()] } });
    await store.loadPrompts();
    expect(fps(store)).toEqual([]);

    // ...while the re-asked rest, with its new representative, shows even
    // though no fetch ever saw the answered one gone.
    const rest = seriesPrompt({
      pk: 2,
      comics: [{ pk: 2 }, { pk: 3 }],
      requeued: true,
    });
    HTTP.get.mockResolvedValue({ data: { prompts: [rest] } });
    await store.loadPrompts();
    expect(store.pendingPrompts).toEqual([rest]);
    expect(store.recentlyResolved).toEqual([]);
  });
});

describe("useOnlineTagStore — a pick that names one issue", () => {
  it("overlays the representative alone when the pick has no volume", async () => {
    const store = useOnlineTagStore();
    store.pendingPrompts = [seriesPrompt()];
    HTTP.post.mockResolvedValue({});

    await store.resolvePrompt("a", "choose", 0, null);

    expect(Object.keys(store.locallyResolved)).toEqual(["1"]);
    expect(store.recentlyResolved).toEqual([key("a", 1)]);
  });

  it("a re-asked prompt picked with no volume overlays nothing and can come back", async () => {
    const store = useOnlineTagStore();
    const asked = seriesPrompt({ requeued: true });
    store.pendingPrompts = [asked];
    HTTP.post.mockResolvedValue({});

    await store.resolvePrompt("a", "choose", 0, null);

    // A follower skipped later must not read as matched.
    expect(store.locallyResolved).toEqual({});
    expect(store.recentlyResolved).toEqual([]);
    // The daemon asks it again as it stands; it shows.
    HTTP.get.mockResolvedValue({ data: { prompts: [asked] } });
    await store.loadPrompts();
    expect(fps(store)).toEqual(["a"]);
  });
});
