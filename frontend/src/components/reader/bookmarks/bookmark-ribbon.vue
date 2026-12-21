<template>
  <v-icon
    v-if="show"
    class="bookmarkRibbon"
    :icon="mdiBookmark"
    aria-hidden="true"
  />
</template>

<script>
import { mdiBookmark } from "@mdi/js";
import { mapState } from "pinia";

import { useReaderStore } from "@/stores/reader";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

/*
 * With the toolbars hidden, a small filled ribbon at the top right says a
 * page on screen is marked. It takes no clicks, so a tap there still shows
 * the toolbars, whose button then opens the menu.
 */
export default {
  name: "BookmarkRibbon",
  data() {
    return { mdiBookmark };
  },
  computed: {
    ...mapState(useReaderBookmarksStore, ["isVisibleMarked"]),
    ...mapState(useReaderStore, {
      showToolbars: (state) => state.showToolbars,
    }),
    show() {
      return !this.showToolbars && this.isVisibleMarked;
    },
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  .bookmarkRibbon {
    position: fixed;
    top: 0;
    right: max(12px, env(safe-area-inset-right));
    z-index: 20;
    color: rgb(var(--v-theme-primary));
    filter: drop-shadow(0 1px 1px rgb(0 0 0 / 50%));
    pointer-events: none;
  }
}
</style>
