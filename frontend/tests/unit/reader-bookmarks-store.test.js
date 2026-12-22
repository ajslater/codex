/*
 * ``stores/reader-bookmarks.js``: the open comic's page bookmarks.
 *
 * The list is the server's answer to the last call; what is on screen
 * follows ``horizontal-pages.vue``'s two-page rule; and the jumps to the
 * previous and next bookmark step past the pages on screen, in the reader's
 * own direction. Bookmarks belong to a logged-in user: with none, the server
 * is not asked and there is no list.
 */
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/plugins/router", () => ({
  default: { currentRoute: { value: { params: {}, query: {} } } },
}));

vi.mock("@/api/v4/reader", async (importOriginal) => ({
  ...(await importOriginal()),
  deleteBookmark: vi.fn(),
  getBookmarks: vi.fn(),
  putBookmark: vi.fn(),
}));

import * as READER_API from "@/api/v4/reader";
import { useAuthStore } from "@/stores/auth";
import { useCommonStore } from "@/stores/common";
import { useReaderStore } from "@/stores/reader";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

const PK = 7;
const MAX_PAGE = 9;

function answer(bookmarks) {
  return Promise.resolve({ data: bookmarks });
}

async function loaded(bookmarks) {
  READER_API.getBookmarks.mockReturnValueOnce(answer(bookmarks));
  const store = useReaderBookmarksStore();
  await store.load(PK);
  return store;
}

function openBook({ page = 3, settings = {} } = {}) {
  const reader = useReaderStore();
  reader.$patch({
    books: { current: { pk: PK, maxPage: MAX_PAGE, readLtr: true, settings } },
    page,
  });
  return reader;
}

describe("reader bookmarks store", () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    useAuthStore().user = { id: 1 };
    vi.clearAllMocks();
  });

  describe("load", () => {
    it("keeps the server's list for the comic", async () => {
      const store = await loaded([{ page: 2, name: "" }]);
      expect(READER_API.getBookmarks).toHaveBeenCalledWith(PK);
      expect(store.pk).toBe(PK);
      expect(store.bookmarks).toStrictEqual([{ page: 2, name: "" }]);
    });

    it("empties the list at once on a new comic", async () => {
      const store = await loaded([{ page: 2, name: "" }]);
      const { promise, resolve: settle } = Promise.withResolvers();
      READER_API.getBookmarks.mockReturnValueOnce(promise);
      const pending = store.load(PK + 1);
      expect(store.bookmarks).toStrictEqual([]);
      settle({ data: [{ page: 5, name: "x" }] });
      await pending;
      expect(store.bookmarks).toStrictEqual([{ page: 5, name: "x" }]);
    });

    it("ignores a late answer for a comic since left", async () => {
      const store = useReaderBookmarksStore();
      const { promise, resolve: settle } = Promise.withResolvers();
      READER_API.getBookmarks.mockReturnValueOnce(promise);
      const stale = store.load(PK);
      READER_API.getBookmarks.mockReturnValueOnce(answer([]));
      await store.load(PK + 1);
      settle({ data: [{ page: 1, name: "old" }] });
      await stale;
      expect(store.pk).toBe(PK + 1);
      expect(store.bookmarks).toStrictEqual([]);
    });

    it("shows none when the server will not list them", async () => {
      READER_API.getBookmarks.mockRejectedValueOnce(new Error("404"));
      const store = useReaderBookmarksStore();
      await store.load(PK);
      expect(store.bookmarks).toStrictEqual([]);
    });

    it("asks nothing and keeps no list with no one logged in", async () => {
      const store = await loaded([{ page: 2, name: "Splash" }]);
      READER_API.getBookmarks.mockClear();
      useAuthStore().user = undefined;
      await store.load(PK);
      expect(READER_API.getBookmarks).not.toHaveBeenCalled();
      expect(store.pk).toBeUndefined();
      expect(store.bookmarks).toStrictEqual([]);
    });
  });

  describe("clear", () => {
    it("forgets the comic and its list", async () => {
      const store = await loaded([{ page: 2, name: "Splash" }]);
      store.clear();
      expect(store.pk).toBeUndefined();
      expect(store.bookmarks).toStrictEqual([]);
    });

    it("ignores a late answer for the comic it forgot", async () => {
      const store = useReaderBookmarksStore();
      const { promise, resolve: settle } = Promise.withResolvers();
      READER_API.getBookmarks.mockReturnValueOnce(promise);
      const stale = store.load(PK);
      store.clear();
      settle({ data: [{ page: 1, name: "old" }] });
      await stale;
      expect(store.pk).toBeUndefined();
      expect(store.bookmarks).toStrictEqual([]);
    });
  });

  describe("labels", () => {
    it("calls a bookmark by its name, or its page when it has none", async () => {
      const store = await loaded([
        { page: 2, name: "" },
        { page: 5, name: "Splash" },
      ]);
      expect(store.labelledBookmarks).toStrictEqual([
        { page: 2, name: "", label: "Page 2", pageLabel: "Page 2" },
        {
          page: 5,
          name: "Splash",
          label: "Splash",
          pageLabel: "Page 5 · Splash",
        },
      ]);
    });
  });

  describe("writes", () => {
    it("adds, renames and removes, keeping each answer", async () => {
      const store = await loaded([]);
      READER_API.putBookmark.mockReturnValueOnce(
        answer([{ page: 4, name: "" }]),
      );
      await store.add(4);
      expect(READER_API.putBookmark).toHaveBeenLastCalledWith(PK, 4, "");
      expect(store.bookmarks).toStrictEqual([{ page: 4, name: "" }]);

      READER_API.putBookmark.mockReturnValueOnce(
        answer([{ page: 4, name: "Splash" }]),
      );
      await store.rename(4, "Splash");
      expect(READER_API.putBookmark).toHaveBeenLastCalledWith(PK, 4, "Splash");
      expect(store.bookmarksByPage.get(4)).toStrictEqual({
        page: 4,
        name: "Splash",
      });

      READER_API.deleteBookmark.mockReturnValueOnce(answer([]));
      await store.remove(4);
      expect(READER_API.deleteBookmark).toHaveBeenCalledWith(PK, 4);
      expect(store.bookmarks).toStrictEqual([]);
    });

    it("reports a failed write and keeps the list", async () => {
      const store = await loaded([{ page: 1, name: "" }]);
      const common = useCommonStore();
      const notice = vi.spyOn(common, "setErrorNotice");
      const error = new Error("nope");
      READER_API.putBookmark.mockRejectedValueOnce(error);
      expect(await store.add(2)).toBe(false);
      expect(notice).toHaveBeenCalledWith(error);
      expect(store.bookmarks).toStrictEqual([{ page: 1, name: "" }]);
    });

    it("writes nothing with no comic open", async () => {
      const store = useReaderBookmarksStore();
      expect(await store.add(1)).toBe(false);
      expect(READER_API.putBookmark).not.toHaveBeenCalled();
    });
  });

  describe("pages on screen", () => {
    it("is the current page in one-page mode", async () => {
      openBook({ page: 3 });
      const store = await loaded([{ page: 4, name: "" }]);
      expect(store.visiblePages).toStrictEqual([3]);
      expect(store.isVisibleMarked).toBe(false);
    });

    it("adds the facing page in two-page mode", async () => {
      openBook({ page: 3, settings: { twoPages: true } });
      const store = await loaded([{ page: 4, name: "" }]);
      expect(store.visiblePages).toStrictEqual([3, 4]);
      expect(store.isVisibleMarked).toBe(true);
    });

    it("shows the cover and the last page alone", async () => {
      const reader = openBook({ page: 0, settings: { twoPages: true } });
      const store = useReaderBookmarksStore();
      expect(store.visiblePages).toStrictEqual([0]);
      reader.page = MAX_PAGE;
      expect(store.visiblePages).toStrictEqual([MAX_PAGE]);
    });
  });

  describe("previous and next bookmark", () => {
    const MARKS = [
      { page: 1, name: "" },
      { page: 4, name: "" },
      { page: 8, name: "" },
    ];

    it("steps from the current page", async () => {
      const reader = openBook({ page: 4 });
      const route = vi
        .spyOn(reader, "routeToPage")
        .mockImplementation(() => {});
      const store = await loaded(MARKS);
      store.goToAdjacent("next");
      expect(route).toHaveBeenLastCalledWith(8);
      store.goToAdjacent("prev");
      expect(route).toHaveBeenLastCalledWith(1);
    });

    it("steps past the facing page in two-page mode", async () => {
      openBook({ page: 3, settings: { twoPages: true } });
      const store = await loaded(MARKS);
      // Page 4 is on screen beside page 3, so it is not next.
      expect(store.adjacentPage("next")).toBe(8);
      expect(store.adjacentPage("prev")).toBe(1);
    });

    it("goes nowhere past the first or last bookmark", async () => {
      const reader = openBook({ page: 8 });
      const route = vi
        .spyOn(reader, "routeToPage")
        .mockImplementation(() => {});
      const store = await loaded(MARKS);
      store.goToAdjacent("next");
      reader.page = 1;
      store.goToAdjacent("prev");
      expect(route).not.toHaveBeenCalled();
    });

    it("follows the reader's direction when read in reverse", async () => {
      const reader = openBook({
        page: 4,
        settings: { readingDirection: "rtl" },
      });
      const route = vi
        .spyOn(reader, "routeToPage")
        .mockImplementation(() => {});
      const store = await loaded(MARKS);
      // As with the arrow keys, "next" is the left: the earlier page.
      store.goToAdjacent("next");
      expect(route).toHaveBeenLastCalledWith(1);
      store.goToAdjacent("prev");
      expect(route).toHaveBeenLastCalledWith(8);
    });

    it("goes to a bookmark as ordinary navigation", async () => {
      const reader = openBook({ page: 0 });
      const route = vi
        .spyOn(reader, "routeToPage")
        .mockImplementation(() => {});
      const store = await loaded(MARKS);
      store.goTo(4);
      expect(route).toHaveBeenCalledWith(4);
    });
  });
});
