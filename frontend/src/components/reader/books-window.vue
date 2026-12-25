<template>
  <v-window
    id="booksWindow"
    :class="{ browserZoomed: isPinchZoomed }"
    direction="vertical"
    :model-value="currentBookPk"
    :reverse="isBTT"
    show-arrows
    @click="toggleToolbars"
  >
    <template #prev>
      <BookChangeActivator direction="prev" />
    </template>
    <template #next>
      <BookChangeActivator direction="next" />
    </template>
    <v-window-item
      v-for="book of books"
      :key="`c/${book.pk}`"
      class="windowItem"
      disabled
      :eager="eager(book.pk)"
      :value="book.pk"
      :transition="transition"
      :reverse-transition="transition"
    >
      <Pager :book="book" @click="click" />
    </v-window-item>
  </v-window>
</template>

<script>
import { mapActions, mapState } from "pinia";

import BookChangeActivator from "@/components/reader/book-change-activator.vue";
import Pager from "@/components/reader/pager/pager.vue";
import {
  nextZoomStep,
  previousZoomStep,
} from "@/components/reader/pager/zoom-steps";
import { usePinchZoomed } from "@/components/reader/use-pinch-zoomed";
import { useReaderKeyUp } from "@/components/reader/use-reader-keyup";
import { SCALE_DEFAULT, useReaderStore } from "@/stores/reader";

const ZOOM_KEYS = Object.freeze({
  "+": nextZoomStep,
  // The unshifted + key
  "=": nextZoomStep,
  "-": previousZoomStep,
  // The shifted - key
  _: previousZoomStep,
  0: () => SCALE_DEFAULT,
});

export default {
  name: "BooksWindow",
  components: {
    BookChangeActivator,
    Pager,
  },
  setup() {
    return { isPinchZoomed: usePinchZoomed() };
  },
  computed: {
    ...mapState(useReaderStore, ["isBTT"]),
    ...mapState(useReaderStore, {
      books: (state) =>
        [state.books.prev, state.books.current, state.books.next].filter(
          Boolean,
        ),
      bookChange: (state) => state.bookChange,
      currentBookPk: (state) => state.books?.current?.pk || 0,
      bookRoutes: (state) => state.routes.books,
      scale: (state) => state.clientSettings.scale,
      transition: (state) => state.globalSettings.pageTransition,
    }),
  },
  watch: {
    $route(to, from) {
      if (!from || !from.params || +to.params.pk !== +from.params.pk) {
        this.loadBooks({ params: to.params });
      }
    },
  },
  created() {
    useReaderKeyUp(this._keyUpListener);
  },
  beforeMount() {
    this.setBookChangeFlag();
    this.loadBooks({});
  },
  methods: {
    ...mapActions(useReaderStore, [
      "loadBooks",
      "setBookChangeFlag",
      "setScale",
      "toggleToolbars",
    ]),
    _keyUpListener(event, { isModified }) {
      // Ctrl and Cmd with these keys are the browser's own zoom.
      const zoom = isModified ? undefined : ZOOM_KEYS[event.key];
      if (zoom) {
        this.setScale(zoom(this.scale));
      }
    },
    click() {
      this.toggleToolbars();
      this.setBookChangeFlag();
    },
    eager(pk) {
      return (
        this.bookChange &&
        this.bookRoutes[this.bookChange] &&
        this.bookRoutes[this.bookChange].pk === pk
      );
    },
  },
};
</script>

<style scoped lang="scss">
// These window controls also cacade into the pages-window

/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  #booksWindow {
    /* The browser scrolls the pages. A pinch zooms only the pages, not the
     * browser's view, see scale-for-scroll.vue.
     *
     * Safari forgets an ancestor's touch-action inside any element that
     * scrolls, so each scroller that holds pages sets this value again. */
    --codex-reader-touch-action: pan-x pan-y;

    touch-action: var(--codex-reader-touch-action);

    /* Its view can be zoomed from a toolbar, or before the comic opens. The
     * pages fill the screen, so they must let it be zoomed back. */
    &.browserZoomed {
      --codex-reader-touch-action: auto;
    }
  }

  :deep(.windowItem) {
    /* keeps clickable area full screen when image is small */
    min-height: 100vh;
    text-align: center;
  }

  :deep(.v-window__controls) {
    position: fixed;
    top: 48px;
    height: calc(100vh - 96px);
    padding: 0;
  }
}
</style>
