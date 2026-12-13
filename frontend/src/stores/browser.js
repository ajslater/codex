import { dequal } from "dequal";
import { defineStore } from "pinia";
import { toRaw } from "vue";

import {
  abortKey,
  dedupedFetch,
  isAbortError,
  useAbortable,
} from "@/api/v4/abortable";
import { HTTP_REDIRECT_CODES } from "@/api/v4/base";
import * as API from "@/api/v4/browser";
import BROWSER_CHOICES from "@/choices/browser-choices.json";
import BROWSER_DEFAULTS from "@/choices/browser-defaults.json";
import { IDENTIFIER_SOURCES, TOP_COLLECTION } from "@/choices/browser-map.json";
import BROWSER_TABLE_DEFAULT_COLUMNS from "@/choices/browser-table-default-columns.json";
import { READING_DIRECTION } from "@/choices/reader-map.json";
import { getTimestamp } from "@/datetime";
import router from "@/plugins/router";
import {
  collectionForRoute,
  normalizeParentIds,
  routeForCollection,
  routeReadingListPk,
} from "@/route";
import { useAuthStore } from "@/stores/auth";

// Browse-collection hierarchy, root → deepest. The store speaks the collection
// vocabulary end to end now; ``COLLECTIONS_REVERSED`` (deepest → root) drives the
// ``.indexOf`` hierarchy ordering in lowestShownCollection / getTopCollection / topCollection
// validation.
const COLLECTIONS = Object.freeze([
  "root",
  "publishers",
  "imprints",
  "series",
  "volumes",
  "comics",
]);
export const COLLECTIONS_REVERSED = Object.freeze([...COLLECTIONS].reverse());
/*
 * Settings a GET or a save replaces whole instead of merging, so an entry
 * can be removed: a reset returns ``tableColumns`` as ``{}``.
 */
const WHOLE_SETTINGS_KEYS = Object.freeze(new Set(["tableColumns"]));
const ALWAYS_ENABLED_TOP_COLLECTIONS = Object.freeze(
  new Set(["arcs", "comics"]),
);
const NO_REDIRECT_ON_SEARCH_COLLECTIONS = Object.freeze(
  new Set(["arcs", "comics", "folders"]),
);
/*
 * Nav collections whose bare root only a search belongs at: it has no
 * breadcrumbs above it. Entering a search redirects into one of these
 * (``lowestShownCollection``), so leaving the search must leave it.
 */
const SEARCH_ROOT_COLLECTIONS = Object.freeze(
  new Set(["imprints", "series", "volumes"]),
);
const NON_BROWSE_COLLECTIONS = Object.freeze(new Set(["arcs", "folders"]));
const SEARCH_HIDE_TIMEOUT = 5000;
const FILTER_ONLY_KEYS = Object.freeze(["filters", "q"]);
const METADATA_LOAD_KEYS = Object.freeze(["filters", "q", "mtime"]);

/*
 * Default-columns gating. ``imprint_name`` and ``volume_name`` lead
 * the per-top-collection default column tuples (see
 * ``BROWSER_TABLE_DEFAULT_COLUMNS``), but a user who has the
 * matching ``show.imprints`` / ``show.volumes`` flags off — i.e., they
 * hide imprints / volumes from breadcrumb navigation — almost certainly
 * doesn't want those columns leading their default column set
 * either. The backend mirrors this in ``default_columns_filtered``;
 * the two stay in sync via this constant.
 */
const _SHOW_GATED_COLUMNS = Object.freeze({
  imprint_name: "imprints",
  volume_name: "volumes",
});

export function filterShowGatedDefaults(cols, show) {
  if (!cols || cols.length === 0) return cols ?? [];
  const showMap = show && typeof show === "object" ? show : {};
  const blocked = new Set();
  for (const [col, flag] of Object.entries(_SHOW_GATED_COLUMNS)) {
    if (showMap[flag] !== true) blocked.add(col);
  }
  return blocked.size === 0 ? cols : cols.filter((c) => !blocked.has(c));
}

/*
 * A bookmark filter at the site default reads as "not filtered": Clear
 * All Filters has nothing to clear. ``undefined`` and ``null`` are unset.
 */
// Filters that hold one value rather than a list.
const SCALAR_FILTERS = Object.freeze(new Set(["bookmark"]));
/*
 * The filters set to match all ticked values, not any. A setting kept with
 * the filters, but it filters nothing itself.
 */
export const MATCH_ALL_FILTER = "matchAll";
// Filters settings that are not a filter of comics with values ticked.
const NOT_TICKED_FILTERS = Object.freeze(
  new Set([...SCALAR_FILTERS, MATCH_ALL_FILTER]),
);
/*
 * A tick reloads the page after the last of a quick run of ticks. An
 * aborted request still runs to the end on the server, on one of a few
 * pooled workers, so cancelling per tick would not save the work.
 */
const FILTER_RELOAD_WAIT = 200;

export function isDefaultBookmarkFilter(bookmark) {
  const siteDefault = useAuthStore().defaults?.browser?.bookmark ?? "";
  return [null, siteDefault, undefined].includes(bookmark);
}

// The registry's column set for a collection, show-gated.
export function registryTableColumns(topCollection, show) {
  return filterShowGatedDefaults(
    BROWSER_TABLE_DEFAULT_COLUMNS[topCollection] ?? [],
    show,
  );
}

/*
 * The column set a collection shows, per collection: the visitor's own
 * list, else the admin's site default, else the show-gated registry
 * default. An empty list counts as unset at every step. Site defaults are
 * never copied into a visitor's row, so a visitor who customized one
 * collection still follows the admin's later changes to the others.
 */
export function resolveTableColumns(
  topCollection,
  tableColumns,
  show,
  siteTableColumns,
) {
  for (const columns of [
    tableColumns?.[topCollection],
    siteTableColumns?.[topCollection],
  ]) {
    if (columns?.length > 0) return columns;
  }
  return registryTableColumns(topCollection, show);
}

// The site default table columns ``/session`` delivered, if any.
export function siteTableColumns() {
  return useAuthStore().defaults?.browser?.tableColumns;
}

/*
 * Per-top-collection default order applied when the user hits the
 * "Cancel" button on the loading spinner. Cover view, Folder,
 * StoryArc, Publisher and Comic top-collections all want the plain
 * ``sort_name`` single sort — Comic's order pipeline already
 * expands ``sort_name`` into the full
 * ``publisher_sort_name → ... → sort_name`` ladder via
 * ``_add_comic_order_by``, so a single key is enough.
 *
 * Imprint, Series and Volume in *table* mode want a multi-column
 * sort that respects the collection hierarchy: rows of an Imprint
 * list are sorted publisher-then-name; rows of a Series list are
 * publisher-then-imprint-then-name; rows of a Volume list are
 * publisher-then-imprint-then-series-then-name (Volume.sort_name
 * itself expands to ``name, number_to`` in
 * :func:`add_order_by`).
 */
const _DEFAULT_TABLE_ORDER = Object.freeze({
  imprints: Object.freeze({
    orderBy: "publisher_name",
    orderExtraKeys: [Object.freeze({ key: "sort_name", reverse: false })],
  }),
  series: Object.freeze({
    orderBy: "publisher_name",
    orderExtraKeys: [
      Object.freeze({ key: "imprint_name", reverse: false }),
      Object.freeze({ key: "sort_name", reverse: false }),
    ],
  }),
  volumes: Object.freeze({
    orderBy: "publisher_name",
    orderExtraKeys: [
      Object.freeze({ key: "imprint_name", reverse: false }),
      Object.freeze({ key: "series_name", reverse: false }),
      Object.freeze({ key: "sort_name", reverse: false }),
    ],
  }),
});

const _DEFAULT_SINGLE_ORDER = Object.freeze({
  orderBy: "sort_name",
  orderExtraKeys: [],
});

function _defaultOrderFor(topCollection, viewMode) {
  return viewMode === "table" &&
    Object.hasOwn(_DEFAULT_TABLE_ORDER, topCollection)
    ? _DEFAULT_TABLE_ORDER[topCollection]
    : _DEFAULT_SINGLE_ORDER;
}

/*
 * Read the live browser route as the internal {collection, pks, page} shape the
 * store logic expects. collection is the collection value ("publishers",
 * "series", …) with the synthetic "root" for the bare publishers list; pks is
 * the raw "5,7" parent-ids segment (or "" at root — no dummy 0 sentinel); page
 * is the ?page= query as a string (default "1") so the redirect/dequal matches.
 */
const liveBrowseParams = () => {
  const route = router.currentRoute.value;
  const parentIds = route.params.parentIds;
  const { collection } = collectionForRoute({
    collection: route.params.collection,
    parentIds,
  });
  const pks = parentIds || "";
  return { collection, pks, page: String(route.query.page || 1) };
};

/*
 * Convert an internal {name, params:{collection, pks, page}} browser route into
 * a pushable v4 collection route. Idempotent: an already-collection route passes
 * through. A numeric page is kept in the query even when 1 (the validate logic
 * uses a numeric page to force a breadcrumb-repopulating redirect); a string
 * "1" is dropped for a clean root URL.
 */
const toBrowseRoute = (route) => {
  const params = route?.params || {};
  // Accept either the v4 {collection, parentIds} dialect (backend route
  // objects: breadcrumbs, last_route, redirect.route) or the internal
  // {collection, pks} engine shape (client-built redirects, liveBrowseParams).
  // Both carry `collection`; disambiguate on which parent-ids key is present
  // (engine shapes always carry `pks`, even ""; v4 routes carry `parentIds`).
  let collection;
  let parentIds;
  if (params.pks === undefined) {
    collection = params.collection;
    parentIds = normalizeParentIds(params.parentIds);
  } else {
    ({ collection, parentIds } = routeForCollection({
      collection: params.collection,
      pks: params.pks,
    }));
  }
  const out = { name: route?.name || "browser", params: { collection } };
  if (parentIds.length > 0) {
    out.params.parentIds = parentIds.join(",");
  }
  const query = { ...route?.query };
  const page = params.page;
  if (
    page !== undefined &&
    (typeof page === "number" || String(page) !== "1")
  ) {
    query.page = Number(page);
  }
  if (Object.keys(query).length > 0) {
    out.query = query;
  }
  if (route?.hash) {
    out.hash = route.hash;
  }
  return out;
};

const redirectRoute = (route) => {
  if (route && route.params) {
    void router.push(toBrowseRoute(route)).catch(console.warn);
  }
};

/*
 * A page load makes the filter menu's choices out of date. With the menu
 * closed, empty them, so its next open fetches them. With it open, keep
 * them and mark them stale: emptying swaps the open sub-menu for a
 * spinner, losing its search text and tab, and nothing refetches them
 * until the menu reopens.
 */
const expireDynamicChoices = (state) => {
  if (state.filterMenuOpen) {
    state.choicesStale = true;
  } else {
    state.choices.dynamic = undefined;
    state.choicesStale = false;
  }
};

const notEmptyOrBool = (value) => {
  return (value && Object.keys(value).length > 0) || typeof value === "boolean";
};

export const useBrowserStore = defineStore("browser", {
  state: () => ({
    choices: {
      static: Object.freeze({
        bookmark: BROWSER_CHOICES.BOOKMARK_FILTER,
        collectionNames: TOP_COLLECTION,
        settingsCollection: BROWSER_CHOICES.SETTINGS_COLLECTION,
        readingDirection: READING_DIRECTION,
        identifierSources: IDENTIFIER_SOURCES,
      }),
      dynamic: undefined,
    },
    settings: {
      breadcrumbs: [],
      filters: BROWSER_DEFAULTS.filters,
      orderBy: BROWSER_DEFAULTS.orderBy,
      orderReverse: BROWSER_DEFAULTS.orderReverse,
      orderExtraKeys: BROWSER_DEFAULTS.orderExtraKeys ?? [],
      collectionOrderMemory: BROWSER_DEFAULTS.collectionOrderMemory ?? {},
      search: BROWSER_DEFAULTS.search,
      show: BROWSER_DEFAULTS.show,
      topCollection: BROWSER_DEFAULTS.topCollection,
      twentyFourHourTime: BROWSER_DEFAULTS.twentyFourHourTime,
      showMissingIssues: BROWSER_DEFAULTS.showMissingIssues,
      viewMode: BROWSER_DEFAULTS.viewMode,
      tableColumns: BROWSER_DEFAULTS.tableColumns,
      tableCoverSize: BROWSER_DEFAULTS.tableCoverSize,
    },
    page: {
      adminFlags: {
        // determined by api
        folderView: undefined,
        importMetadata: undefined,
      },
      title: {
        collectionName: undefined,
        collectionCount: undefined,
      },
      librariesExist: undefined,
      modelCollection: undefined,
      numPages: 1,
      collections: [],
      books: [],
      fts: undefined,
      searchError: undefined,
      mtime: 0,
    },
    // LOCAL UI
    filterMode: "base",
    // The filter menu is open; its choices outlive page loads, as stale.
    filterMenuOpen: false,
    choicesStale: false,
    filterReloadTimeout: undefined,
    // Page fetches in flight, full or in place.
    pageFetches: 0,
    browserPageLoaded: false,
    // True once this session's stored settings arrived; stops the first-paint
    // site-default seed from ever overwriting them.
    browserSettingsLoaded: false,
    isSearchOpen: false,
    isSearchHelpOpen: false,
    searchHideTimeout: undefined,
    // Saved settings
    savedSettingsList: [],
    savedSettingsSnackbar: [],
  }),
  getters: {
    collectionNames() {
      const collectionNames = {};
      for (const [key, pluralName] of Object.entries(TOP_COLLECTION)) {
        collectionNames[key] =
          pluralName === "Series" ? pluralName : pluralName.slice(0, -1);
      }
      return collectionNames;
    },
    topCollectionChoices() {
      const choices = [];
      for (const item of BROWSER_CHOICES.TOP_COLLECTION) {
        if (this._isRootCollectionEnabled(item.value)) {
          choices.push(item);
        }
      }
      return choices;
    },
    topCollectionChoicesMaxLen() {
      return this._maxLenChoices(BROWSER_CHOICES.TOP_COLLECTION);
    },
    orderByChoices(state) {
      /*
       * Cover view's dropdown filters down to a curated subset
       * (BROWSER_CHOICES.COVER_ORDER_BY_KEYS). The table view exposes
       * every sortable column via its own header clicks, so it doesn't
       * need this dropdown — but the dropdown can still come into
       * view momentarily during a viewMode transition or on mobile
       * fallback. The set is keyed for fast lookup.
       */
      const coverKeys = new Set(BROWSER_CHOICES.COVER_ORDER_BY_KEYS);
      const choices = [];
      for (const item of BROWSER_CHOICES.ORDER_BY) {
        if (
          !coverKeys.has(item.value) ||
          (item.value === "path" && !state.page.adminFlags.folderView) ||
          (item.value === "child_count" &&
            state.page.modelCollection === "comics") ||
          (item.value === "search_score" &&
            (!state.settings.search || !state.page.fts))
        ) {
          // denied order_by condition
          continue;
        }
        choices.push(item);
      }
      return choices;
    },
    orderByChoicesMaxLen() {
      return this._maxLenChoices(BROWSER_CHOICES.ORDER_BY);
    },
    filterByChoicesMaxLen() {
      return this._maxLenChoices(BROWSER_CHOICES.BOOKMARK_FILTER);
    },
    isAuthorized() {
      return useAuthStore().isAuthorized;
    },
    isDynamicFiltersSelected(state) {
      /*
       * "Dynamic" = anything beyond the bookmark choice. Every other
       * filter is a list, so a non-empty one lights the multi-filter
       * indicator.
       */
      for (const [name, array] of Object.entries(state.settings.filters)) {
        if (array?.length > 0 && !NOT_TICKED_FILTERS.has(name)) {
          return true;
        }
      }
      return false;
    },
    isFiltersClearable(state) {
      const isDefaultBookmarkValueSelected = isDefaultBookmarkFilter(
        state.settings.filters.bookmark,
      );
      return !isDefaultBookmarkValueSelected || this.isDynamicFiltersSelected;
    },
    lowestShownCollection(state) {
      let lowestCollection = "root";
      const topCollectionIndex = COLLECTIONS_REVERSED.indexOf(
        state.settings.topCollection,
      );
      for (const [index, collection] of [...COLLECTIONS_REVERSED].entries()) {
        const show = state.settings.show[collection];
        if (show) {
          if (index <= topCollectionIndex) {
            lowestCollection = collection;
          }
          break;
        }
      }
      return lowestCollection;
    },
    isSearchMode(state) {
      return Boolean(state.settings.search);
    },
    lastRoute(state) {
      const params =
        state.settings?.breadcrumbs?.at(-1) || globalThis.CODEX.LAST_ROUTE;
      return params
        ? toBrowseRoute({ name: "browser", params })
        : { name: "home" };
    },
    filterOnlySettings(state) {
      return this._filterSettings(state, FILTER_ONLY_KEYS);
    },
    metadataSettings(state) {
      return this._filterSettings(state, METADATA_LOAD_KEYS);
    },
    routeKey() {
      const { collection, pks, page } = liveBrowseParams();
      return `${collection}:${pks}:${page}`;
    },
  },
  actions: {
    /*
     * UTILITY
     */
    bustCoverCache({ ids, coverCustomPk }) {
      if (!ids?.length) return;
      const target = new Set(ids);
      const ts = Date.now();
      const updateRow = (row) => {
        if (!row?.ids?.some((pk) => target.has(pk))) return;
        row.coverCustomPk = coverCustomPk;
        row.mtime = ts;
      };
      for (const row of this.page.collections) updateRow(row);
      for (const row of this.page.books) updateRow(row);
    },
    _filterSettings(state, keys) {
      const picked = {};
      for (const [key, value] of Object.entries(state.settings)) {
        if (!keys.includes(key)) continue;
        // Send only the filters in use; the server treats a missing one as unset.
        const kept =
          key === "filters"
            ? Object.fromEntries(
                Object.entries(value).filter(([, sub]) => notEmptyOrBool(sub)),
              )
            : value;
        if (notEmptyOrBool(kept)) picked[key] = kept;
      }
      return picked;
    },
    _maxLenChoices(choices) {
      let maxLen = 0;
      for (const item of choices) {
        if (item && item.title && item.title.length > maxLen) {
          maxLen = item.title.length;
        }
      }
      return maxLen;
    },
    identifierSourceTitle(idSource) {
      if (!idSource) {
        return idSource;
      }
      const lowerIdSource = idSource.toLowerCase();
      const longName = this.choices.static.identifierSources[lowerIdSource];
      return longName || idSource;
    },
    fixUniverseTitles(universes) {
      const items = [];
      for (const oldItem of universes) {
        const item = { ...oldItem };
        if (item.designation) {
          item.name += ` (${item.designation})`;
        }
        items.push(item);
      }
      return items;
    },
    setIsSearchOpen(value) {
      this.isSearchOpen = value;
    },
    /*
     * VALIDATORS
     */
    _isRootCollectionEnabled(topCollection) {
      if (ALWAYS_ENABLED_TOP_COLLECTIONS.has(topCollection)) {
        return true;
      }
      return topCollection == "folders"
        ? this.page.adminFlags?.folderView
        : this.settings.show[topCollection];
    },
    /*
     * COLLECTION ORDER MEMORY
     *
     * Each top collection remembers the sort it was last browsed with, so
     * switching between them (or leaving and returning from a search)
     * restores that sort instead of dragging one global sort everywhere.
     * A collection with nothing filed keeps whatever sort arrives with it.
     */
    _stashCollectionOrder(data, topCollection) {
      /*
       * File the sort ``topCollection`` is being left in. ``search_score``
       * is never filed: it only means anything while that search runs.
       */
      const { orderBy, orderReverse, orderExtraKeys } = this.settings;
      if (!topCollection || !orderBy || orderBy === "search_score") {
        return;
      }
      data.collectionOrderMemory = {
        ...(data.collectionOrderMemory ?? this.settings.collectionOrderMemory),
        [topCollection]: {
          orderBy,
          orderReverse,
          orderExtraKeys: [...(orderExtraKeys ?? [])],
        },
      };
    },
    _applyOrder(data, order) {
      /*
       * Write a sort into a settings payload without overruling one the
       * payload already asks for: a sort the user just picked outranks
       * anything filed away earlier.
       */
      if (!Object.hasOwn(data, "orderBy")) {
        data.orderBy = order.orderBy;
      }
      if (!Object.hasOwn(data, "orderReverse")) {
        data.orderReverse = order.orderReverse;
      }
      if (!Object.hasOwn(data, "orderExtraKeys")) {
        data.orderExtraKeys = [...(order.orderExtraKeys ?? [])];
      }
    },
    _restoreCollectionOrder(data, topCollection) {
      // Hand back the sort topCollection was last browsed with, if any.
      const memory =
        data.collectionOrderMemory ?? this.settings.collectionOrderMemory;
      const order = memory?.[topCollection];
      if (!order) {
        return false;
      }
      this._applyOrder(data, order);
      return true;
    },
    _restoreSearchOrder(data) {
      /*
       * Hand the sort back when a search ends: the one this collection was
       * last browsed with, or its plain default when nothing was filed.
       */
      if (this._restoreCollectionOrder(data, this.settings.topCollection)) {
        return;
      }
      this._applyOrder(data, {
        orderBy:
          this.settings.topCollection === "folders" ? "filename" : "sort_name",
        orderReverse: false,
        orderExtraKeys: [],
      });
    },
    _applyCollectionOrderMemory(data, isCollectionSwitch) {
      /*
       * Swap the remembered sorts over a user's top collection change.
       * Server-sent payloads (settings load, saved view, redirect) carry
       * their own sort and are left alone; the backend files those.
       */
      if (!isCollectionSwitch) {
        return;
      }
      this._stashCollectionOrder(data, this.settings.topCollection);
      if (!this.settings.search && !data.search) {
        // A search owns the sort until it's cleared.
        this._restoreCollectionOrder(data, data.topCollection);
      }
    },
    _validateSearch(data) {
      if (!this.settings.search && !data.search) {
        // if cleared search check for bad order_by
        if (this.settings.orderBy === "search_score") {
          this._restoreSearchOrder(data);
        }
        return;
      }
      if (this.settings.search) {
        // A search was active. If it's being cleared, undo the redirect the
        // first search performed: entering search sends us down to
        // ``lowestShownCollection`` (below), so clearing from that
        // redirected-into root must send us back to the top collection.
        // Otherwise we'd strand the user at e.g. the series root with no
        // parent breadcrumbs / up-arrows. Any such root counts, not just
        // today's ``lowestShownCollection``: the show flags can change
        // while the search runs.
        if (Object.hasOwn(data, "search") && !data.search) {
          this._restoreSearchOrder(data);
          const { collection, pks } = liveBrowseParams();
          if (!pks && SEARCH_ROOT_COLLECTIONS.has(collection)) {
            return { params: { collection: "root", pks: "", page: "1" } };
          }
        }
        // Still searching (or nothing to undo): don't redirect.
        return;
      }
      // If first search redirect to lowest collection and change order.
      // File the sort first so clearing the search can hand it back.
      this._stashCollectionOrder(data, this.settings.topCollection);
      data.orderBy = "search_score";
      data.orderReverse = true;
      const collection = liveBrowseParams().collection;
      if (
        NO_REDIRECT_ON_SEARCH_COLLECTIONS.has(collection) ||
        collection === this.lowestShownCollection
      ) {
        return;
      }
      return {
        params: { collection: this.lowestShownCollection, pks: "", page: "1" },
      };
    },
    _validateTopCollection(data, redirect) {
      /*
       * If the top collection changed super-collections or we're at the root
       * collection and the new top collection is above the proper nav collection
       */
      const currentParams = liveBrowseParams();
      const currentCollection = currentParams?.collection;
      const newTopCollection = data.topCollection;
      if (
        currentCollection === "root" &&
        !NON_BROWSE_COLLECTIONS.has(data.topCollection)
      ) {
        return redirect;
        // root collection can have any top collections?
      }

      const oldTopCollection = this.settings.topCollection;
      if (
        oldTopCollection === newTopCollection ||
        !newTopCollection ||
        newTopCollection === currentCollection ||
        (!oldTopCollection && newTopCollection)
      ) {
        /*
         * First url, initializing settings.
         * or
         * topCollection didn't change.
         * or
         * topCollection and collection are the same, request is well formed.
         */
        return redirect;
      }
      const oldTopCollectionIndex =
        COLLECTIONS_REVERSED.indexOf(oldTopCollection);
      const newTopCollectionIndex =
        COLLECTIONS_REVERSED.indexOf(newTopCollection);
      const isNewTopCollectionBrowse = newTopCollectionIndex !== -1;
      const areBothBrowseCollections =
        isNewTopCollectionBrowse && oldTopCollectionIndex !== -1;

      // Construct and return new redirect
      let params;
      if (areBothBrowseCollections) {
        if (oldTopCollectionIndex < newTopCollectionIndex) {
          /*
           * new top collection is a parent (REVERSED)
           * Signal that we need new breadcrumbs. we do that by redirecting in place?
           */
          params = currentParams;
          /*
           * Make a numeric page so won't trigger the redirect remover and will always
           * redirect so we repopulate breadcrumbs
           */
          params.page = +params.page;
        } else {
          /*
           * New top collection is a child (REVERSED)
           * Redirect to the new root.
           */
          params = { collection: "root", pks: "", page: "1" };
        }
      } else {
        // redirect to the new TopCollection
        const collection = isNewTopCollectionBrowse ? "root" : newTopCollection;
        params = { collection, pks: "", page: "1" };
      }
      return { params };
    },
    getTopCollection(collection) {
      // Similar to browser store logic.
      let topCollection;
      if (
        this.settings.topCollection === collection ||
        NON_BROWSE_COLLECTIONS.has(collection)
      ) {
        topCollection = collection;
      } else {
        const collectionIndex = COLLECTIONS_REVERSED.indexOf(collection); // + 1;
        // Determine browse top collection
        for (const testCollection of COLLECTIONS_REVERSED.slice(
          collectionIndex,
        )) {
          if (
            testCollection !== "root" &&
            this.settings.show[testCollection] === true
          ) {
            topCollection = testCollection;
            break;
          }
        }
      }
      return topCollection;
    },
    /*
     * TABLE VIEW
     */
    _resolveTableColumns() {
      /*
       * Pick the column set for the current table-view request.
       * Persisted overrides (``settings.tableColumns[topCollection]``) win
       * over the admin's site default, which wins over the registry
       * defaults; all fall back to an empty tuple for unknown
       * top-collections (the backend then uses its own defaults).
       * Registry defaults are filtered by the user's ``show.imprints``
       * and ``show.volumes`` flags so a user who hides imprints / volumes
       * from breadcrumb navigation doesn't get those columns leading
       * their table view either.
       */
      return resolveTableColumns(
        this.settings.topCollection ?? "publishers",
        this.settings.tableColumns,
        this.settings.show,
        siteTableColumns(),
      );
    },
    /*
     * MUTATIONS
     */
    _addSettings(data) {
      this.$patch((state) => {
        for (let [key, value] of Object.entries(data)) {
          const newValue =
            !WHOLE_SETTINGS_KEYS.has(key) &&
            typeof state.settings[key] === "object" &&
            !Array.isArray(state.settings[key])
              ? { ...state.settings[key], ...value }
              : value;
          if (!dequal(state.settings[key], newValue)) {
            state.settings[key] = newValue;
          }
        }
        if (state.settings.search && !state.isSearchOpen) {
          state.isSearchOpen = true;
        }
      });
      this.startSearchHideTimeout();
    },
    /*
     * Paint the admin's site defaults before this session's own settings
     * arrive. Only until ``loadSettings`` lands, so a later ``/session``
     * refetch can never overwrite real settings. Assigns fresh objects:
     * the initial state shares the imported ``BROWSER_DEFAULTS`` objects.
     * ``tableColumns`` isn't seeded; ``resolveTableColumns`` already falls
     * back to the site default.
     */
    seedSiteDefaults(defaults) {
      if (!defaults || this.browserSettingsLoaded) return false;
      const {
        bookmark,
        orderBy,
        tableColumns: _tableColumns,
        ...seed
      } = structuredClone(toRaw(defaults));
      this.$patch((state) => {
        state.settings = {
          ...state.settings,
          ...seed,
          // Automatic sort: the settings GET fills in the collection's sort.
          orderBy: orderBy || BROWSER_DEFAULTS.orderBy,
          filters: { ...state.settings.filters, bookmark },
        };
      });
      return true;
    },
    _validateAndSaveSettings(data) {
      /*
       * Decide before the validators run: they inject an ``orderBy`` of
       * their own, which would otherwise read as a payload that already
       * carries a sort.
       */
      const isCollectionSwitch =
        Boolean(data?.topCollection) &&
        data.topCollection !== this.settings.topCollection &&
        !Object.hasOwn(data, "orderBy");
      let redirect = this._validateSearch(data);
      this._applyCollectionOrderMemory(data, isCollectionSwitch);
      redirect = this._validateTopCollection(data, redirect);
      if (dequal(redirect?.params, liveBrowseParams())) {
        // not triggered if page is numeric, which is intended.
        redirect = undefined;
      }

      // Add settings
      if (data) {
        this._addSettings(data);
      }
      return redirect;
    },
    async setSettings(data) {
      // Save settings to state and re-get the objects.
      const redirect = this._validateAndSaveSettings(data);
      this.browserPageLoaded = true;
      if (redirect) {
        redirectRoute(redirect);
      } else {
        // Awaited, as clearOneFilter does: the page load clears
        // ``choices.dynamic``, so a caller reloading them must wait for it.
        await this.loadBrowserPage(undefined, true);
      }
    },
    tickFilters(filters) {
      /*
       * A tick in an open filter sub-menu: the filter changes at once, so
       * the checkbox answers, and the page reloads in place after the
       * last of a quick run of ticks.
       */
      this._addSettings({ filters });
      clearTimeout(this.filterReloadTimeout);
      this.filterReloadTimeout = setTimeout(() => {
        this.filterReloadTimeout = undefined;
        void this.reloadFilteredPage();
      }, FILTER_RELOAD_WAIT);
    },
    async reloadFilteredPage() {
      if (!this.isAuthorized) {
        return;
      }
      const outcome = await this._fetchBrowserPage(this.page.mtime, {
        inPlace: true,
      });
      if (outcome === "loaded") {
        API.updateSettings(this.settings);
      }
    },
    setFilterMenuOpen(open) {
      this.$patch((state) => {
        state.filterMenuOpen = open;
        if (open) {
          return;
        }
        state.filterMode = "base";
        if (!state.choicesStale) {
          return;
        }

        state.choices.dynamic = undefined;
        state.choicesStale = false;
      });
    },
    async clearOneFilter(filterName) {
      this.$patch((state) => {
        state.filterMode = "base";
        state.settings.filters[filterName] = [];
        state.browserPageLoaded = true;
      });
      await this.loadBrowserPage(undefined, true);
    },
    async clearFilters(shouldClearAll = false) {
      let redirect;
      try {
        const response = await API.resetSettings();
        const data = response.data;
        if (shouldClearAll) {
          /*
           * Leave the root the search redirected into, as clearing it
           * from the search box does. Only the redirect is wanted: the
           * reset brings its own sort.
           */
          redirect = this._validateSearch({ search: data.search });
        }
        this.$patch((state) => {
          state.settings.filters = data.filters;
          state.filterMode = "base";
          if (shouldClearAll) {
            state.settings.search = data.search;
            state.settings.orderBy = data.orderBy;
            state.settings.orderReverse = data.orderReverse;
            // Assigned, not merged: a reset empties the memory, and
            // ``_addSettings``' merge could never remove an entry.
            state.settings.collectionOrderMemory =
              data.collectionOrderMemory ?? {};
          }
          state.browserPageLoaded = true;
        });
      } catch (error) {
        console.error(error);
      }
      if (redirect) {
        redirectRoute(redirect);
      } else {
        await this.loadBrowserPage(undefined, true);
      }
    },
    async setBookmarkFinished(params, finished) {
      if (!this.isAuthorized) {
        return;
      }
      await API.updateCollectionBookmarks(params, this.filterOnlySettings, {
        finished,
      });
      this.loadBrowserPage(getTimestamp());
    },
    async forceUpdateCollection(params) {
      if (!this.isAuthorized) {
        return;
      }
      await API.forceUpdateCollection(params, this.filterOnlySettings);
    },
    clearSearchHideTimeout() {
      clearTimeout(this.searchHideTimeout);
    },
    startSearchHideTimeout() {
      if (!this.isSearchOpen) {
        return;
      }
      const search = this.settings.search;
      if (search || this.isSearchHelpOpen) {
        this.clearSearchHideTimeout();
      } else {
        this.searchHideTimeout = setTimeout(() => {
          const search = this.settings.search;
          if (!search) {
            this.setIsSearchOpen(false);
          }
        }, SEARCH_HIDE_TIMEOUT);
      }
    },
    setSearchHelpOpen(value) {
      this.isSearchHelpOpen = value;
      this.startSearchHideTimeout();
    },
    /*
     * ROUTE
     */
    routeToPage(page) {
      const params = { ...liveBrowseParams(), page };
      void router
        .push(toBrowseRoute({ name: "browser", params }))
        .catch(console.warn);
    },
    handlePageError(error) {
      if (HTTP_REDIRECT_CODES.has(error?.response?.status)) {
        console.debug(error);
        // The v4 interceptor has already unwrapped the envelope, so
        // this is the redirect detail itself: {route, settings, reason}.
        const data = error.response.data || {};
        if (data.settings) {
          this.setSettings(data.settings);
          // Prevent settings reload in loadBrowserPage() erasing the set.
          this.browserPageLoaded = true;
        }
        if (data.route) {
          redirectRoute(data.route);
        }
      } else {
        return console.error(error);
      }
    },
    /*
     * LOAD
     */
    async loadSettings() {
      if (!this.isAuthorized) {
        return;
      }
      this.$patch((state) => {
        state.browserPageLoaded = false;
        expireDynamicChoices(state);
      });
      const collection = liveBrowseParams().collection;
      try {
        const response = await API.getSettings({ collection });
        const data = response.data;
        const redirect = this._validateAndSaveSettings(data);
        this.browserSettingsLoaded = true;
        this.browserPageLoaded = true;
        if (redirect) {
          redirectRoute(redirect);
        } else {
          await this.loadBrowserPage();
        }
      } catch (error) {
        this.browserPageLoaded = true;
        this.handlePageError(error);
      }
    },
    async cancelBrowserPage() {
      /*
       * User-initiated cancel for a long-running browser request.
       * Surfaces in the UI as a "Cancel" button next to the
       * indeterminate spinner after a 10s grace period.
       *
       * Stays on the current route. Keeps filters, search, view-
       * mode, top-collection, columns, and every other display
       * preference. Only resets the order to the per-top-collection
       * default (see ``_defaultOrderFor``) so the next fetch lands
       * on a configuration the backend can serve quickly.
       *
       * Aborting fires the catch in ``loadBrowserPage`` which
       * swallows the AbortError; the follow-up ``setSettings``
       * call PATCHes the new order, re-loads, and persists. If no
       * request is actually pending we leave everything alone —
       * the spinner is showing for some other reason (initial
       * libraries fetch, settings load) and the cancel button
       * shouldn't have been clickable.
       */
      const aborted = abortKey("browser:loadBrowserPage");
      if (!aborted) return;
      const order = _defaultOrderFor(
        this.settings.topCollection,
        this.settings.viewMode,
      );
      await this.setSettings({
        orderBy: order.orderBy,
        orderReverse: false,
        orderExtraKeys: order.orderExtraKeys,
      });
    },
    _pageRequestSettings() {
      /*
       * Table mode requests need ``columns=`` so the backend knows
       * which fields to project / annotate. The list comes from the
       * user's persisted table_columns map (per top-collection) and falls
       * back to the registry defaults; cover mode never sets it.
       */
      return this.settings.viewMode === "table"
        ? { ...this.settings, columns: this._resolveTableColumns().join(",") }
        : this.settings;
    },
    async refreshIfShowingLists() {
      /*
       * After a list's membership changed: refresh a page that shows lists,
       * a list's own or one under a ticked Reading Lists filter, in place.
       * Cover view had nothing watching; the table refreshes for its own
       * Reading Lists column. Only the browser has a page to refresh: the
       * reader's route has no collection to browse.
       */
      const route = router.currentRoute.value;
      if (route.name !== "browser") return;
      const ownList = routeReadingListPk(route.params);
      const ticked = this.settings.filters?.readingLists?.length;
      if (ownList || ticked) await this.refreshBrowserPage();
    },
    async syncReadingListsFilter() {
      /*
       * A list deleted elsewhere is dropped from the server's stored
       * filters, not from this copy, which would go on naming it. Reload
       * the settings when a ticked list is gone there, and only then.
       */
      const ticked = this.settings.filters?.readingLists || [];
      if (ticked.length === 0 || !this.isAuthorized) return;
      try {
        const { collection } = liveBrowseParams();
        const response = await API.getSettings({ collection });
        const stored = new Set(response.data?.filters?.readingLists || []);
        if (ticked.some((pk) => !stored.has(pk))) await this.loadSettings();
      } catch (error) {
        console.error(error);
      }
    },
    async refreshBrowserPage() {
      /*
       * Refetch the shown page in place, without the loading placeholder
       * ``loadBrowserPage`` swaps in: rows keep their keys, so an open menu
       * and the scroll position survive. Skipped while a full load is in
       * flight; a later full load aborts this one through the shared key.
       */
      if (!this.isAuthorized || !this.browserPageLoaded) {
        return;
      }
      await this._fetchBrowserPage(getTimestamp(), { inPlace: true });
    },
    async _fetchBrowserPage(mtime, { inPlace = false } = {}) {
      /*
       * The one page fetch. Single-flight: a newer fetch aborts this one
       * so a late-arriving response can't ``$patch`` stale state over the
       * current route's data. In place, the breadcrumbs are left alone,
       * as they fire the settings watchers. Resolves to "loaded",
       * "aborted" or "failed".
       */
      const signal = useAbortable("browser:loadBrowserPage");
      this.pageFetches += 1;
      try {
        const response = await API.getBrowserPage(
          liveBrowseParams(),
          this._pageRequestSettings(),
          mtime,
          { signal },
        );
        const { breadcrumbs, ...page } = response.data;
        this.$patch((state) => {
          if (!inPlace) {
            state.settings.breadcrumbs = Object.freeze(breadcrumbs);
          }
          state.page = Object.freeze(page);
          if (
            (state.settings.orderBy === "search_score" && !page.fts) ||
            (state.settings.orderBy === "child_count" &&
              page.modelCollection === "comics")
          ) {
            state.settings.orderBy = "sort_name";
          }
          expireDynamicChoices(state);
          state.browserPageLoaded = true;
        });
        return "loaded";
      } catch (error) {
        if (isAbortError(error)) return "aborted";
        this.handlePageError(error);
        return "failed";
      } finally {
        this.pageFetches -= 1;
      }
    },
    async loadBrowserPage(mtime, shouldUpdateSettings = false) {
      // Get objects for the current route and settings.
      if (!this.isAuthorized) {
        return;
      }
      const route = router.currentRoute.value;
      if (!mtime) {
        mtime = route.query.ts;
        if (!mtime) {
          mtime = this.page.mtime;
        }
      }
      if (this.browserPageLoaded) {
        this.browserPageLoaded = false;
      } else {
        return this.loadSettings();
      }
      const outcome = await this._fetchBrowserPage(mtime);
      if (outcome !== "aborted" && shouldUpdateSettings) {
        API.updateSettings(this.settings);
      }
    },
    async loadAvailableFilterChoices() {
      const signal = useAbortable("browser:loadAvailableFilterChoices");
      try {
        const response = await API.getAvailableFilterChoices(
          liveBrowseParams(),
          this.filterOnlySettings,
          this.page.mtime,
          { signal },
        );
        this.$patch((state) => {
          state.choices.dynamic = response.data;
          state.choicesStale = false;
        });
        return true;
      } catch (error) {
        if (isAbortError(error)) return;
        console.error(error);
      }
    },
    async loadFilterChoices(fieldName) {
      /*
       * Per-field key so different filter menus opening in parallel
       * don't abort each other.
       */
      const signal = useAbortable(`browser:loadFilterChoices:${fieldName}`);
      try {
        const response = await API.getFilterChoices(
          { ...liveBrowseParams(), fieldName },
          this.filterOnlySettings,
          this.page.mtime,
          { signal },
        );
        // A page load with the menu closed emptied them meanwhile.
        if (!this.choices.dynamic) return;
        this.choices.dynamic[fieldName] = Object.freeze(response.data.choices);
        return true;
      } catch (error) {
        if (isAbortError(error)) return;
        console.error(error);
      }
    },
    /*
     * Refresh gate for ``library.changed`` (and groups/users) events.
     * The notification only says *something* changed, so probe the scoped
     * ``/head`` for the current route — same querysets as the page — and
     * reload only when its ``mtime`` (in-view content changed) or ``count``
     * (filtered membership changed: a comic entered or left the active filter)
     * differs from the page we last fetched. Skips a reload for views the
     * change didn't touch instead of reloading on every broadcast.
     */
    _isPageLoadPending() {
      /*
       * A page fetch is in flight or a tick is waiting for its own. Not
       * ``browserPageLoaded``: a load that failed leaves it false with
       * nothing in flight, and the next library change is what recovers.
       */
      return this.pageFetches > 0 || this.filterReloadTimeout !== undefined;
    },
    async loadMtimes() {
      if (this._isPageLoadPending()) {
        /*
         * The pending load fetches fresh data anyway, and a full load
         * started now would abort a tick's fetch, show the placeholder
         * under the open menu, and never save the tick's settings.
         */
        return true;
      }
      const params = liveBrowseParams();
      /*
       * Dedup so concurrent callers (websocket fan-out across the
       * browser + reader stores, rapid notifications) share one
       * request instead of stampeding.
       */
      const dedupKey = `browser:loadMtimes:${params.collection}:${params.pks}`;
      try {
        const response = await dedupedFetch(dedupKey, () =>
          API.getBrowserHead(params, this.settings),
        );
        const head = response?.data;
        const isChanged =
          head?.mtime !== this.page.mtime || head?.count !== this.page.count;
        // A tick may have started while the head request was out.
        if (isChanged && !this._isPageLoadPending()) {
          this.$patch(expireDynamicChoices);
          this.loadBrowserPage(head?.mtime);
        }
        return true;
      } catch (error) {
        console.error(error);
      }
    },
    routeWithSettings(settings, route) {
      if (!route) {
        return;
      }
      this._validateAndSaveSettings(settings);
      // Claim the page so the route watcher reloads with these settings
      // instead of re-fetching the stored ones over them.
      this.browserPageLoaded = true;
      // ignore redirect
      void router.push(toBrowseRoute(route)).catch(console.error);
    },
    /*
     * SAVED SETTINGS
     */
    async loadSavedSettingsList() {
      if (!this.isAuthorized) {
        return;
      }
      try {
        const response = await API.getSavedSettingsList();
        this.savedSettingsList = Object.freeze(
          response.data.savedSettings || [],
        );
      } catch (error) {
        console.error(error);
      }
    },
    async saveCurrentSettings(name) {
      if (!this.isAuthorized) {
        return;
      }
      try {
        await API.saveSettings(name);
        this.loadSavedSettingsList();
      } catch (error) {
        console.error(error);
      }
    },
    async setSavedSettingsOpdsStart(pk, value) {
      if (!this.isAuthorized) {
        return;
      }
      try {
        await API.setSavedSettingsOpdsStart(pk, value);
      } catch (error) {
        console.error(error);
      }
      // Reload even after a failure, so the list shows the server's state.
      this.loadSavedSettingsList();
    },
    async deleteSavedSettings(pk) {
      if (!this.isAuthorized) {
        return;
      }
      try {
        await API.deleteSavedSettings(pk);
      } catch (error) {
        console.error(error);
      }
      // Reload even after a failure: a 404 means another tab already
      // deleted it, and the stale entry should drop out of the list.
      this.loadSavedSettingsList();
    },
    async loadSavedSettings(pk) {
      if (!this.isAuthorized) {
        return;
      }
      try {
        const response = await API.loadSavedSettings(pk);
        const { settings, filterWarnings } = response.data;
        if (settings) {
          // A view with another search or top collection may need a new route.
          await this.setSettings(settings);
        }
        if (filterWarnings && filterWarnings.length > 0) {
          this.savedSettingsSnackbar = filterWarnings;
        }
      } catch (error) {
        console.error(error);
      }
    },
    clearSavedSettingsSnackbar() {
      this.savedSettingsSnackbar = [];
    },
  },
});
