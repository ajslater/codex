<template>
  <v-slide-y-transition>
    <header v-show="showToolbars" id="readerTopToolbarHeader">
      <AppBanner />
      <v-toolbar
        id="readerToolbarTop"
        density="compact"
        :extension-height="extensionHeight"
      >
        <v-toolbar-items>
          <v-btn
            ref="closeBook"
            class="closeBook text-uppercase"
            :to="closeRoute"
            size="large"
            density="compact"
            variant="plain"
            text="Close Book"
            @click="onCloseBook"
          />
        </v-toolbar-items>
        <v-spacer />
        <OnlineTagReviewButton class="readerReviewButton" />
        <v-toolbar-items v-if="!empty">
          <ReaderArcSelect />
          <ReadingListMenu
            v-if="currentBookPk"
            class="readerListMenu"
            collection="comics"
            :pk="currentBookPk"
          />
          <BookmarkButton v-if="currentBookPk" class="readerBookmarkButton" />
          <MetadataDialog
            ref="metadataDialog"
            :book="metadataBook"
            :toolbar="true"
            size="small"
            density="compact"
          />
        </v-toolbar-items>
        <v-toolbar-items>
          <SettingsDrawerButton />
        </v-toolbar-items>
        <template v-if="title" #extension>
          <!-- eslint-disable-next-line vue/no-v-text-v-html-on-component,vue/no-v-html -->
          <v-toolbar-title class="readerTitle">
            <div id="title">
              {{ title }}
            </div>
            <div v-if="subtitle" id="subtitle">
              {{ subtitle }}
            </div>
          </v-toolbar-title>
        </template>
      </v-toolbar>
    </header>
  </v-slide-y-transition>
</template>

<script>
import { toRaw } from "vue";
import { mapActions, mapState } from "pinia";

import AppBanner from "@/components/banner.vue";
import MetadataDialog from "@/components/metadata/metadata-dialog.vue";
import OnlineTagReviewButton from "@/components/online-tag/review-button.vue";
import ReadingListMenu from "@/components/reading-list-menu.vue";
import BookmarkButton from "@/components/reader/bookmarks/bookmark-button.vue";
import ReaderArcSelect from "@/components/reader/toolbars/top/reader-arc-select.vue";
import { useReaderKeyUp } from "@/components/reader/use-reader-keyup";
import SettingsDrawerButton from "@/components/settings/button.vue";
import { useCommonStore } from "@/stores/common";
import { useReaderStore } from "@/stores/reader";

export default {
  name: "ReaderTitleToolbar",
  components: {
    AppBanner,
    BookmarkButton,
    MetadataDialog,
    OnlineTagReviewButton,
    ReaderArcSelect,
    SettingsDrawerButton,
    ReadingListMenu,
  },
  data() {
    return {
      routeChanged: false,
    };
  },
  head() {
    const title = `Read / ${this.activeTitle} / page ${this.storePage}`;
    const content = `reader ${title}`;
    return {
      title,
      meta: [
        {
          name: "description",
          content,
        },
      ],
    };
  },
  computed: {
    ...mapState(useReaderStore, ["activeTitle", "closeBookRoute"]),
    ...mapState(useReaderStore, {
      showToolbars: (state) => state.showToolbars,
      currentBook: (state) => state.books?.current || {},
      empty: (state) => state.empty,
      subtitle: (state) => state.books?.current?.name || "",
      storePage: (state) => state.page,
    }),
    title() {
      return this.activeTitle;
    },
    currentBookPk() {
      return this.currentBook?.pk;
    },
    extensionHeight() {
      let height = 32;
      if (this.subtitle) {
        height *= 2;
      }
      height += 4;
      return height;
    },
    closeRoute() {
      /*
       * Destructure rather than ``structuredClone`` — ``params`` can
       * be a breadcrumb pulled from the reactive browser store, whose
       * inner ``pks`` array is a Vue proxy that ``structuredClone``
       * can refuse to clone.
       */
      const { name: _name, ...params } = toRaw(this.closeBookRoute.params);
      return { ...this.closeBookRoute, params };
    },
    metadataBook() {
      const book = { ...this.currentBook };
      book.collection = "comics";
      book.childCount = 0;
      // Browser card items carry an ``ids`` array; the reader's book only
      // has a ``pk``. Without ``ids`` the online-tag dialog's ``idTaggable``
      // check fails and its ID inputs never appear for a single comic.
      book.ids = book.pk == undefined ? [] : [book.pk];
      return book;
    },
  },
  watch: {
    $route(to, from) {
      if (from) {
        this.routeChanged = true;
      }
    },
  },
  created() {
    useReaderKeyUp(this._keyUpListener);
  },
  methods: {
    ...mapActions(useCommonStore, ["setTimestamp"]),
    openMetadata() {
      this.$refs.metadataDialog.dialog = true;
    },
    onCloseBook() {
      if (this.routeChanged) {
        this.setTimestamp();
      }
    },
    _keyUpListener(event) {
      event.stopPropagation();
      switch (event.key) {
        case "Escape":
          this.$refs.closeBook.$el.click();
          break;
        case "m":
          if (!this.empty) {
            this.openMetadata();
          }
          break;
        // No default
      }
    },
  },
};
</script>

<style scoped lang="scss">
@use "vuetify/styles/settings/variables" as vuetify;
@use "sass:map";

#readerTopToolbarHeader {
  position: fixed;
  width: 100%;
  z-index: 20;
}

#readerToolbarTop {
  padding-left: 0px; // given to button;
  padding-right: 0px; // given to button.
}

.closeBook {
  padding-left: max(18px, calc(env(safe-area-inset-left) / 2));
  color: rgb(var(--v-theme-text-primary));
}

.readerTitle {
  padding-left: calc(env(safe-area-inset-left) / 2);
  padding-right: calc(env(safe-area-inset-left) / 2);
  text-align: center;
  white-space: nowrap;
  overflow-y: scroll;
}

.readerTitle {
  padding-bottom: 4px;
}

#title {
  font-size: clamp(18px, 3vw, 20px);
}

#subtitle {
  font-size: clamp(16px, 3vw, 18px);
  color: rgb(var(--v-theme-text-secondary));
  padding-bottom: 10px;
}

/*
 * Nothing in this row can shrink, so these keep the settings button on
 * screen. Measured on a phone, logged in, with a three-digit reading order:
 * Close Book 116px, reading order 94px, reading lists, bookmarks and tags
 * 20px each, and settings 28px make 298px. The Review button adds 58px with
 * a one-digit count, 71px with three digits and 81px with four (1,234), so
 * the row needs 356px, 369px and 379px.
 *
 * Below 380px the Review button hides; the settings drawer item still
 * offers the review. Below 299px the bookmark button hides too (the row
 * needs 278px without it); the page slider's marks still show which pages
 * are bookmarked.
 */
@media (max-width: 379.98px) {
  .readerReviewButton {
    display: none;
  }
}

@media (max-width: 298.98px) {
  #readerToolbarTop :deep(.readerBookmarkButton) {
    display: none;
  }
}

@media #{map.get(vuetify.$display-breakpoints, 'sm-and-down')} {
  .closeBook {
    font-size: small;
    padding-left: max(10px, calc(env(safe-area-inset-left) / 2));
  }
}
</style>
