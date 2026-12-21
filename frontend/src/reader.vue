<template>
  <v-main v-if="isAuthorized" id="readerWrapper">
    <div v-if="!empty">
      <div id="readerContainer">
        <ReaderTopToolbar />
        <BookmarkRibbon />
        <BooksWindow />
        <ReaderNavToolbar />
      </div>
    </div>
    <ReaderEmpty v-else />
    <ReaderSettingsDrawer />
    <OnlineTagPromptPopup />
  </v-main>
  <Unauthorized v-else />
</template>

<script>
import { mapActions, mapState } from "pinia";

import OnlineTagPromptPopup from "@/components/online-tag/prompt-popup.vue";
import BookmarkRibbon from "@/components/reader/bookmarks/bookmark-ribbon.vue";
import BooksWindow from "@/components/reader/books-window.vue";
import ReaderSettingsDrawer from "@/components/reader/drawer/reader-settings-drawer.vue";
import ReaderEmpty from "@/components/reader/empty.vue";
import ReaderNavToolbar from "@/components/reader/toolbars/nav/reader-toolbar-nav.vue";
import ReaderTopToolbar from "@/components/reader/toolbars/top/reader-toolbar-top.vue";
import Unauthorized from "@/components/unauthorized.vue";
import { useAuthStore } from "@/stores/auth";
import { useReaderStore } from "@/stores/reader";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

export default {
  name: "MainReader",
  components: {
    BookmarkRibbon,
    BooksWindow,
    OnlineTagPromptPopup,
    ReaderEmpty,
    ReaderNavToolbar,
    ReaderTopToolbar,
    ReaderSettingsDrawer,
    Unauthorized,
  },
  data() {
    return {
      showToolbars: false,
    };
  },
  computed: {
    ...mapState(useAuthStore, ["isAuthorized"]),
    ...mapState(useAuthStore, {
      user: (state) => state.user,
      siteDefaults: (state) => state.defaults?.reader,
    }),
    ...mapState(useReaderStore, {
      bookPk: (state) => state.books?.current?.pk,
      empty: (state) => state.empty,
    }),
  },
  watch: {
    /*
     * Not in created(): that runs before ``/session`` resolves on a cold
     * boot, when there are no defaults yet. The store only seeds until
     * this session's own global settings load.
     */
    siteDefaults: {
      immediate: true,
      handler(defaults) {
        this.seedGlobalDefaults(defaults);
      },
    },
    user() {
      this.loadGlobalSettings();
      // Logging in adopts the visitor's bookmarks; logging out leaves none.
      if (this.bookPk) {
        this.loadBookmarks(this.bookPk);
      }
    },
  },
  created() {
    // useReaderStore().$reset; // Not working
    this.reset(); // HACK
    const wait = this.user ? 0 : 300;
    const createdUser = this.user;
    setTimeout(() => {
      if (this.user?.id === createdUser?.id) {
        this.loadGlobalSettings();
      }
    }, wait);
  },
  beforeUnmount() {
    /*
     * Force any debounced read state write to fire before the
     * reader tears down. The user may have just nav'd away
     * from the last page they read; without this flush they'd
     * lose up to a second of position depending on where the
     * debounce window landed.
     */
    this.flushReadStateWrite();
  },
  methods: {
    ...mapActions(useReaderStore, [
      "flushReadStateWrite",
      "loadGlobalSettings",
      "reset",
      "seedGlobalDefaults",
    ]),
    ...mapActions(useReaderBookmarksStore, { loadBookmarks: "load" }),
  },
};
</script>

<style scoped lang="scss">
#readerContainer {
  max-width: 100%;
  position: relative;
}
</style>
