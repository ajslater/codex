<template>
  <v-navigation-drawer
    v-if="show"
    class="bookChangeDrawer"
    disable-resize-watcher
    disable-route-watcher
    :location="drawerLocation"
    :model-value="isDrawerOpen"
    :scrim="false"
    temporary
    touchless
  >
    <router-link
      :class="{ navLink: true, [cursorClass]: true, [drawerLocation]: true }"
      :to="route"
      :aria-label="label"
      :title="label"
      @click="$event.stopImmediatePropagation()"
    >
      <v-icon class="bookChangeIcon">
        {{ icon }}
      </v-icon>
    </router-link>
  </v-navigation-drawer>
</template>
<script>
import { mapActions, mapState } from "pinia";

import { useReaderStore } from "@/stores/reader";

export default {
  name: "BookChangeDrawer",
  props: {
    direction: {
      type: String,
      required: true,
    },
  },
  head() {
    if (this.isDrawerOpen) {
      return this.prefetchLinks(this.params, this.computedDirection, true);
    }
  },
  computed: {
    ...mapState(useReaderStore, {
      computedDirection() {
        return this.normalizeDirection(this.direction);
      },
      params(state) {
        return state.routes.books[this.computedDirection];
      },
      isDrawerOpen(state) {
        return state.bookChange === this.computedDirection;
      },
      icon() {
        return this.bookChangeIcon(this.computedDirection);
      },
    }),
    drawerLocation() {
      return this.bookChangeLocation(this.direction);
    },
    cursorClass() {
      return this.bookChangeCursorClass(this.computedDirection);
    },
    show() {
      return this.bookChangeShow(this.computedDirection);
    },
    route() {
      return this.toRoute(this.params);
    },
    label() {
      return this.linkLabel(this.computedDirection, "Book");
    },
  },
  methods: {
    ...mapActions(useReaderStore, [
      "linkLabel",
      "normalizeDirection",
      "prefetchLinks",
      "toRoute",
      "bookChangeLocation",
      "bookChangeCursorClass",
      "bookChangeShow",
      "bookChangeIcon",
    ]),
  },
};
</script>
<style scoped lang="scss">
@use "@/components/reader/change-column" as col;

.bookChangeDrawer {
  opacity: 0.75 !important;
  z-index: 15 !important;
  width: col.$change-column-width !important;
}

.prevCursor {
  cursor: n-resize;
}

.nextCursor {
  cursor: s-resize;
}

.navLink {
  display: block;
  height: 100%;
}

// The arrow is centred in what the safe area leaves of the drawer.
.left {
  padding-left: var(--codex-safe-left);
}

.right {
  padding-right: var(--codex-safe-right);
}

// A third of the drawer keeps the arrow 31px wide on a 375px phone.
$iconSize: calc(100% / 3);

.bookChangeIcon {
  top: 50%;
  left: 50%;
  transform: translateX(-50%) translateY(-50%);
  height: $iconSize;
  width: $iconSize;
  color: rgb(var(--v-theme-text-primary));
}
</style>
