/*
 * The open comic's page bookmarks.
 *
 * Beside ``reader.js`` as ``browser-select-many.js`` sits beside
 * ``browser.js``. Every write answers with the comic's whole list, so the
 * list here is always the server's, in page order. Going to a bookmark is
 * ordinary navigation: the reading position follows and nothing else about
 * read state changes. Bookmarks belong to a logged-in user: for a visitor the
 * server is not asked and the list stays empty.
 */
import { defineStore } from "pinia";

import * as READER_API from "@/api/v4/reader";
import { useAuthStore } from "@/stores/auth";
import { useCommonStore } from "@/stores/common";
import { useReaderStore } from "@/stores/reader";

export const useReaderBookmarksStore = defineStore("readerBookmarks", {
  state: () => ({
    // The comic the list belongs to.
    pk: undefined,
    // ``[{page, name}]`` in page order.
    bookmarks: [],
  }),
  getters: {
    bookmarksByPage(state) {
      return new Map(
        state.bookmarks.map((bookmark) => [bookmark.page, bookmark]),
      );
    },
    markedPages() {
      return new Set(this.bookmarksByPage.keys());
    },
    // The bookmarks with what each is called: its page, when it has no name.
    // ``pageLabel`` is for a place that does not show the page beside it.
    labelledBookmarks(state) {
      return state.bookmarks.map((bookmark) => {
        const page = `Page ${bookmark.page}`;
        return {
          ...bookmark,
          label: bookmark.name || page,
          pageLabel: [page, bookmark.name].filter(Boolean).join(" · "),
        };
      });
    },
    /*
     * The pages on screen: the current page, and in two-page mode the one
     * beside it, by the rule ``horizontal-pages.vue`` draws them with.
     */
    visiblePages() {
      const reader = useReaderStore();
      const book = reader.books?.current;
      const page = reader.page;
      if (!book || page === undefined) {
        return [];
      }
      const pages = [+page];
      if (
        reader.activeSettings.twoPages &&
        page < (book.maxPage || 0) &&
        !reader.isCoverPage(book, page)
      ) {
        pages.push(+page + 1);
      }
      return pages;
    },
    isVisibleMarked() {
      return this.visiblePages.some((page) => this.markedPages.has(page));
    },
  },
  actions: {
    async load(pk) {
      if (!useAuthStore().user) {
        this.clear();
        return;
      }
      if (pk !== this.pk) {
        this.$patch({ pk, bookmarks: [] });
      }
      try {
        const response = await READER_API.getBookmarks(pk);
        this._apply(pk, response);
      } catch (error) {
        // A comic the server will not list for this user has none to show.
        console.debug(error);
      }
    },
    clear() {
      this.$patch({ pk: undefined, bookmarks: [] });
    },
    // A late answer for a comic since closed must not replace this one's.
    _apply(pk, response) {
      if (pk === this.pk && Array.isArray(response.data)) {
        this.bookmarks = response.data;
      }
    },
    async _write(request) {
      const pk = this.pk;
      if (pk === undefined) {
        return false;
      }
      try {
        const response = await request(pk);
        this._apply(pk, response);
        return true;
      } catch (error) {
        useCommonStore().setErrorNotice(error);
        return false;
      }
    },
    add(page, name = "") {
      return this._write((pk) => READER_API.putBookmark(pk, page, name));
    },
    rename(page, name) {
      return this.add(page, name);
    },
    remove(page) {
      return this._write((pk) => READER_API.deleteBookmark(pk, page));
    },
    goTo(page) {
      useReaderStore().routeToPage(page);
    },
    /*
     * The nearest bookmark past the pages on screen, forward or back in
     * reading order, so that in two-page mode a mark on the facing page is
     * not "next".
     */
    adjacentPage(direction) {
      const pages = this.visiblePages;
      if (pages.length === 0) {
        return;
      }
      if (direction === "next") {
        const last = Math.max(...pages);
        return this.bookmarks.find(({ page }) => page > last)?.page;
      }
      const first = Math.min(...pages);
      return this.bookmarks.findLast(({ page }) => page < first)?.page;
    },
    /*
     * ``direction`` as ``routeToDirection`` takes it: read in reverse, the
     * mark on the left is still "prev", like the arrow keys.
     */
    goToAdjacent(direction) {
      const reader = useReaderStore();
      const page = this.adjacentPage(reader.normalizeDirection(direction));
      if (page !== undefined) {
        this.goTo(page);
      }
    },
  },
});
