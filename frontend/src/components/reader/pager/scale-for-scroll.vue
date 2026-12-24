<template>
  <div
    v-drag-scroller.onlyX
    class="scaleForScroll"
    :style="style"
    @dblclick="onDoubleClick"
  >
    <slot />
    <v-icon v-if="showReset" class="resetIcon" @click.stop="scaleReset">
      {{ mdiMagnifyMinusOutline }}
    </v-icon>
  </div>
</template>

<script>
import { mdiMagnifyMinusOutline } from "@mdi/js";
import { mapActions, mapState } from "pinia";

import {
  findAnchor,
  findContent,
  holdAnchors,
} from "@/components/reader/pager/zoom-anchor";
import {
  nextZoomStep,
  previousZoomStep,
} from "@/components/reader/pager/zoom-steps";
import { SCALE_DEFAULT, useReaderStore } from "@/stores/reader";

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
  data() {
    return {
      mdiMagnifyMinusOutline,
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
    showReset() {
      return this.scale != SCALE_DEFAULT;
    },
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
  },
  beforeUnmount() {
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
      const content = findContent(this.$el, point);
      if (!content) return [];
      return [
        findAnchor(content, "x", point.x),
        this.findVerticalAnchor() ?? findAnchor(content, "y", point.y),
      ];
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
      const scroller =
        this.verticalPage === undefined
          ? { x: this.$el, y: document.scrollingElement }
          : { x: this.$el.firstElementChild, y: this.$el.firstElementChild };
      this.$emit("zoomStart");
      const hold = holdAnchors(this.$el, scroller, anchors, () => {
        this._anchors = undefined;
        this.$emit("zoomEnd");
      });
      this._hold = hold;
      this._anchors = anchors;
      this.$nextTick(hold.start);
    },
    clearSelection() {
      // Desktop safari often selects text on double-click.
      if (globalThis.getSelection) {
        globalThis.getSelection().removeAllRanges();
      }
    },
    onDoubleClick(event) {
      this.clearSelection();
      const step = event.shiftKey ? previousZoomStep : nextZoomStep;
      const scale = step(this.scale);
      if (scale === this.scale) return;
      this._zoomPoint = { x: event.clientX, y: event.clientY };
      this.setScale(scale);
    },
    scaleReset() {
      this.setScale(SCALE_DEFAULT);
    },
  },
};
</script>

<style scoped lang="scss">
.scaleForScroll {
  overflow: scroll;
  // one finger horizontal scrolling for mobile safari
  -webkit-overflow-scrolling: touch;
}

.resetIcon {
  position: fixed;
  bottom: calc(env(safe-area-inset-bottom) + 45px);
  right: 50%;
  transform: translate(50%, 0);
  z-index: 200;
  font-size: 50px;
  color: rgb(var(--v-theme-text-primary));
  filter: drop-shadow(1px 1px 1px black);
  opacity: 0.666;
}

.resetIcon:hover {
  opacity: 1;
}
</style>
