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
      :class="{ sliderMarkLabelled: mark.label }"
      :style="{ insetInlineStart: mark.position }"
    >
      <v-tooltip
        v-if="mark.label"
        activator="parent"
        location="top"
        :text="mark.label"
      />
    </span>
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
     * ``[{value, label}]`` to mark on the track, seen without hovering: a
     * value between two ticks still gets its own mark. A label is optional,
     * and shows while the mouse is over its mark. Left out, the slider draws
     * no marks.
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
        .filter(({ value }) => value >= this.min && value <= this.max)
        .map(({ value, label }) => {
          const percent = ((value - this.min) / span) * 100;
          const position = this.reverse ? 100 - percent : percent;
          return { value, label, position: `${position}%` };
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

  // Lift the thumb over the marks' bars.
  .paginationSliderMarked :deep(.v-slider-thumb) {
    z-index: 2;
  }

  // Above the track and ticks, below the thumb; takes no pointer events, so
  // a press on a mark still moves the thumb there. Placed by margins: a
  // transform would make each mark a layer, its hover area over the bar of
  // the mark before it.
  .sliderMark {
    position: absolute;
    top: 50%;
    width: 4px;
    height: 16px;
    margin-block-start: -8px;
    margin-inline-start: -2px;
    pointer-events: none;
  }

  // The bar, over every mark's hover area: a bar always names its own mark.
  .sliderMark::after {
    content: "";
    position: absolute;
    inset: 0;
    z-index: 1;
    border-radius: 2px;
    background-color: rgb(var(--v-theme-primary));
  }

  // A mouse finds a labelled mark in an area wider than the mark, but no wider
  // than it needs: the ticks beneath show their number on hover too. A press
  // here bubbles to the slider, so it still moves the thumb.
  @media (hover: hover) {
    .sliderMarkLabelled {
      pointer-events: auto;
    }

    .sliderMarkLabelled::before {
      content: "";
      position: absolute;
      inset: -4px;
    }
  }
}
</style>
