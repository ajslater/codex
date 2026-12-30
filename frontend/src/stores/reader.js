import { mdiBookArrowDown, mdiBookArrowUp } from "@mdi/js";
import { defineStore } from "pinia";
import { capitalCase } from "text-case";

import { dedupedFetch, isAbortError, useAbortable } from "@/api/v4/abortable";
import * as BROWSER_API from "@/api/v4/browser";
import * as COMMON_API from "@/api/v4/common";
import * as READER_API from "@/api/v4/reader";
import BROWSER_DEFAULTS from "@/choices/browser-defaults.json";
import READER_CHOICES from "@/choices/reader-choices.json";
import READER_DEFAULTS from "@/choices/reader-defaults.json";
import { getFullComicName } from "@/comic-name";
import { CAN_RENDER_PDF } from "@/platform";
import router from "@/plugins/router";
import { browserRouteParams } from "@/route";
import { useBrowserStore } from "@/stores/browser";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

const SETTINGS_NULL_VALUES = Object.freeze(new Set(["", null, undefined]));

const DIRECTION_REVERSE_MAP = Object.freeze({
  prev: "next",
  next: "prev",
});
const PREFETCH_LINK = Object.freeze({ rel: "prefetch", as: "image" });
/*
 * Number of pages each side of the current page to emit
 * ``<link rel="prefetch">`` hints for when the user has opted
 * into "Cache Entire Book". Generous enough that typical
 * sequential reading never outpaces the prefetch buffer; small
 * enough that head-node count and parser overhead stay bounded
 * even on omnibus-sized books.
 */
const PREFETCH_WINDOW = 50;
/*
 * Debounce window for read state writes. Vertical scrolling fires
 * page-change events as the user passes through pages; the
 * server only needs the final position. Coalescing wrap-up
 * within this window means a 20-page rapid scroll fires a
 * single PATCH instead of 20.
 */
const READ_STATE_DEBOUNCE_MS = 1000;
const _readStateDebounce = {
  timer: 0,
  store: undefined,
  // The book the page belongs to, captured when the write is scheduled.
  book: undefined,
  page: undefined,
};

async function _runPendingReadState() {
  _readStateDebounce.timer = 0;
  const { store, book, page } = _readStateDebounce;
  _readStateDebounce.store = undefined;
  _readStateDebounce.book = undefined;
  _readStateDebounce.page = undefined;
  if (!store || page === undefined) return;
  try {
    await store._writeReadPage(page, book);
  } catch (error) {
    /*
     * Don't revert local page state — the user is reading
     * forward; the read state catches up on the next call. Log
     * so a network blip doesn't silently lose the write.
     */
    console.warn("Read state write failed:", error);
  }
}
export const VERTICAL_READING_DIRECTIONS = Object.freeze(
  new Set(["btt", "ttb"]),
);
export const REVERSE_READING_DIRECTIONS = Object.freeze(
  new Set(["btt", "rtl"]),
);
export const SCALE_DEFAULT = 1;
const FIT_TO_CLASSES = Object.freeze({
  S: "Screen",
  W: "Width",
  H: "Height",
  O: "Orig",
});
const BOOKS_NULL = Object.freeze({
  current: undefined,
  prev: false,
  next: false,
});
const ROUTES_NULL = Object.freeze({
  prev: false,
  next: false,
  books: {
    prev: false,
    next: false,
  },
  close: undefined,
});
const DEFAULT_ARC = Object.freeze({
  collection: "series",
  ids: [],
});

const ensureNoTwoPageVertical = (settings) => {
  // No two pages with vertical
  if (
    VERTICAL_READING_DIRECTIONS.has(settings.readingDirection) &&
    settings.twoPages
  ) {
    settings.twoPages = false;
  }
};

export const useReaderStore = defineStore("reader", {
  state: () => ({
    // static
    choices: {
      fitTo: READER_CHOICES.FIT_TO,
      readingDirection: READER_CHOICES.READING_DIRECTION,
      nullValues: SETTINGS_NULL_VALUES,
    },

    // server
    globalSettings: {
      fitTo: READER_DEFAULTS.fitTo,
      twoPages: READER_DEFAULTS.twoPages,
      readingDirection: READER_DEFAULTS.readingDirection,
      pageTransition: READER_DEFAULTS.pageTransition,
      cacheBook: READER_DEFAULTS.cacheBook,
    },
    intermediateSettings: {},
    intermediateInfo: null,
    books: structuredClone(BOOKS_NULL),
    arcs: {},
    arc: { collection: "series", ids: [] },
    mtime: 0,

    // local reader
    empty: false,
    page: undefined,
    routes: structuredClone(ROUTES_NULL),
    bookChange: undefined,
    reactWithScroll: false,
    clientSettings: {
      scale: SCALE_DEFAULT,
      /*
       * Per-session PDF rendering preference. ``auto`` runs the
       * server-side detector (most comic PDFs serve as ``<img>``);
       * ``image`` forces a server-side rasterize for any page;
       * ``pdf`` skips the detector and routes through vue-pdf-embed
       * on the client. Persisted client-side only — not in the
       * server-side reader settings yet (spike scope).
       */
      pdfRenderMode: "auto",
    },
    showToolbars: false,
    // One-shot: the sidebar's Tags row asks the top toolbar, which owns the
    // tags dialog, to open it. The toolbar clears it.
    tagsDialogRequested: false,
    // True once the stored global settings arrived; stops the first-paint
    // site-default seed from ever overwriting them.
    globalLoaded: false,
    bookSettings: {},
  }),
  getters: {
    activeSettings(state) {
      // the empty settings guarantee here is for vitest.
      return this.getBookSettings(state.books.current) || {};
    },
    activeTitle(state) {
      const book = state.books.current;
      let title;
      if (book) {
        if (state.arc?.collection != "folders") {
          title = getFullComicName(book);
        }
        if (!title) {
          title = book.filename || "";
        }
      } else {
        title = "";
      }
      return title;
    },
    isVertical(state) {
      return state.activeSettings.isVertical;
    },
    isReadInReverse(state) {
      return state.activeSettings.isReadInReverse;
    },
    routeParams(state) {
      return { pk: +state.books.current.pk, page: +state.page };
    },
    isPDF(state) {
      return state.books?.current?.fileType == "PDF";
    },
    pdfRenderMode(state) {
      // Without pdf.js the server has to draw every PDF page.
      return CAN_RENDER_PDF
        ? state.clientSettings?.pdfRenderMode || "auto"
        : "image";
    },
    cacheBook() {
      /*
       * PDFs now render page-by-page (image-first with PDFDoc
       * fallback) so the old "vertical PDF can't be cached" carve
       * out is no longer needed.
       */
      return this.activeSettings.cacheBook;
    },
    isPagesNotRoutes(state) {
      return state.activeSettings.isVertical || this.cacheBook;
    },
    isBTT(state) {
      return state.activeSettings.readingDirection === "btt";
    },
    isFirstPage(state) {
      return state.page === 0;
    },
    isLastPage(state) {
      const maxPage = state.books.current ? state.books.current.maxPage : 0;
      const adj = state.activeSettings.twoPages ? 1 : 0;
      const limit = maxPage - adj;
      return this.page >= limit;
    },
    closeBookRoute(state) {
      // Browser breadcrumbs speak the collection vocabulary; the close
      // target is the deepest non-comic crumb (its container listing).
      let src = state.routes.close;
      if (!src) {
        const breadcrumbs = useBrowserStore()?.settings?.breadcrumbs;
        src = breadcrumbs?.findLast((b) => b.collection !== "comics");
      }
      // A #card hash only makes sense when we know which listing the book
      // lived in; the generic last-route fallback below has no card context.
      const hasContext = Boolean(src);
      if (!src) {
        src = globalThis.CODEX.LAST_ROUTE || BROWSER_DEFAULTS.lastRoute;
      }
      // browserRouteParams coerces parentIds to a "1,2" string (or omits it).
      // The browser route's parentIds token is not repeatable, so handing it
      // an array — e.g. LAST_ROUTE's parentIds: [] — makes vue-router's
      // resolve() throw and takes the whole reader render down with it.
      const route = { name: "browser", params: browserRouteParams(src) };
      if (hasContext) {
        const cardPk = state.books?.current?.pk;
        if (cardPk) {
          route.hash = `#card-${cardPk}`;
        }
      }
      return route;
    },
  },
  actions: {
    /*
     * GETTER Algorithms
     */
    getBookSettings(book) {
      if (!book) {
        return {};
      }
      if (!Object.hasOwn(this.bookSettings, book.pk)) {
        /*
         * Mask the book settings over intermediate over global
         * settings into a fresh accumulator. The previous code
         * cloned ``SETTINGS_NULL_VALUES`` here, but that
         * constant is a ``Set`` of null-ish sentinels used by
         * the loop below to filter — not a defaults object.
         * Cloning it produced a ``Set`` with extra string keys
         * tacked on, which worked by accident because JS lets
         * you add fields to any object and ``Object.entries``
         * iterates the bag-like properties. Replace with an
         * empty object: same behavior, no per-call clone, no
         * shape confusion.
         */
        const resultSettings = {};
        const bookSettings = book?.settings || {};
        const allSettings = [
          this.globalSettings,
          this.intermediateSettings,
          bookSettings,
        ];

        for (const settings of allSettings) {
          for (const [key, val] of Object.entries(settings)) {
            if (!SETTINGS_NULL_VALUES.has(val)) {
              resultSettings[key] = val;
            }
          }
        }
        ensureNoTwoPageVertical(resultSettings);

        resultSettings.isVertical = VERTICAL_READING_DIRECTIONS.has(
          resultSettings.readingDirection,
        );
        resultSettings.isReadInReverse = REVERSE_READING_DIRECTIONS.has(
          resultSettings.readingDirection,
        );
        resultSettings.fitToClass = this.fitToClass(resultSettings);

        this.bookSettings[book.pk] = resultSettings;
      }

      return this.bookSettings[book.pk];
    },
    bookChangeLocation(direction) {
      let location;
      if (this.isBTT) {
        location = direction === "next" ? "left" : "right";
      } else {
        location = direction === "next" ? "right" : "left";
      }
      return location;
    },
    bookChangeCursorClass(direction) {
      let cursor;
      if (this.activeSettings.isReadInReverse) {
        cursor = direction === "next" ? "up" : "down";
      } else {
        cursor = direction === "next" ? "down" : "up";
      }
      return cursor + "Cursor";
    },
    bookChangeShow(direction) {
      return direction === "prev"
        ? this.books.prev && this.isFirstPage
        : this.books.next && this.isLastPage;
    },
    bookChangeIcon(direction) {
      let isDown = direction === "next";
      if (this.isBTT) {
        isDown = !isDown;
      }
      return isDown ? mdiBookArrowDown : mdiBookArrowUp;
    },
    /*
     * UTIL
     */
    isCoverPage(book, page) {
      return (
        (book.readLtr !== false && page === 0) ||
        (book.readLtr && page === book.maxPage)
      );
    },
    _getRouteParams(book, activePage, direction) {
      const deltaModifier = direction === "prev" ? -1 : 1;
      let delta = 1;
      const bookSettings = this.getBookSettings(book);
      if (
        bookSettings.twoPages &&
        !this.isCoverPage(book, +activePage + deltaModifier)
      ) {
        delta = 2;
      }
      delta *= deltaModifier;
      const page = +activePage + delta;

      let routeParams = false;
      if (page >= 0 && page <= book.maxPage) {
        // make current book route
        routeParams = {
          pk: book.pk,
          page,
        };
      }
      return routeParams;
    },
    fitToClass(bookSettings) {
      const classes = {};
      const fitTo = FIT_TO_CLASSES[bookSettings.fitTo];
      if (fitTo) {
        let fitToClass = "fitTo";
        fitToClass += capitalCase(fitTo);
        if (bookSettings.isVertical) {
          fitToClass += "Vertical";
        } else if (bookSettings.twoPages) {
          fitToClass += "Two";
        }
        classes[fitToClass] = true;
      }
      return classes;
    },
    /*
     * MUTATIONS
     */
    _applyGlobalSettings(updates) {
      // Doing this with $patch breaks reactivity
      this.$patch((state) => {
        state.globalSettings = {
          ...state.globalSettings,
          ...updates,
        };
        state.bookSettings = {};
        state.empty = false;
        state.globalLoaded = true;
      });
    },
    /*
     * Paint the admin's site reader defaults before this session's own
     * global settings arrive. Only until they land, so a later
     * ``/session`` refetch can never overwrite real settings.
     */
    seedGlobalDefaults(defaults) {
      if (!defaults || this.globalLoaded) return false;
      this.$patch((state) => {
        state.globalSettings = { ...state.globalSettings, ...defaults };
        state.bookSettings = {};
      });
      return true;
    },
    toggleToolbars() {
      this.showToolbars = !this.showToolbars;
    },
    setShowToolbars() {
      this.showToolbars = true;
    },
    reset() {
      // HACK because $reset doesn't seem to.
      this.$patch((state) => {
        state.arcs = {};
        state.arc = DEFAULT_ARC;
        state.mtime = 0;
        state.books = structuredClone(BOOKS_NULL);
        state.routes = structuredClone(ROUTES_NULL);
        state.bookSettings = {};
        state.intermediateSettings = {};
        state.intermediateInfo = null;
      });
    },
    /*
     * ACTIONS
     */
    _getBookRoutePage(book, isPrev) {
      let bookPage = 0;
      if (
        (isPrev && book.readLtr !== false) ||
        (!isPrev && book.readLtr === false)
      ) {
        const bookSettings = this.getBookSettings(book);

        const bookTwoPagesCorrection = bookSettings.twoPages ? -1 : 0;
        bookPage = book.maxPage + bookTwoPagesCorrection;
      }
      return bookPage;
    },
    _getBookRoute(book, isPrev) {
      if (!book) {
        return false;
      }
      const page = this._getBookRoutePage(book, isPrev);
      return {
        pk: book.pk,
        page,
      };
    },
    _getBookRoutes(prevBook, nextBook) {
      return {
        prev: this._getBookRoute(prevBook, true),
        next: this._getBookRoute(nextBook, false),
      };
    },
    setRoutesAndReadPage(page) {
      const book = this.books.current;
      this.$patch((state) => {
        state.routes.prev = this._getRouteParams(book, page, "prev");
        state.routes.next = this._getRouteParams(book, page, "next");
      });
      this.bookChange = undefined;
      this._scheduleReadStateWrite(page);
    },
    _scheduleReadStateWrite(page) {
      /*
       * Coalesce rapid page changes into a single read state
       * write. Vertical scrolling fires intersect-observer
       * events as the user passes through pages; the server
       * only needs the final position. The debounce timer
       * resets on every call, so the write fires
       * ``READ_STATE_DEBOUNCE_MS`` after the user stops
       * advancing.
       *
       * The write belongs to the book being read now, not whichever book is
       * current when the timer fires. A pending write for another book (the
       * reader just moved on) lands now instead of being replaced, so its
       * last page and ``finished`` flag aren't lost.
       */
      const book = this.books.current;
      if (
        _readStateDebounce.timer &&
        _readStateDebounce.book?.pk !== book?.pk
      ) {
        this.flushReadStateWrite();
      }
      _readStateDebounce.store = this;
      _readStateDebounce.book = book;
      _readStateDebounce.page = page;
      if (_readStateDebounce.timer) clearTimeout(_readStateDebounce.timer);
      _readStateDebounce.timer = setTimeout(
        _runPendingReadState,
        READ_STATE_DEBOUNCE_MS,
      );
    },
    flushReadStateWrite() {
      /*
       * Force any pending read state write to fire immediately.
       * Call from book-close / reader-unmount paths so the
       * server lands the user's final position without waiting
       * out the debounce window.
       */
      if (!_readStateDebounce.timer) {
        return;
      }

      clearTimeout(_readStateDebounce.timer);
      _runPendingReadState();
    },
    setActivePage(page, shouldReactWithScroll = true) {
      if (page < 0) {
        console.warn("Page out of bounds. Redirecting to 0.");
        return this.routeToPage(0);
      }
      if (page > this.books.current.maxPage) {
        console.warn(
          `Page out of bounds. Redirecting to ${this.books.current.maxPage}.`,
        );
        return this.routeToPage(this.books.current.maxPage);
      }
      this.reactWithScroll = Boolean(shouldReactWithScroll);
      this.page = +page;
      this.setRoutesAndReadPage(page);
      if (this.isPagesNotRoutes) {
        /*
         * ``cacheBook`` mode keeps every page mounted in the same
         * document, so a page change is a v-window slide — no real
         * route change. Update the URL via pushState instead.
         */
        const route = {
          name: "reader",
          params: { pk: this.books.current.pk },
          query: { page },
        };
        const { href } = router.resolve(route);
        history.pushState({}, undefined, href);
      }
      /*
       * Reset window scroll for any non-vertical mode. Previously
       * tied to the ``else`` branch above, which assumed ``cacheBook``
       * was always false (a snake_case typo on
       * ``READER_DEFAULTS.cache_book`` made the default resolve to
       * ``undefined``). Once that typo was fixed in v1.11 and
       * ``cacheBook`` defaulted to its real ``true``, horizontal
       * readers stopped getting a scroll-to-top on every page advance
       * — fitTo=Width pages taller than the viewport stuck the user
       * mid-scroll into the previous page.
       * Vertical mode handles its own scroll via ``scrollToPage``;
       * jumping the window to 0 there would collide with the
       * virtual-scroll position.
       */
      if (!this.activeSettings.isVertical) {
        window.scrollTo(0, 0);
      }
    },
    async loadGlobalSettings() {
      // Resolve after the settings land, so an awaiting caller sees them.
      try {
        const response = await READER_API.getSettings(null, ["global"]);
        const data = response.data?.scopes?.global;
        if (data) {
          this._applyGlobalSettings(data);
        }
      } catch (error) {
        console.error(error);
      }
    },
    /*
     * The page the prev/next page routes step from. The reader route keeps
     * the page in the query, never in params. A reload of the open book
     * steps from the store's page: in cacheBook mode pages move by
     * pushState, so the router's query lags behind.
     */
    _getRoutesPage(pk) {
      return this.page !== undefined && this._isCurrentBook(pk)
        ? this.page
        : Number(router.currentRoute.value.query?.page) || 0;
    },
    async loadBooks({ params, arc, mtime }) {
      const route = router.currentRoute.value;
      if (!params) {
        params = route.params;
      }
      if (!arc && route.query?.list) {
        // Continue Reading opens a comic with its list as the reading
        // order; the server keeps it for the books after. Read once: left
        // in the route, a later reload of this book would force the list
        // back over a reading order picked since.
        arc = { collection: "arcs", ids: [Number(route.query.list)] };
        const { list: _list, ...query } = route.query;
        void router
          .replace({ name: route.name, params: route.params, query })
          .catch(console.debug);
      }
      const pk = params.pk;
      const settings = { arc };
      if (!mtime) {
        mtime = route.query?.ts;
        if (!mtime) {
          mtime = this.mtime;
        }
      }
      /*
       * Single-flight: rapid Next-Book clicks abort the previous
       * fetch so its late response can't merge stale book settings
       * over the new book's state.
       */
      const signal = useAbortable("reader:loadBooks");
      try {
        const response = await READER_API.getReaderInfo(pk, settings, mtime, {
          signal,
        });
        const data = response.data;
        const books = data.books;

        // Undefined settings breaks code.
        const allBooks = [books?.prev, books?.current, books?.next];
        for (const book of allBooks) {
          if (book && !book.settings) {
            book.settings = {};
          }
        }
        // Generate routes.
        const routesBooks = this._getBookRoutes(books.prev, books.next);
        // Before the patch, while books.current is still the book on screen.
        const page = this._getRoutesPage(pk);

        this.$patch((state) => {
          state.books = books;
          state.arcs = data.arcs;
          state.arc = data.arc;
          state.routes.prev = this._getRouteParams(
            state.books.current,
            page,
            "prev",
          );
          state.routes.next = this._getRouteParams(
            state.books.current,
            page,
            "next",
          );
          state.routes.books = routesBooks;
          state.routes.close = data.closeRoute;
          state.empty = false;
          state.mtime = data.mtime;
          state.bookSettings = {};
        });

        // Load all three settings layers, global included, for the comic.
        if (books.current?.pk) {
          this.loadAllSettings(+books.current.pk);
          useReaderBookmarksStore().load(+books.current.pk);
        }
        return true;
      } catch (error) {
        if (isAbortError(error)) return;
        console.debug(error);
        this.empty = true;
      }
    },
    /*
     * Refresh gate for ``library.changed`` events: probe the scoped
     * ``/api/v4/mtime`` for the comic's arcs and reload the books only
     * when the max mtime differs from what we last fetched, so an
     * unrelated library change doesn't reload the open book.
     */
    async loadMtimes() {
      const arcs = [];
      for (const [collection, arcIdInfos] of Object.entries(this.arcs)) {
        for (const pks of Object.keys(arcIdInfos)) {
          const arc = { collection, pks };
          arcs.push(arc);
        }
      }
      if (arcs.length === 0) {
        /*
         * No arcs is a 500 from the mtime api. Use the same
         * ``{ collection, pks }`` shape the loop above produces — the
         * earlier ``{ r: "0" }`` was a typo that itself returned
         * 500 from the API, so the fallback never actually worked.
         */
        arcs.push({ collection: "root", pks: "0" });
      }
      /*
       * Dedup so concurrent callers (websocket fan-out across the
       * browser + reader stores, rapid notifications) share one
       * request. Key on the sorted arc list so distinct arc sets
       * don't collide; same-shape concurrent calls coalesce.
       */
      const dedupKey = `reader:loadMtimes:${arcs
        .map((a) => `${a.collection}/${a.pks}`)
        .toSorted((a, b) => {
          if (a === b) return 0;
          return a < b ? -1 : 1;
        })
        .join(",")}`;
      try {
        const response = await dedupedFetch(dedupKey, () =>
          COMMON_API.getMtime(arcs, {}),
        );
        const newMtime = response.data.maxMtime;
        return newMtime === this.mtime || this.loadBooks({ mtime: newMtime });
      } catch (error) {
        console.error(error);
      }
    },
    async _writeReadPage(page, book = this.books.current) {
      const collectionParams = {
        collection: "comics",
        ids: [+book.pk],
      };
      page = Math.max(Math.min(book.maxPage, page), 0);
      const updates = { page };
      if (page >= book.maxPage) {
        updates["finished"] = true;
      }
      /*
       * There is deliberately no branch that clears the flag.
       *
       * ``finished`` means "was finished at least once", so paging back
       * through a book the reader already reached the end of leaves it read;
       * only the explicit Mark Unread input un-finishes a comic. A card in
       * that state is honest about it -- the FINISHED end cap carries the
       * boolean and the short fill carries the real position (see
       * ``read-state.js``) -- and re-reading is not "in progress".
       */
      await BROWSER_API.updateReadState(collectionParams, {}, updates);
    },
    async updateComicSettings(updates) {
      const newBookSettings = {
        ...this.books.current.settings,
        ...updates,
      };
      ensureNoTwoPageVertical(newBookSettings);
      const pk = +this.books.current.pk;
      const payload = {
        ...newBookSettings,
        scope: "comics",
        scopePk: pk,
      };
      try {
        await READER_API.updateSettings(payload);
        // The reader may have moved to another book while this saved.
        if (this._isCurrentBook(pk)) {
          this.books.current.settings = newBookSettings;
        }
        this.bookSettings = {};
      } catch (error) {
        console.error(error);
      }
    },
    setScale(scale) {
      // Pages read the scale themselves, so a zoom keeps the book settings.
      this.clientSettings.scale = scale;
    },
    setSettingsClient(updates) {
      this.$patch((state) => {
        state.clientSettings = {
          ...state.clientSettings,
          ...updates,
        };
        state.bookSettings = {};
      });
    },
    async clearComicSettings() {
      const pk = +this.books?.current?.pk;
      if (!pk) return;
      try {
        await READER_API.resetSettings({ scope: "comics", scopePk: pk });
        this.$patch((state) => {
          if (this._isCurrentBook(pk)) {
            state.books.current.settings = {};
          }
          state.bookSettings = {};
        });
      } catch (error) {
        console.error(error);
      }
    },
    /*
     * Settings requests can outlive the book or series they were made for.
     * Their responses must only land on the book or scope still open.
     */
    _isCurrentBook(pk) {
      return +this.books.current?.pk === +pk;
    },
    _isIntermediateScope(scopeType, scopePk) {
      return (
        this.intermediateInfo?.scopeType === scopeType &&
        this.intermediateInfo?.scopePk === scopePk
      );
    },
    _getReadingListPk() {
      // When reading a reading list, pass its id for scoped settings.
      return this.arc?.collection === "arcs" && this.arc?.ids?.length
        ? this.arc.ids[0]
        : null;
    },
    async loadAllSettings(pk) {
      if (!pk) {
        return;
      }
      const arcCollection = this.arc?.collection || "series";
      const readingListPk = this._getReadingListPk();
      try {
        const response = await READER_API.getSettings(
          pk,
          ["global", arcCollection, "comics"],
          readingListPk,
        );
        // A later load for the book now open supersedes this one.
        if (!this._isCurrentBook(pk)) return;
        const data = response.data;
        const scopes = data.scopes || {};
        const scopeInfo = data.scopeInfo || {};

        // Determine the canonical intermediate scope key.
        const intermediateKey = ["series", "folders", "arcs"].find((k) =>
          Object.hasOwn(scopes, k),
        );
        const intermediateScopeInfo =
          intermediateKey && scopeInfo[intermediateKey];

        this.$patch((state) => {
          if (scopes.global) {
            state.globalSettings = {
              ...state.globalSettings,
              ...scopes.global,
            };
            state.globalLoaded = true;
          }
          state.intermediateSettings =
            (intermediateKey && scopes[intermediateKey]) || {};
          state.intermediateInfo = intermediateScopeInfo
            ? {
                scopeType: intermediateKey,
                scopePk: intermediateScopeInfo.pk,
                name: intermediateScopeInfo.name,
              }
            : null;
          if (scopes.comics && state.books.current) {
            state.books.current.settings = scopes.comics;
          }
          state.bookSettings = {};
        });
      } catch (error) {
        console.error(error);
      }
    },
    async updateIntermediateSettings(updates) {
      if (!this.intermediateInfo) {
        return;
      }
      const newSettings = {
        ...this.intermediateSettings,
        ...updates,
      };
      ensureNoTwoPageVertical(newSettings);
      const { scopeType, scopePk } = this.intermediateInfo;
      const payload = {
        ...newSettings,
        scope: scopeType,
        scopePk,
      };
      try {
        await READER_API.updateSettings(payload);
        this.$patch((state) => {
          if (this._isIntermediateScope(scopeType, scopePk)) {
            state.intermediateSettings = newSettings;
          }
          state.bookSettings = {};
        });
      } catch (error) {
        console.error(error);
      }
    },
    async clearIntermediateSettings() {
      if (!this.intermediateInfo) return;
      const { scopeType, scopePk } = this.intermediateInfo;
      try {
        await READER_API.resetSettings({ scope: scopeType, scopePk });
        this.$patch((state) => {
          if (this._isIntermediateScope(scopeType, scopePk)) {
            state.intermediateSettings = {};
          }
          state.bookSettings = {};
        });
      } catch (error) {
        console.error(error);
      }
    },
    async clearGlobalSettings() {
      try {
        const response = await READER_API.resetSettings({ scope: "global" });
        const data = response.data;
        this._applyGlobalSettings(data);
        this.clearComicSettings();
      } catch (error) {
        console.error(error);
      }
    },
    async updateGlobalSettings(updates) {
      const newGlobalSettings = {
        ...this.globalSettings,
        ...updates,
      };
      const payload = {
        ...newGlobalSettings,
        scope: "global",
      };
      try {
        const response = await READER_API.updateSettings(payload);
        const data = response.data;
        this._applyGlobalSettings(data);
        this.clearComicSettings();
      } catch (error) {
        console.error(error);
      }
    },
    setBookChangeFlag(direction) {
      direction = this.normalizeDirection(direction);
      const bookRoute = this.routes.books[direction];
      this.bookChange = bookRoute ? direction : undefined;
    },
    linkLabel(direction, suffix) {
      const prefix = direction === "prev" ? "Previous" : "Next";
      return `${prefix} ${suffix}`;
    },
    /*
     * ROUTE
     */
    normalizeDirection(direction) {
      return this.activeSettings.isReadInReverse
        ? DIRECTION_REVERSE_MAP[direction]
        : direction;
    },
    _validateRoute(params, book) {
      if (!book) {
        book = this.books.current;
      }
      if (!book) {
        return {};
      }
      const maxPage = book.maxPage ?? 0;
      if (params.page > maxPage) {
        params.page = maxPage;
        console.warn("Tried to navigate past the end of the book.");
      } else if (params.page < 0) {
        params.page = 0;
        console.warn("Tried to navigate before the beginning of the book.");
      }
      return params;
    },
    _routeTo(params, book) {
      params = this._validateRoute(params, book);
      if (this.isPagesNotRoutes && +params.pk === this.books.current.pk) {
        this.setActivePage(+params.page, true);
      } else {
        const route = {
          name: "reader",
          params: { pk: params.pk },
          query: { page: params.page },
        };
        void router.push(route).catch(console.debug);
      }
    },
    routeToDirectionOne(direction) {
      // Special two page adjuster
      direction = this.normalizeDirection(direction);
      const delta = direction === "prev" ? -1 : 1;
      const page = this.page + delta;
      // Check before writing, so a step past either end leaves the page alone.
      const isInBook = page >= 0 && page <= this.books.current.maxPage;
      if (!isInBook) {
        return;
      }
      this.page = page;
      const params = {
        pk: this.books.current.pk,
        page: page,
      };
      this._routeTo(params);
    },
    routeToDirection(direction) {
      direction = this.normalizeDirection(direction);
      const params = this.routes[direction];
      const bookRoute = this.routes.books[direction];
      if (params) {
        this._routeTo(params);
      } else if (bookRoute) {
        if (this.bookChange === direction) {
          this._routeTo(bookRoute, this.books[direction]);
        } else {
          // Block book change routes unless the book change flag is set.
          this.setBookChangeFlag(direction);
        }
      } else {
        console.debug("No route to direction", direction);
      }
    },
    routeToPage(page) {
      const params = { pk: this.books.current.pk, page };
      this._routeTo(params);
    },
    routeToBook(direction) {
      this._routeTo(this.routes.books[direction], this.books[direction]);
    },
    toRoute(params) {
      // The reader route is /read/:pk and carries the page in the query —
      // pager.vue reads route.query.page. Returning a bare { params: {pk,
      // page} } stuffs page where there is no :page segment, so vue-router
      // discards it and every flip lands back on the cover. Mirror the
      // { name, params:{pk}, query:{page} } shape _routeTo() pushes.
      return params
        ? {
            name: "reader",
            params: { pk: params.pk },
            query: { page: params.page },
          }
        : {};
    },
    // PREFETCH
    _prefetchServe(book) {
      // As page.vue asks for a page, or the prefetched URL is never used.
      return book.fileType === "PDF" ? this.pdfRenderMode : "auto";
    },
    _prefetchSrc(
      params,
      direction,
      isBookChange = false,
      isSecondPage = false,
    ) {
      if (!params) {
        return false;
      }
      const book = isBookChange ? this.books[direction] : this.books.current;
      if (!book) {
        return false;
      }
      let page = params.page;
      if (isSecondPage) {
        const settings = this.getBookSettings(book);
        if (!settings.twoPages) {
          return false;
        }
        page += 1;
      }
      if (page > book.maxPage) {
        return false;
      }
      const paramsPlus = {
        pk: params.pk,
        page,
        mtime: book.mtime,
        serve: this._prefetchServe(book),
      };
      return READER_API.getComicPageSource(paramsPlus);
    },
    prefetchLinks(params, direction, isBookChange = false) {
      if (!isBookChange && this.cacheBook) {
        return {};
      }
      const sources = [
        this._prefetchSrc(params, direction, isBookChange, false),
        this._prefetchSrc(params, direction, isBookChange, true),
      ];
      const link = [];
      for (const href of sources) {
        if (href) {
          link.push({ ...PREFETCH_LINK, href });
        }
      }
      return { link };
    },
    prefetchBook(book) {
      /*
       * PDF books now prefetch alongside CBZ — image-first responses
       * are cacheable as plain images, fallback responses cache as
       * PDF blobs that the next mount fetches via vue-pdf-embed.
       */
      if (!this.cacheBook) {
        return {};
      }
      const pk = book.pk;
      const serve = this._prefetchServe(book);
      const link = [];
      /*
       * Window the prefetch around the current page instead of
       * emitting a ``<link rel="prefetch">`` for every page in
       * the book. On a 1000-page omnibus the unbounded loop
       * pushed 1000 head entries — every one tracked by Unhead
       * and Vue, every one a DOM node the browser had to parse
       * before the rest of the document's lifecycle. The window
       * slides as the user advances (head() re-runs because the
       * computed reads ``state.page``), so sequential reading
       * still keeps a generous prefetch buffer ready while the
       * head node count stays bounded.
       *
       * The user's "Cache Entire Book" intent is preserved in
       * practice: the window covers far more than typical
       * read-ahead distance, and the browser fetches each page
       * as the window reaches it. Random-access readers may see
       * a brief delay on the first hit outside the window —
       * acceptable, since the actual fetch starts immediately
       * regardless of whether a prefetch hint was in flight.
       */
      const currentPage = this.page ?? 0;
      const start = Math.max(0, currentPage - PREFETCH_WINDOW);
      const end = Math.min(book.maxPage, currentPage + PREFETCH_WINDOW);
      for (let page = start; page <= end; page++) {
        const params = { pk, page, mtime: book.mtime, serve };
        const href = READER_API.getComicPageSource(params);
        if (href) {
          link.push({ ...PREFETCH_LINK, href });
        }
      }
      return { link };
    },
  },
});
