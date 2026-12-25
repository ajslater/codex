<template>
  <div class="settingsSubHeader">Zoom</div>
  <div class="zoomRow" @keyup="onKeyUp">
    <v-btn
      aria-label="Reset zoom"
      class="zoomReset"
      :disabled="isDefault"
      :icon="mdiMagnifyMinusOutline"
      title="Reset zoom"
      variant="text"
      @click="onReset"
    />
    <v-slider
      aria-label="Zoom"
      class="zoomSlider"
      hide-details
      :max="max"
      :min="min"
      :model-value="percent"
      :step="5"
      thumb-label="always"
      @end="onEnd"
      @start="isDragging = true"
      @update:model-value="onUpdate"
    >
      <!-- Not the slider's own value, which is rounded to its step. -->
      <template #thumb-label>{{ percent }}%</template>
    </v-slider>
  </div>
</template>

<script>
import { mdiMagnifyMinusOutline } from "@mdi/js";
import { mapActions, mapState } from "pinia";

import { ZOOM_STEPS } from "@/components/reader/pager/zoom-steps";
import { SCALE_DEFAULT, useReaderStore } from "@/stores/reader";

// The slider's own keys, some of which also turn the reader's page.
const SLIDER_KEYS = new Set([
  "ArrowDown",
  "ArrowLeft",
  "ArrowRight",
  "ArrowUp",
  "End",
  "Home",
  "PageDown",
  "PageUp",
]);

const toPercent = (scale) => Math.round(scale * 100);

export default {
  name: "ReaderSettingsZoom",
  data() {
    return {
      isDragging: false,
      max: toPercent(ZOOM_STEPS.at(-1)),
      mdiMagnifyMinusOutline,
      min: toPercent(ZOOM_STEPS[0]),
      // Where the thumb is, until the pages take that zoom.
      pending: undefined,
    };
  },
  computed: {
    ...mapState(useReaderStore, ["isPDF"]),
    ...mapState(useReaderStore, {
      pdfRenderMode: (state) => state.clientSettings.pdfRenderMode,
      scale: (state) => state.clientSettings.scale,
    }),
    isDefault() {
      return this.percent === toPercent(SCALE_DEFAULT);
    },
    isLive() {
      // Any PDF page can turn out to be a vector page, drawn anew for each
      // size, unless the reader is set to show them all as images.
      return !this.isPDF || this.pdfRenderMode === "image";
    },
    percent() {
      return this.pending ?? toPercent(this.scale);
    },
  },
  methods: {
    ...mapActions(useReaderStore, ["setScale"]),
    apply(percent) {
      this.pending = undefined;
      this.setScale(percent / 100);
    },
    onEnd(percent) {
      this.isDragging = false;
      this.apply(percent);
    },
    onKeyUp(event) {
      if (SLIDER_KEYS.has(event.key)) {
        event.stopPropagation();
      }
    },
    onReset() {
      this.apply(this.min);
    },
    onUpdate(percent) {
      if (this.isLive || !this.isDragging) {
        this.apply(percent);
      } else {
        this.pending = percent;
      }
    },
  },
};
</script>

<style scoped lang="scss">
// settingsSubHeader defined in styles/global.scss

/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  .zoomRow {
    display: flex;
    align-items: center;
    // Room above the track for the percentage.
    padding-top: 20px;
    // The reset button's icon starts at the sidebar's 15px gutter.
    padding-left: 3px;
    // Room past the end of the track for half of the percentage.
    padding-right: 20px;
  }

  .zoomSlider {
    flex: 1;
  }
}
</style>
