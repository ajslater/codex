<template>
  <v-window
    show-arrows
    continuous
    :model-value="windowIndex"
    :reverse="isReadInReverse"
    :touch="swipeHandlers"
  >
    <template #prev>
      <PageChangeLink direction="prev" />
    </template>
    <template #next>
      <PageChangeLink direction="next" />
    </template>
    <v-window-item
      v-for="page of pages"
      :key="`c/${book.pk}/${page}`"
      class="windowItem"
      disabled
      :eager="page >= storePage - 1 && page <= storePage + eagerForeBound"
      :model-value="page"
      :transition="transition"
      :reverse-transition="transition"
    >
      <HorizontalPages :book="book" :page="page" />
    </v-window-item>
  </v-window>
</template>

<script>
import { mapActions, mapState } from "pinia";

import HorizontalPages from "@/components/reader/pager/horizontal-pages.vue";
import PageChangeLink from "@/components/reader/pager/page-change-link.vue";
import { usePinchZoomed } from "@/components/reader/use-pinch-zoomed";
import { useReaderStore } from "@/stores/reader";
import { range } from "@/util";

const WINDOW_BACK_BOUND = 48;
const WINDOW_FORE_BOUND = 48;

export default {
  name: "PagerHorizontal",
  components: {
    HorizontalPages,
    PageChangeLink,
  },
  props: {
    book: { type: Object, required: true },
  },
  setup() {
    return { isPinchZoomed: usePinchZoomed() };
  },
  data() {
    return {
      activePage: 0,
      pages: [],
    };
  },
  computed: {
    ...mapState(useReaderStore, {
      prevBook: (state) => state.routes.books?.prev,
      storePage: (state) => state.page,
      storePk: (state) => state.books.current.pk,
      transition: (state) => state.globalSettings.pageTransition,
    }),
    bookSettings() {
      return this.getBookSettings(this.book);
    },
    twoPages() {
      return this.bookSettings?.twoPages ?? false;
    },
    isReadInReverse() {
      return this.bookSettings?.isReadInReverse;
    },
    eagerForeBound() {
      /*
       * Single-page mode: only the next page needs to be eager
       * so the user sees no flash on advance. Two-page mode:
       * the next spread is two pages forward, so keep ``+2``
       * eager to preload the start of the next spread.
       *
       * The previous unconditional ``+2`` kept four pages
       * mounted in single-page mode (prev, current, next,
       * next+1) — saves ~100KB of decoded image memory per
       * cached extra page on typical comic art.
       */
      return this.twoPages ? 2 : 1;
    },
    windowIndex() {
      const val = this.activePage - this.pages[0];
      return Math.min(Math.max(0, val), this.book?.maxPage || 0);
    },
    swipeHandlers() {
      /*
       * Override v-window's built-in touch nav so swipes route
       * through the comic page URL like the keyboard arrows do.
       * The default handlers call v-window's internal prev/next,
       * which are no-ops here because all items are ``disabled``.
       * Matching ArrowRight → ``next`` and ArrowLeft → ``prev``
       * lets ``routeToDirection`` normalize for RTL the same way.
       *
       * The touch directive follows a single finger, so a pinch or a pan of
       * a pinch-zoomed page can look like a swipe to it.
       */
      let hasTwoFingers = false;
      const turn = (direction) => {
        if (!hasTwoFingers && !this.isPinchZoomed) {
          this.routeToDirection(direction);
        }
      };
      return {
        start: ({ originalEvent }) => {
          // As v-window's own start handler, which this one replaces.
          originalEvent.stopPropagation();
          hasTwoFingers = originalEvent.touches.length > 1;
        },
        move: ({ originalEvent }) => {
          hasTwoFingers ||= originalEvent.touches.length > 1;
        },
        left: () => turn("next"),
        right: () => turn("prev"),
      };
    },
  },
  watch: {
    twoPages() {
      this.setActivePage(this.storePage, true);
    },
    storePage(to) {
      if (this.book.pk !== this.storePk) {
        return;
      }

      this.activePage = to;
      const backLimit = this.pages.at(0);
      const foreLimit = this.pages.at(-1);
      if (to < backLimit || to > foreLimit) {
        this.setPages();
      }
    },
  },
  created() {
    if (this.book.pk === this.storePk) {
      // Active Book
      this.activePage = Number(this.$route.query.page) || 0;
    } else if (this.book.pk === this.prevBook.pk) {
      // Prev Book
      this.activePage = this.book?.maxPage || 0;
    } else {
      // Must be next book
      this.activePage = 0;
    }
    this.setPages();
  },
  methods: {
    ...mapActions(useReaderStore, [
      "getBookSettings",
      "routeToDirection",
      "setActivePage",
    ]),
    setPages() {
      const backPages = Math.max(this.activePage - WINDOW_BACK_BOUND, 0);
      const forePages = Math.min(
        this.activePage + WINDOW_FORE_BOUND,
        this.book.maxPage,
      );
      this.pages = range(backPages, forePages + 1);
    },
  },
};
</script>

/* Inherits v-window styles from books-window */
<style scoped lang="scss">
.windowItem {
  /* prevents inline images from padding and producing scroll bars */
  font-size: 0;
}
</style>
