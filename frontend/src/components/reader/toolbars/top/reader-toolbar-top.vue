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
        <!--
          Every control in this row is full size. On phones Reading Lists,
          Tags and Full Screen hide here and live in the sidebar
          (reader-comic-actions, settings-drawer); the tags dialog stays
          mounted for the sidebar row and the m key.
        -->
        <v-toolbar-items v-if="!empty">
          <ReaderArcSelect />
          <ReadingListMenu
            v-if="currentBookPk"
            collection="comics"
            :pk="currentBookPk"
          >
            <template #activator="{ props: listProps, on, disabled }">
              <v-btn
                v-bind="listProps"
                class="readerListButton readerWideOnly"
                :class="{ readerListButtonOn: on }"
                :aria-label="listTitle"
                :disabled="disabled"
                :icon="mdiPlaylistPlus"
                :title="listTitle"
                variant="plain"
                @click.stop.prevent
              />
            </template>
          </ReadingListMenu>
          <BookmarkButton
            v-if="currentBookPk && isLoggedIn"
            class="readerBookmarkButton"
          />
          <MetadataDialog
            ref="metadataDialog"
            :book="metadataBook"
            :toolbar="true"
          />
        </v-toolbar-items>
        <v-toolbar-items>
          <v-btn
            v-if="isFullscreenSupported"
            class="readerFullscreenButton readerWideOnly"
            :aria-label="fullscreenTitle"
            :icon="fullscreenIcon"
            :title="fullscreenTitle"
            variant="plain"
            @click="toggleFullscreen"
          />
          <SettingsDrawerButton density="default" />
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
import { mdiPlaylistPlus } from "@mdi/js";
import { toRaw } from "vue";
import { mapActions, mapState, mapWritableState } from "pinia";

import AppBanner from "@/components/banner.vue";
import MetadataDialog from "@/components/metadata/metadata-dialog.vue";
import OnlineTagReviewButton from "@/components/online-tag/review-button.vue";
import ReadingListMenu from "@/components/reading-list-menu.vue";
import BookmarkButton from "@/components/reader/bookmarks/bookmark-button.vue";
import ReaderArcSelect from "@/components/reader/toolbars/top/reader-arc-select.vue";
import { useReaderKeyUp } from "@/components/reader/use-reader-keyup";
import SettingsDrawerButton from "@/components/settings/button.vue";
import { useAppFullscreen } from "@/components/settings/use-app-fullscreen";
import { useAuthStore } from "@/stores/auth";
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
  setup() {
    return useAppFullscreen();
  },
  data() {
    return {
      listTitle: "Reading Lists",
      mdiPlaylistPlus,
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
    ...mapState(useAuthStore, {
      isLoggedIn: (state) => Boolean(state.user),
    }),
    ...mapState(useReaderStore, ["activeTitle", "closeBookRoute"]),
    ...mapState(useReaderStore, {
      showToolbars: (state) => state.showToolbars,
      currentBook: (state) => state.books?.current || {},
      empty: (state) => state.empty,
      subtitle: (state) => state.books?.current?.name || "",
      storePage: (state) => state.page,
    }),
    ...mapWritableState(useReaderStore, ["tagsDialogRequested"]),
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
    tagsDialogRequested(to) {
      // The sidebar's Tags row asks; this toolbar owns the one dialog.
      if (!to) return;
      this.tagsDialogRequested = false;
      if (!this.empty) {
        this.openMetadata();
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
    _keyUpListener(event, { isModified }) {
      event.stopPropagation();
      switch (event.key) {
        case "Escape":
          this.$refs.closeBook.$el.click();
          break;
        case "f":
        case "F":
          // Ctrl and Cmd with F are the browser's own Find.
          if (!isModified) {
            this.toggleFullscreen();
          }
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
  // The buttons at each end have their own gutter.
  padding-top: var(--codex-safe-top);
  padding-left: var(--codex-safe-left);
  padding-right: var(--codex-safe-right);
}

.closeBook {
  padding-left: 18px;
  color: rgb(var(--v-theme-text-primary));
}

.readerTitle {
  padding-left: 0px;
  padding-right: 0px;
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
 * The Review pill is drawn small, as in the browser and admin bars, but in
 * this row it is tapped across the row's full 48px height: a transparent
 * ::before reaches above and below it. v-btn's overflow: hidden would clip
 * that, and it is also what rounds the underlay and overlay, so they take
 * the pill's radius themselves; the ripple and focus ring already do.
 */
.readerReviewButton {
  overflow: visible;
}

.readerReviewButton::before {
  content: "";
  position: absolute;
  inset-inline: 0;
  top: 50%;
  height: 48px;
  transform: translateY(-50%);
}

.readerReviewButton :deep(.v-btn__underlay),
.readerReviewButton :deep(.v-btn__overlay) {
  border-radius: inherit;
}

/* As ReadingListMenu's own button: accented when the comic is in a list. */
.readerListButton,
.readerFullscreenButton {
  color: rgb(var(--v-theme-text-secondary));
  opacity: 0.85;
}

.readerListButton:hover,
.readerFullscreenButton:hover {
  color: rgb(var(--v-theme-link-hover));
  opacity: 1;
}

.readerListButtonOn {
  color: rgb(var(--v-theme-primary));
  opacity: 1;
}

.readerListButtonOn:hover {
  color: rgb(var(--v-theme-link-hover));
}

/* Phones: Reading Lists, Tags and Full Screen are in the sidebar instead. */
@media #{map.get(vuetify.$display-breakpoints, 'xs')} {
  .readerWideOnly,
  #readerToolbarTop :deep(.tagButton) {
    display: none;
  }
}

/*
 * Nothing in this row shrinks: every button is a full 48px touch target,
 * so these keep the sidebar button on screen. Measured on a phone, logged
 * in, with a three-digit reading order: Close Book 116px, reading order
 * 94px, bookmark 48px and sidebar 48px make 306px. The Review button adds
 * 58px with a one-digit count, 71px with three digits and 81px with four
 * (1,234), margin included, so the row needs 364px, 377px and 388px.
 *
 * Below 388px the Review button hides; the sidebar's own item still
 * offers the review. Below 307px, under the 320px floor, the bookmark
 * button hides too; the page slider's marks still show which pages are
 * bookmarked.
 */
@media (max-width: 387.98px) {
  .readerReviewButton {
    display: none;
  }
}

@media (max-width: 306.98px) {
  #readerToolbarTop :deep(.readerBookmarkButton) {
    display: none;
  }
}

@media #{map.get(vuetify.$display-breakpoints, 'sm-and-down')} {
  .closeBook {
    font-size: small;
    padding-left: 10px;
  }
}
</style>
