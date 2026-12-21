<template>
  <v-slider
    ref="slider"
    thumb-size="36"
    class="paginationSlider"
    :class="{ paginationSliderMarked: marks }"
    density="compact"
    hide-details="auto"
    :min="min"
    :max="max"
    :reverse="reverse"
    :rounded="true"
    show-ticks="always"
    :step="1"
    thumb-label="always"
    v-bind="$attrs"
  >
    <template #tick-label="{ index }">
      {{ index + min }}
    </template>
  </v-slider>
  <!--
    Inside the slider's own container, where the thumb and ticks are placed,
    so a mark sits where the thumb would for its value.
  -->
  <Teleport v-if="markTarget" :to="markTarget">
    <span
      v-for="mark of markPositions"
      :key="mark.value"
      class="sliderMark"
      :style="{ insetInlineStart: mark.position }"
    />
  </Teleport>
</template>

<script>
export default {
  name: "PaginationSlider",
  inheritAttrs: false,
  props: {
    min: { type: Number, default: 0 },
    max: { type: Number, default: 100 },
    reverse: { type: Boolean, default: false },
    /*
     * Values to mark on the track, seen without hovering: a value between
     * two ticks still gets its own mark. Left out, the slider draws none.
     */
    marks: { type: Array, default: undefined },
  },
  data() {
    return { markTarget: undefined };
  },
  computed: {
    markPositions() {
      const span = this.max - this.min;
      if (!this.marks || span <= 0) {
        return [];
      }
      return this.marks
        .filter((value) => value >= this.min && value <= this.max)
        .map((value) => {
          const percent = ((value - this.min) / span) * 100;
          const position = this.reverse ? 100 - percent : percent;
          return { value, position: `${position}%` };
        });
    },
  },
  mounted() {
    if (this.marks) {
      this.markTarget = this.$refs.slider.$el.querySelector(
        ".v-slider__container",
      );
    }
  },
};
</script>

<style scoped lang="scss">
/* Custom slider with a large control. */

/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  :deep(.v-slider-thumb__ripple) {
    width: calc(var(--v-slider-thumb-size) * 1.333);
    height: calc(var(--v-slider-thumb-size) * 1.333);
    top: -6px;
    left: -6px;
  }

  :deep(.v-slider-thumb__label) {
    bottom: 0px !important;
    transform: translateX(-50%) translateY(125%) !important;
    background-color: transparent;
    color: rgb(var(--v-theme-text-primary));
  }

  :deep(.v-slider-thumb__label:before) {
    display: none;
  }

  :deep(.v-slider-track__tick-label) {
    display: none;
    bottom: 1px;
    opacity: 0.5;
  }

  :deep(.v-slider-track__tick:hover .v-slider-track__tick-label) {
    display: block;
  }

  // Marks come after the thumb in the container, so lift the thumb.
  .paginationSliderMarked :deep(.v-slider-thumb) {
    z-index: 1;
  }

  // Above the track and ticks, below the thumb; takes no pointer events, so
  // a press on a mark still moves the thumb there.
  .sliderMark {
    position: absolute;
    top: 50%;
    width: 4px;
    height: 16px;
    border-radius: 2px;
    background-color: rgb(var(--v-theme-primary));
    transform: translate(-50%, -50%);
    pointer-events: none;
  }

  [dir="rtl"] .sliderMark {
    transform: translate(50%, -50%);
  }
}
</style>
