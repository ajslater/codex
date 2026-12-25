<template>
  <div id="browserTable">
    <table class="browserTableTable">
      <thead>
        <tr>
          <th class="browserTableCheckboxCell">
            <v-checkbox-btn
              density="compact"
              :model-value="isAllSelected"
              :indeterminate="isPartiallySelected"
              :aria-label="
                isAllSelected ? 'deselect all on page' : 'select all on page'
              "
              @click.stop.prevent="onHeaderCheckboxToggle"
            />
          </th>
          <th
            v-for="col in visibleColumns"
            :key="col"
            :class="cellClasses(col, true)"
            :title="headerTooltip(col)"
            @click="onHeaderClick(col, $event)"
          >
            <span>{{ labelFor(col) }}</span>
            <v-icon v-if="isSortedBy(col)" size="14">
              {{ orderReverse ? mdiArrowDown : mdiArrowUp }}
            </v-icon>
            <template v-else-if="extraIndexFor(col) !== -1">
              <v-icon size="14">
                {{ extraReverseFor(col) ? mdiArrowDown : mdiArrowUp }}
              </v-icon>
              <sup class="browserTableSortPriority">{{
                extraIndexFor(col) + 2
              }}</sup>
            </template>
          </th>
        </tr>
      </thead>
      <tbody>
        <template v-for="row in displayRows" :key="rowKey(row)">
          <tr
            v-if="row.missingRun"
            class="missingRow missingRunRow"
            @click="expandRun(row.key)"
          >
            <td class="browserTableCheckboxCell" />
            <td :colspan="visibleColumns.length">
              {{ row.count }} more missing · Show them
            </td>
          </tr>
          <tr v-else-if="row.missing" class="missingRow">
            <td class="browserTableCheckboxCell" />
            <td :colspan="visibleColumns.length">
              {{ missingLabel(row) }}
            </td>
          </tr>
          <tr
            v-else
            class="browserTableRow"
            :class="{ selected: isSelected(row) }"
            @click="onRowClick(row, $event)"
          >
            <td class="browserTableCheckboxCell" @click.stop>
              <v-checkbox-btn
                density="compact"
                :model-value="isSelected(row)"
                :aria-label="`select ${row.name || 'item'}`"
                @click.stop.prevent="
                  selectItemAt(row, { shift: $event.shiftKey })
                "
              />
            </td>
            <td
              v-for="col in visibleColumns"
              :key="col"
              :class="cellClasses(col, false)"
            >
              <BrowserTableCell
                :column="col"
                :row="row"
                :cover-size="coverSize"
                :cover-collection="coverCollectionFor(row)"
              />
            </td>
          </tr>
        </template>
      </tbody>
    </table>
    <BrowserEmptyState v-if="rows.length === 0" />
  </div>
</template>

<script>
import { mdiArrowDown, mdiArrowUp } from "@mdi/js";
import { mapActions, mapState } from "pinia";

import BROWSER_CHOICES from "@/choices/browser-choices.json";
import BrowserEmptyState from "@/components/browser/empty.vue";
import { interleaveMissing } from "@/components/browser/missing/interleave";
import BrowserTableCell from "@/components/browser/table/browser-table-cell.vue";
import BROWSER_TABLE_COLUMNS from "@/choices/browser-table-columns.json";
import { routeForCollection } from "@/route";
import { useBrowserStore } from "@/stores/browser";
import { useBrowserSelectManyStore } from "@/stores/browser-select-many";
import { useReadingListsStore } from "@/stores/reading-lists";

/*
 * Sort keys that work as the primary sort but not as an extra
 * (multi-sort tail). Mirrored from the backend's
 * ``BROWSER_EXTRA_SORT_UNSUPPORTED_KEYS``. When a column's sort_key
 * is in here we grey out its label and ignore shift-clicks.
 */
const _EXTRA_UNSUPPORTED_SORT_KEYS = new Set(
  BROWSER_CHOICES.EXTRA_SORT_UNSUPPORTED_KEYS ?? [],
);

export default {
  name: "BrowserTable",
  components: {
    BrowserEmptyState,
    BrowserTableCell,
  },
  data() {
    return {
      mdiArrowDown,
      mdiArrowUp,
      // The long runs of missing issues the viewer opened, by first pk.
      expandedRuns: new Set(),
    };
  },
  computed: {
    ...mapState(useBrowserStore, {
      orderBy: (state) => state.settings.orderBy,
      orderReverse: (state) => state.settings.orderReverse,
      orderExtraKeys: (state) => state.settings.orderExtraKeys ?? [],
      coverSize: (state) => state.settings.tableCoverSize,
      pageData: (state) => state.page,
    }),
    ...mapState(useBrowserSelectManyStore, {
      selectManyActive: (state) => state.active,
      isSelected: (state) => state.isSelected,
      selectedCount: (state) => state.selectedItems.size,
    }),
    ...mapState(useReadingListsStore, ["membershipVersion"]),
    rows() {
      /*
       * Backend emits ``rows`` for table mode, ``collections``/``books`` for
       * cover mode. Be tolerant: mid-toggle the store may briefly hold
       * a cover-shaped page, so fall back to the concatenated list.
       */
      const page = this.pageData;
      if (Array.isArray(page?.rows)) return page.rows;
      const collections = page?.collections ?? [];
      const books = page?.books ?? [];
      return [...collections, ...books];
    },
    displayRows() {
      // A reading list's missing issues, greyed, at their places.
      return interleaveMissing(this.rows, this.pageData?.missingEntries, {
        reverse: Boolean(this.orderReverse),
        expanded: this.expandedRuns,
      });
    },
    visibleColumns() {
      return useBrowserStore()._resolveTableColumns();
    },
    selectedOnPageCount() {
      /*
       * How many of the currently-visible rows are in the selection.
       * Header checkbox state reflects this — never the global count.
       */
      let count = 0;
      for (const row of this.rows) {
        if (this.isSelected(row)) count += 1;
      }
      return count;
    },
    isAllSelected() {
      return (
        this.rows.length > 0 && this.selectedOnPageCount === this.rows.length
      );
    },
    isPartiallySelected() {
      const c = this.selectedOnPageCount;
      return c > 0 && c < this.rows.length;
    },
  },
  watch: {
    membershipVersion() {
      /*
       * The Reading Lists column names the lists the server works out
       * through series and the other collections a list holds whole, so
       * a membership change anywhere (a cell, a card, the selection
       * toolbar, the metadata dialog) refetches the page rather than
       * patching rows. In place, so an open list menu stays open.
       */
      if (this.visibleColumns.includes("reading_lists")) {
        this.refreshBrowserPage();
      }
    },
  },
  methods: {
    ...mapActions(useBrowserStore, ["refreshBrowserPage", "setSettings"]),
    ...mapActions(useBrowserSelectManyStore, [
      "selectItemAt",
      "selectAll",
      "clearSelection",
    ]),
    columnEntry(column) {
      /*
       * The registry JSON is a frozen build artifact with a fixed key
       * set. The eslint rule can't see that, so the access is gated
       * behind ``Object.hasOwn`` and the bracket index is acknowledged
       * with the inline disable.
       */
      if (!Object.hasOwn(BROWSER_TABLE_COLUMNS, column)) return undefined;

      return BROWSER_TABLE_COLUMNS[column];
    },
    labelFor(column) {
      return this.columnEntry(column)?.label ?? column;
    },
    sortKeyFor(column) {
      return this.columnEntry(column)?.sort_key ?? null;
    },
    isSortable(column) {
      return Boolean(this.sortKeyFor(column));
    },
    isExtraSortable(column) {
      /*
       * Whether this column can be added to the multi-sort chain.
       * A handful of sort_keys (story_arc_number, search_score) only
       * resolve in narrow contexts the per-extra annotation pipeline
       * can't reproduce — they sort fine as the primary but the
       * extras tail can't safely express them.
       */
      const key = this.sortKeyFor(column);
      if (!key) return false;
      return !_EXTRA_UNSUPPORTED_SORT_KEYS.has(key);
    },
    isSortedBy(column) {
      const key = this.sortKeyFor(column);
      return key !== null && key === this.orderBy;
    },
    extraIndexFor(column) {
      /*
       * Multi-column sort experiment: if this column's sort_key is
       * in ``orderExtraKeys``, return its position (0-based). The
       * priority badge displayed next to the arrow is ``index + 2``
       * so the user reads "1, 2, 3, ..." with the primary as 1.
       */
      const key = this.sortKeyFor(column);
      if (!key) return -1;
      return this.orderExtraKeys.findIndex((entry) => entry.key === key);
    },
    extraReverseFor(column) {
      const key = this.sortKeyFor(column);
      const entry = this.orderExtraKeys.find((e) => e.key === key);
      return Boolean(entry?.reverse);
    },
    headerTooltip(column) {
      /*
       * Native browser tooltip — the lowest-friction way to surface
       * the shift-click hint without adding visible chrome. Returns
       * an empty string for non-sortable columns so they stay
       * unannotated. Multi-sort-incompatible columns get a
       * different message explaining why the gesture is refused.
       */
      if (!this.isSortable(column)) return "";
      if (!this.isExtraSortable(column)) {
        return "Click to sort. Can't be used as a secondary sort.";
      }
      return "Click to sort. Shift+click to chain a secondary sort.";
    },
    onHeaderClick(column, event) {
      const sortKey = this.sortKeyFor(column);
      if (!sortKey) return;
      /*
       * Shift-click adds / cycles a secondary sort. The cycle is
       * asc → desc → off (matches Excel / Sheets). Plain click
       * replaces the primary sort and clears any extras.
       *
       * Shift-clicking the current primary degrades to a plain
       * direction toggle — there's no "demote primary to extra"
       * gesture in this experiment; the user picks the primary
       * with a plain click on a different header.
       *
       * A few sort keys (``story_arc_number``, ``search_score``)
       * can't be used as extras because their per-row value needs
       * context the extras pipeline doesn't provide. Shift-clicks
       * on those columns are silently refused; plain clicks still
       * work to make them the primary.
       */
      const isShift = event && event.shiftKey;
      if (isShift && !this.isExtraSortable(column)) {
        return;
      }
      if (!isShift || this.orderBy === sortKey) {
        if (this.orderBy === sortKey) {
          this.setSettings({ orderReverse: !this.orderReverse });
        } else {
          this.setSettings({
            orderBy: sortKey,
            orderReverse: false,
            orderExtraKeys: [],
          });
        }
        return;
      }
      /*
       * Build the new extras list functionally to keep eslint's
       * object-injection rule happy; bracket-indexing into the
       * array by a numeric ``findIndex`` result trips the heuristic
       * even though the access is safe.
       */
      const previous = this.orderExtraKeys;
      const existing = previous.find((e) => e.key === sortKey);
      let extras;
      if (!existing) {
        extras = [...previous, { key: sortKey, reverse: false }];
      } else if (!existing.reverse) {
        extras = previous.map((e) =>
          e.key === sortKey ? { key: sortKey, reverse: true } : e,
        );
      } else {
        extras = previous.filter((e) => e.key !== sortKey);
      }
      this.setSettings({ orderExtraKeys: extras });
    },
    expandRun(key) {
      this.expandedRuns = new Set([...this.expandedRuns, key]);
    },
    missingLabel(row) {
      const issue = row.issue ? ` #${row.issue}` : "";
      const year = row.year ? ` (${row.year})` : "";
      const type = row.entryType ? ` · ${row.entryType}` : "";
      return `${row.position + 1}. Missing: ${row.seriesName || "Unknown series"}${issue}${year}${type}`;
    },
    rowKey(row) {
      if (row.missingRun) return `missingRun${row.key}`;
      if (row.missing) return `missing${row.pk}`;
      /*
       * ``rowKey`` matches the BrowserCard's ``${item.collection}${item.ids}``
       * shape so vue's diff is stable across re-renders.
       */
      if (row.collection !== undefined)
        return `${row.collection}${row.ids ?? ""}`;
      return `comics${row.pk}`;
    },
    coverCollectionFor(row) {
      return row.collection ?? "comics";
    },
    onRowClick(row, event) {
      /*
       * Comic rows -> reader; collection row -> drill in. Mirrors the
       * navigation contract of <BrowserCard> so the table behaves as
       * an alternate presentation, not an alternate router. When
       * select-many is active, plain row clicks toggle the selection
       * instead of navigating — and shift-click extends a range from
       * the last anchor, matching the cover view.
       */
      if (this.selectManyActive) {
        this.selectItemAt(row, { shift: Boolean(event?.shiftKey) });
        return;
      }
      const rowCollection = row.collection ?? "comics";
      const pks = row.ids ?? [row.pk];
      if (rowCollection === "comics") {
        this.$router.push({ name: "reader", params: { pk: pks[0] } });
        return;
      }
      const { collection, parentIds } = routeForCollection({
        collection: rowCollection,
        pks: pks.join(","),
      });
      this.$router.push({
        name: "browser",
        params: parentIds.length
          ? { collection, parentIds: parentIds.join(",") }
          : { collection },
      });
    },
    cellClasses(column, isHeader) {
      /*
       * The cover column shrinks to its content; sortable headers
       * get a hover affordance and active sort gets a primary tint.
       */
      const classes = {
        browserTableCoverColumn: column === "cover",
      };
      if (isHeader) {
        classes.sortable = this.isSortable(column);
        /*
         * ``sorted`` colors the header label primary. Apply it for
         * the primary AND any extra-sort columns so the user can
         * visually scan the sort group as a unit.
         */
        classes.sorted =
          this.isSortedBy(column) || this.extraIndexFor(column) !== -1;
        /*
         * Multi-sort-incompatible sortable columns get a muted
         * label when they aren't the current primary. Visual hint
         * that shift-click won't add them to the chain.
         */
        classes.extraIncompatible =
          this.isSortable(column) &&
          !this.isExtraSortable(column) &&
          !this.isSortedBy(column);
      }
      return classes;
    },
    onHeaderCheckboxToggle() {
      /*
       * Toggle between "everything on the page selected" and "nothing
       * selected". The store's selectAll reads from page.rows when
       * we're in table mode (extension landed alongside this).
       */
      if (this.isAllSelected) {
        this.clearSelection();
      } else {
        this.selectAll();
      }
    },
  },
};
</script>

<style scoped lang="scss">
/*
 * #browserTable is the scroll container. It's a flex child of
 * #browsePane (flex-direction:column, padding-top reserves the
 * toolbar space). flex:1 + min-height:0 gives it a constrained
 * height inside the flex parent; overflow-y:auto makes it the
 * scroller. Sticky thead binds to this scroller, not to any
 * Vuetify-managed wrapper — that's the reason this is a plain
 * <table> instead of <v-table fixed-header>: v-table puts
 * overflow on its own internal wrapper which makes the sticky
 * behavior unreliable when the page already has its own scroll
 * pane.
 */

/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  #browserTable {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
  }

  .browserTableTable {
    width: 100%;
    border-collapse: collapse;
    background-color: rgb(var(--v-theme-surface));
  }

  .browserTableTable thead th {
    position: sticky;
    top: 0;
    z-index: 1;
    background-color: rgb(var(--v-theme-surface));
    padding: 6px 12px;
    text-align: left;
    font-weight: 600;
    font-size: 0.85em;
    color: rgb(var(--v-theme-text-secondary));
    white-space: nowrap;
    user-select: none;
    border-bottom: 1px solid
      rgba(var(--v-border-color), var(--v-border-opacity));
  }

  .browserTableTable thead th.sortable {
    cursor: pointer;
  }

  .browserTableTable thead th.sortable:hover {
    color: rgb(var(--v-theme-primary));
  }

  .browserTableTable thead th.sorted {
    color: rgb(var(--v-theme-primary));
  }

  /*
   * Multi-sort-incompatible columns: a small fraction of sort_keys
   * (story_arc_number, search_score) work as the primary but can't
   * be added to the multi-sort tail. Mute the label so the user
   * sees the column is special. The plain-click affordance still
   * works (clicking sets it as primary, which removes the muted
   * class via ``classes.sorted`` taking precedence).
   */
  .browserTableTable thead th.extraIncompatible :first-child {
    opacity: 0.6;
  }

  /*
   * Multi-column sort experiment. Headers participating in the
   * extra-sort tail get a small superscript priority number (2, 3,
   * ...) next to their direction arrow so the user can see at a
   * glance how the columns rank. The primary stays unbadged — its
   * implicit priority is 1 and the bolded color already calls it
   * out. Tiny font + half opacity keeps the badge from competing
   * with the column label.
   */
  .browserTableTable thead th .browserTableSortPriority {
    margin-left: 2px;
    font-size: 0.7em;
    line-height: 1;
    opacity: 0.7;
  }

  .browserTableTable td {
    padding: 6px 12px;
    border-bottom: 1px solid
      rgba(var(--v-border-color), var(--v-border-opacity));
  }

  /*
   * Sticky leading columns. The checkbox stays pinned to the left edge
   * during horizontal scroll; the cover column pins immediately after
   * it. ``$checkbox-width`` matches ``width`` below so the cover's
   * ``left`` aligns visually with the column boundary. Sticky cells
   * need an explicit background-color so content under them isn't
   * visible while scrolled. thead cells get a higher z-index to keep
   * them above scrolled tbody content at both axes.
   */
  $checkbox-padding: max(8px, var(--codex-safe-left));
  $checkbox-width: calc(28px + #{$checkbox-padding});

  .browserTableCheckboxCell {
    position: sticky;
    left: 0;
    z-index: 1;
    background-color: rgb(var(--v-theme-surface));
    width: $checkbox-width;
    padding: 0 0 0 $checkbox-padding !important;
    text-align: center;
  }

  .browserTableCheckboxCell :deep(.v-selection-control) {
    min-height: auto;
  }

  /*
   * The cover column shrinks to fit the cover thumbnail; ``width: 1%``
   * with ``white-space: nowrap`` is the standard idiom for "as narrow
   * as content allows" inside a ``width: 100%`` table.
   */
  .browserTableCoverColumn {
    position: sticky;
    left: $checkbox-width;
    z-index: 1;
    background-color: rgb(var(--v-theme-surface));
    width: 1%;
    white-space: nowrap;
    padding-right: 4px !important;
  }

  thead .browserTableCheckboxCell,
  thead .browserTableCoverColumn {
    z-index: 2;
  }

  .browserTableRow.selected .browserTableCheckboxCell,
  .browserTableRow.selected .browserTableCoverColumn {
    background-color: rgb(var(--v-theme-surface-light));
  }

  .missingRow td {
    color: rgb(var(--v-theme-text-disabled));
    font-style: italic;
  }

  .missingRunRow {
    cursor: pointer;
  }

  .browserTableRow {
    cursor: pointer;
  }

  .browserTableRow:hover {
    background-color: rgba(var(--v-theme-on-surface), 0.04);
  }

  .browserTableRow.selected {
    background-color: rgba(var(--v-theme-primary), 0.08);
  }

  .browserTableRow.selected:hover {
    background-color: rgba(var(--v-theme-primary), 0.12);
  }
}
</style>
