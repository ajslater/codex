<template>
  <div
    v-drag-scroller.onlyX
    class="scaleForScroll"
    :style="style"
    @dblclick="onDoubleClick"
    @pointerdown="onPointerDown"
    @touchend.passive="onTouchEnd"
    @touchstart.passive="onTouchStart"
  >
    <slot />
  </div>
</template>

<script>
import { mapActions, mapState } from "pinia";

import { trackDoubleTaps } from "@/components/reader/pager/double-tap";
import {
  previewPinch,
  releasedScale,
  watchPinch,
} from "@/components/reader/pager/pinch-zoom";
import {
  findAnchor,
  findContent,
  holdAnchors,
  scrollToAnchor,
} from "@/components/reader/pager/zoom-anchor";
import {
  nextZoomStep,
  previousZoomStep,
} from "@/components/reader/pager/zoom-steps";
import { usePinchZoomed } from "@/components/reader/use-pinch-zoomed";
import { SCALE_DEFAULT, useReaderStore } from "@/stores/reader";

// The pager keeps the pages around the one on screen, in window items of
// their own.
const HIDDEN_PAGES = ".v-window-item:not(.v-window-item--active)";
const DOUBLE_TAP_SCALE = 2;

export default {
  name: "ScaleForScroll",
  props: {
    /*
     * The vertical reader's current page. Set, the pages scroll both ways in
     * the virtual scroller inside this element, and a zoom keeps this page
     * in view. Unset, they scroll sideways here and down in the document.
     */
    verticalPage: { type: Number, default: undefined },
  },
  emits: ["click", "zoomStart", "zoomEnd"],
  setup() {
    // The browser's own view, not the pages.
    return { isPinchZoomed: usePinchZoomed() };
  },
  data() {
    return {
      /*
       * True once the pages on screen were zoomed. Their stage then grows
       * with the scale, margins included, so any point can be scrolled back
       * under the pointer. A page turned to while zoomed has no stage and
       * starts at its own edge, not at a margin.
       */
      zoomStaged: false,
    };
  },
  computed: {
    ...mapState(useReaderStore, {
      scale: (state) => state.clientSettings.scale,
    }),
    style() {
      const cursor = this.scale == SCALE_DEFAULT ? "zoom-in" : "all-scroll";
      return {
        cursor,
        "--codex-reader-scale": this.scale,
        "--codex-reader-stage": this.zoomStaged ? this.scale : undefined,
      };
    },
  },
  watch: {
    // Runs before the redraw, while the pages still have their old size.
    scale(to) {
      const anchors = this.findAnchors();
      this.zoomStaged = to !== SCALE_DEFAULT && anchors.length > 0;
      this.holdAnchors(anchors);
    },
    verticalPage() {
      // The vertical reader scrolls to a page it is sent to.
      this._hold?.end();
    },
  },
  created() {
    this._doubleTaps = trackDoubleTaps();
  },
  mounted() {
    // The page-turn zones lie over the pages but are not inside this element.
    this._stopPinch = watchPinch(this.$el.closest("#booksWindow"), {
      isBrowserZoomed: () => this.isPinchZoomed,
      onStart: this.onPinchStart,
      onMove: this.onPinchMove,
      onEnd: this.onPinchEnd,
    });
  },
  beforeUnmount() {
    this._stopPinch();
    this._pinch?.preview.clear();
    this._hold?.end();
  },
  methods: {
    ...mapActions(useReaderStore, ["setScale"]),
    findAnchors() {
      // The double-clicked point, else the centre of the view.
      const point = this._zoomPoint ?? {
        x: window.innerWidth / 2,
        y: window.innerHeight / 2,
      };
      // A dragged slider zooms again before the last hold is over. Measuring
      // anew each time would add up the rounding of every scroll.
      if (!this._zoomPoint && this._anchors) return this._anchors;
      this._zoomPoint = undefined;
      const [x, y] = this.findAnchorsAt(point);
      return x ? [x, this.findVerticalAnchor() ?? y] : [];
    },
    findAnchorsAt(point) {
      const content = findContent(this.$el, point);
      return content
        ? ["x", "y"].map((axis) => findAnchor(content, axis, point[axis]))
        : [];
    },
    findVerticalAnchor() {
      if (this.verticalPage === undefined) return;
      const content = this.$el.querySelector(
        `.page[data-page="${this.verticalPage}"] > :first-child`,
      );
      // Still loading, so there is no height to hold a part of.
      if (!content?.getBoundingClientRect().height) return;
      // Held inside the current page, or the zoom could turn to the next one.
      const anchor = findAnchor(content, "y", window.innerHeight / 2);
      anchor.fraction = Math.min(Math.max(anchor.fraction, 0), 1);
      return anchor;
    },
    holdAnchors(anchors) {
      this._hold?.end();
      if (!anchors.length) return;
      this.$emit("zoomStart");
      const hold = holdAnchors(this.$el, this.scrollers(), anchors, () => {
        this._anchors = undefined;
        this.$emit("zoomEnd");
      });
      this._hold = hold;
      this._anchors = anchors;
      this.$nextTick(hold.start);
    },
    scrollers() {
      return this.verticalPage === undefined
        ? { x: this.$el, y: document.scrollingElement }
        : { x: this.$el.firstElementChild, y: this.$el.firstElementChild };
    },
    zoomAround(anchors, scale) {
      // For the scale watcher to hold.
      if (anchors.length) this._anchors = anchors;
      this.setScale(scale);
    },
    clearSelection() {
      // Desktop safari often selects text on double-click.
      if (globalThis.getSelection) {
        globalThis.getSelection().removeAllRanges();
      }
    },
    onPointerDown({ pointerType }) {
      this._isTouch = pointerType === "touch";
    },
    onTouchStart(event) {
      this._isTouch = true;
      this._doubleTaps.start(event);
    },
    onTouchEnd(event) {
      const point = this._doubleTaps.end(event);
      // In a zoomed view the double-tap is the browser's, to zoom back.
      if (!point || this.isPinchZoomed) return;
      this.zoomAround(
        this.findAnchorsAt(point),
        this.scale === SCALE_DEFAULT ? DOUBLE_TAP_SCALE : SCALE_DEFAULT,
      );
    },
    onPinchStart(point) {
      if (this.$el.closest(HIDDEN_PAGES)) return;
      const anchors = this.findAnchorsAt(point);
      if (!anchors.length) return;
      const stage = this.scrollers().x.firstElementChild;
      this._pinch = { anchors, preview: previewPinch(stage), isMoved: false };
      return this.scale;
    },
    onPinchMove(pinch) {
      if (!this._pinch.isMoved) {
        this._pinch.isMoved = true;
        this.$emit("zoomStart");
      }
      this._pinch.preview.show(pinch);
    },
    onPinchEnd(pinch) {
      const { anchors, preview, isMoved } = this._pinch;
      this._pinch = undefined;
      if (!isMoved) return;
      // The pages take their real size and place before the next frame.
      preview.clear();
      for (const anchor of anchors) {
        anchor.at = pinch.at[anchor.axis];
      }
      const scale = releasedScale(pinch);
      if (scale === this.scale) {
        const scrollers = this.scrollers();
        for (const anchor of anchors) {
          scrollToAnchor(anchor, scrollers[anchor.axis]);
        }
        this.$emit("zoomEnd");
      } else {
        this.zoomAround(anchors, scale);
      }
    },
    onDoubleClick(event) {
      // A double-tap, which some browsers also report as this.
      if (this._isTouch) return;
      this.clearSelection();
      const step = event.shiftKey ? previousZoomStep : nextZoomStep;
      const scale = step(this.scale);
      if (scale === this.scale) return;
      this._zoomPoint = { x: event.clientX, y: event.clientY };
      this.setScale(scale);
    },
  },
};
</script>

<style scoped lang="scss">
.scaleForScroll {
  overflow: scroll;
  // one finger horizontal scrolling for mobile safari
  -webkit-overflow-scrolling: touch;
  // Set again here because this element scrolls, see books-window.vue.
  touch-action: var(--codex-reader-touch-action, auto);
}

// A page shorter than the window is drawn past its end by a pinch.
.scaleForScroll[data-pinched] {
  position: relative;
  min-height: 100vh;
}

// As large as the pages were when the pinch started. Pages drawn smaller
// would shorten the scroll, and the browser would then move them.
.scaleForScroll[data-pinched]::after,
.scaleForScroll :deep([data-pinched])::after {
  content: "";
  position: absolute;
  top: 0;
  left: 0;
  width: var(--codex-pinch-width);
  height: var(--codex-pinch-height);
  pointer-events: none;
}
</style>
