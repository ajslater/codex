<template>
  <img
    :class="classes"
    class="img"
    draggable="false"
    :src="src"
    :style="style"
    v-bind="$attrs"
    @error="$emit('error', $event)"
    @load="onLoad"
  />
</template>
<script>
import { mapActions } from "pinia";

import { useReaderStore } from "@/stores/reader";
export default {
  name: "ImgPage",
  props: {
    book: { type: Object, required: true },
    src: { type: String, required: true },
  },
  emits: ["load", "error"],
  data() {
    return {
      naturalWidth: 0,
    };
  },
  computed: {
    style() {
      // Original size zooms from the file's own width, known once loaded.
      return this.naturalWidth
        ? { "--codex-page-width": `${this.naturalWidth}px` }
        : {};
    },
    bookSettings() {
      return this.getBookSettings(this.book);
    },
    classes() {
      return this.bookSettings.fitToClass;
    },
  },
  methods: {
    ...mapActions(useReaderStore, ["getBookSettings"]),
    onLoad(event) {
      this.naturalWidth = event.target.naturalWidth;
      this.$emit("load", event);
    },
  },
};
</script>

<style scoped lang="scss">
/*
 * Each fit is a size at 100% times the reader's zoom, which
 * scale-for-scroll.vue sets.
 */
$scale: var(--codex-reader-scale, 1);

.fitToScreen,
.fitToScreenTwo,
.fitToScreenVertical {
  object-fit: contain;
}

.fitToScreen,
.fitToScreenTwo,
.fitToScreenVertical,
.fitToHeight,
.fitToHeightTwo,
.fitToHeightVertical {
  height: calc(100vh * $scale);
}

.fitToScreen,
.fitToScreenVertical {
  max-width: calc(100vw * $scale);
}

.fitToScreenTwo {
  max-width: calc(50vw * $scale);
}

.fitToWidth,
.fitToWidthVertical {
  width: calc(100vw * $scale);
}

.fitToWidthTwo {
  width: calc(50vw * $scale);
}

.fitToOrig,
.fitToOrigTwo,
.fitToOrigVertical {
  width: calc(var(--codex-page-width) * $scale);
}
</style>
