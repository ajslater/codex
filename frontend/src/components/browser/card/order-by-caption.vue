<template>
  <!-- eslint-disable vue/no-v-html, sonarjs/no-vue-bypass-sanitization -->
  <div
    v-if="orderValue"
    class="orderCaption text-body-small"
    v-html="orderValue"
  />
  <!--eslint-enable-->
</template>
<script>
import { mapState } from "pinia";
import prettyBytes from "pretty-bytes";

import { formatCalendarDate, getDateTime, NUMBER_FORMAT } from "@/datetime";
import { useBrowserStore } from "@/stores/browser";
import { leadingInteger } from "@/util";

const STAR_SORT_BY = new Set(["community_rating"]);
const DATE_SORT_BY = new Set(["date"]);
const TIME_SORT_BY = new Set([
  "created_at",
  "last_read_at",
  "metadata_mtime",
  "updated_at",
]);

// Collections have no value of their own for these.
const COMICS_ONLY_SORT_BY = new Set([
  "filename",
  "reprints",
  "story_arc_number",
]);
const HIDE_ORDER_BYS = new Set([null, "sort_name", undefined]);
const HIDE_ORDER_VALUES = new Set([null, undefined]);

export default {
  name: "OrderByCaption",
  props: {
    item: {
      type: Object,
      required: true,
    },
  },
  computed: {
    ...mapState(useBrowserStore, {
      orderBy: (state) => state.settings.orderBy,
      twentyFourHourTime: (state) => state.settings.twentyFourHourTime,
      topCollection: (state) => state.settings.topCollection,
    }),
    orderValue() {
      /*
       * Hot path: this computed runs once per card per render
       * (typically 100 cards on a browser page) and the
       * overwhelmingly common case is ``orderBy`` = ``sort_name``
       * which produces an empty caption. Bail before allocating
       * a try/catch frame and walking the type-specific dispatch
       * in ``formatOrderValue``.
       */
      if (HIDE_ORDER_BYS.has(this.orderBy)) return "";
      const ov = this.item.orderValue;
      if (
        HIDE_ORDER_VALUES.has(ov) ||
        (COMICS_ONLY_SORT_BY.has(this.orderBy) &&
          this.item.collection !== "comics")
      ) {
        return "";
      }
      try {
        return this.formatOrderValue(ov);
      } catch (error) {
        // Often orderBy gets updated before orderValue gets returned.
        console.debug(error);
        return ov;
      }
    },
  },
  methods: {
    formatOrderValue(ov) {
      if (this.orderBy === "story_arc_number") {
        // A comic's place in the list, counting from 1.
        const place = leadingInteger(ov);
        return Number.isNaN(place) ? "" : String(place + 1);
      }
      if (DATE_SORT_BY.has(this.orderBy)) {
        return formatCalendarDate(ov);
      }
      if (this.orderBy === "search_score") {
        return this.format_search_score(ov);
      }
      if (TIME_SORT_BY.has(this.orderBy)) {
        // This is what needs v-html to work with the embedded break.
        return getDateTime(ov, this.twentyFourHourTime, true);
      }
      if (this.orderBy === "page_count") {
        return `${NUMBER_FORMAT.format(ov)} pages`;
      }
      if (this.orderBy === "size") {
        return prettyBytes(leadingInteger(ov));
      }
      if (STAR_SORT_BY.has(this.orderBy)) {
        return `★  ${this.formatStarRating(ov)}`;
      }
      if (this.orderBy === "reprints") {
        return this.formatReprints(ov);
      }
      return ov;
    },
    format_search_score(ov) {
      // Round Whoosh float into a two digit integer.
      ov = NUMBER_FORMAT.format(Math.round(Number(ov) * 10));
      if (Number.isNaN(ov)) {
        ov = "";
      }
      return ov;
    },
    /*
     * Critical-rating order_value is a DecimalField aggregate that
     * arrives as a string like "8.5000" or "9.00". Render with at most
     * two fractional digits and no trailing zeros so the caption shows
     * "8.5" / "9", not "8.5000" / "9.00".
     */
    formatStarRating(ov) {
      const n = Number(ov);
      return Number.isFinite(n) ? String(Number(n.toFixed(2))) : ov;
    },
    /*
     * The reprint series order_value is the JSON array the table cell
     * renders. Collection rows sort by a fallback the caption can't
     * show, so COMICS_ONLY_SORT_BY leaves them without one.
     */
    formatReprints(ov) {
      const labels = JSON.parse(ov);
      return Array.isArray(labels) ? labels.join(", ") : ov;
    },
  },
};
</script>

<style scoped lang="scss">
.orderCaption {
  color: rgb(var(--v-theme-text-disabled));
  text-align: center;
}
</style>
