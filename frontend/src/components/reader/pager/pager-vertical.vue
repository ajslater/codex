<template>
  <ScaleForScroll
    :vertical-page="storePage"
    @zoom-start="onZoomStart"
    @zoom-end="onZoomEnd"
  >
    <v-virtual-scroll
      id="verticalScroll"
      :key="isReadInReverse"
      ref="verticalScroll"
      v-scroll:#verticalScroll="onScroll"
      :items="items"
      :height="innerHeight"
      :width="innerWidth"
    >
      <template #default="{ item }">
        <BookPage :book="book" :page="item" class="verticalPage" />
        <div class="pageTrackerRail">
          <div
            v-intersect.quiet="intersectOptions"
            class="pageTracker"
            :class="{ pageTrackerToolbars: showToolbars }"
            :data-page="item"
          />
        </div>
      </template>
    </v-virtual-scroll>
  </ScaleForScroll>
</template>

<script>
import { mapActions, mapState } from "pinia";
import { useThrottleFn, useWindowSize } from "@vueuse/core";

import BookPage from "@/components/reader/pager/page/page.vue";
import ScaleForScroll from "@/components/reader/pager/scale-for-scroll.vue";
import { useReaderStore } from "@/stores/reader";
import { range } from "@/util";

const TIMEOUT = 250;
/*
 * Scroll events fire on every pixel of movement (100+Hz on a
 * trackpad). The handler reads ``scrollTop`` — a layout-flushing
 * property — and dispatches book-change flags that the user
 * perceives at frame granularity, so throttling to ~10Hz drops
 * 90% of the work without any visible lag.
 */
const SCROLL_THROTTLE_MS = 100;
// The part of a page's tracker that is in the window once it is being read.
const TRACKED_RATIO = 0.75;

function isTracked(tracker) {
  const { top, bottom, height } = tracker.getBoundingClientRect();
  const shown = Math.min(bottom, window.innerHeight) - Math.max(top, 0);
  return shown >= height * TRACKED_RATIO;
}

export default {
  name: "PagerVertical",
  components: {
    BookPage,
    ScaleForScroll,
  },
  props: {
    book: { type: Object, required: true },
  },
  setup() {
    const { width, height } = useWindowSize();
    return { innerWidth: width, innerHeight: height };
  },
  data() {
    return {
      intersectorOn: false,
      programmaticScroll: false,
      intersectOptions: {
        handler: this.onIntersect,
        options: { threshold: [TRACKED_RATIO] },
      },
    };
  },
  computed: {
    ...mapState(useReaderStore, {
      storePage: (state) => state.page,
      showToolbars: (state) => state.showToolbars,
    }),
    ...mapState(useReaderStore, ["reactWithScroll"]),
    bookSettings() {
      return this.getBookSettings(this.book);
    },
    isReadInReverse() {
      return this.bookSettings.isReadInReverse;
    },
    items() {
      const len = this.book?.maxPage ? this.book.maxPage + 1 : 0;
      const pages = range(0, len);
      if (this.isReadInReverse) {
        pages.reverse();
      }
      return pages;
    },
  },
  watch: {
    storePage(to) {
      if (this.reactWithScroll) {
        this.scrollToPage(to);
      }
    },
  },
  created() {
    /*
     * Build the throttled scroll handler once per instance.
     * The first call within each ``SCROLL_THROTTLE_MS`` window
     * runs immediately; the rest are coalesced into one trailing
     * call at the end of the window. That keeps book-change
     * boundary detection responsive while dropping the bulk of
     * the per-pixel events.
     *
     * ``trailing`` is passed explicitly rather than left to the
     * default, which VueUse flipped from false to true in v15.
     * The trailing call is what this handler actually needs: a
     * fling that ends mid-window would otherwise never read the
     * final ``scrollTop``, so the boundary check missed the very
     * scroll that reached the end of the book.
     */
    this._throttledScrollImpl = useThrottleFn(
      this._scrollImpl,
      SCROLL_THROTTLE_MS,
      true,
    );
  },
  mounted() {
    setTimeout(() => {
      this.scrollToPage(this.storePage);
    }, TIMEOUT);
  },
  methods: {
    ...mapActions(useReaderStore, [
      "getBookSettings",
      "setActivePage",
      "setBookChangeFlag",
    ]),
    onIntersect(isIntersecting, entries) {
      if (isIntersecting && this.intersectorOn) {
        const entry = entries[0];
        const page = +entry.target.dataset.page;
        this.setActivePage(page, false);
      }
    },
    catchUpPage(el) {
      // A pinch around another page than the current one can leave that page on
      // screen. Its tracker came into view while the trackers were off.
      const pages = [...el.querySelectorAll(".pageTracker")]
        .filter((tracker) => isTracked(tracker))
        .map((tracker) => +tracker.dataset.page);
      if (pages.length && !pages.includes(this.storePage)) {
        this.setActivePage(pages[0], false);
      }
    },
    onScroll() {
      if (!this._isZooming) this._throttledScrollImpl();
    },
    onZoomStart() {
      this._isZooming = true;
      // The pages move under the trackers, which is not reading on.
      this.intersectorOn = false;
      this.programmaticScroll = true;
    },
    onZoomEnd() {
      this._isZooming = false;
      this.programmaticScroll = false;
      this._wasZoomed = true;
    },
    _scrollImpl() {
      if (this.programmaticScroll) {
        return;
      }
      this.intersectorOn = true;
      const el = this.$refs.verticalScroll?.$el;
      if (!el) return;
      if (this._wasZoomed) {
        this._wasZoomed = false;
        this.catchUpPage(el);
      }
      const scrollTop = el.scrollTop;
      if (this.storePage === 0 && scrollTop === 0) {
        this.setBookChangeFlag("prev");
      } else if (this.storePage === this.book.maxPage) {
        const scrollTopMax = el.scrollTopMax || el.scrollHeight - el.clientTop;
        if (this.innerHeight + scrollTop + 1 >= scrollTopMax) {
          this.setBookChangeFlag("next");
        }
      }
    },
    scrollToPage(page) {
      this.intersectorOn = false;
      this.programmaticScroll = true;
      const vs = this.$refs.verticalScroll;
      if (vs) {
        /*
         * ``items`` runs backwards for bottom-to-top reading, so a page
         * number is not its own index there: page 0 is the last item.
         * Look the page up in ``items`` rather than repeating the
         * reversal, so this keeps following however that list is built.
         */
        vs.scrollToIndex(this.items.indexOf(page));
      } else {
        console.debug("Can't find verticalScroll component.");
      }
      /*
       * Drop the ``programmaticScroll`` flag the moment the
       * browser settles the scroll, not on a fixed 250ms timer.
       * The previous timeout dropped any user scroll that
       * arrived during the window, since ``onScroll`` returns
       * early when the flag is set. ``scrollend`` fires once
       * after the smooth-scroll completes (Safari iOS supports
       * since 16.4), so we land more responsive on fast machines
       * and still fall back to the timer for older browsers.
       */
      const reset = () => {
        this.programmaticScroll = false;
      };
      const el = vs?.$el;
      if (el && "onscrollend" in el) {
        el.addEventListener("scrollend", reset, { once: true });
      } else {
        setTimeout(reset, TIMEOUT);
      }
    },
  },
};
</script>
<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  #verticalScroll {
    // Set again here because this element scrolls, see books-window.vue.
    touch-action: var(--codex-reader-touch-action, auto);
  }

  .verticalPage {
    display: block;
  }

  // As wide as its page. Once the pages are zoomed on screen, also at least
  // the window's width times the zoom, see scale-for-scroll.vue.
  :deep(.v-virtual-scroll__item) {
    position: relative;
    width: max-content;
    min-width: calc(100% * var(--codex-reader-stage, 1));
  }

  $pageTrackerBaseHeight: calc(100vh - var(--codex-safe-bottom));

  .pageTrackerRail {
    position: absolute;
    top: 0;
    left: 0;
    z-index: 15;
    width: 100%;
  }

  // Stays in the window when a wide page is scrolled sideways, or no page
  // would show enough of its tracker to become the current one.
  .pageTracker {
    position: sticky;
    left: 0;
    width: 100vw;
    // viewport height - toolbars - mobile buffer.
    height: calc($pageTrackerBaseHeight * 0.95);
  }

  .pageTrackerToolbars {
    height: calc(
      ($pageTrackerBaseHeight - var(--codex-safe-top) - 154px - 32px) * 0.95
    ) !important;
  }
}
</style>
