<template>
  <v-menu v-model="open" :close-on-content-click="false" location="bottom end">
    <template #activator="{ props: activatorProps }">
      <v-btn
        v-bind="{ ...$attrs, ...activatorProps }"
        class="bookmarkButton"
        :class="{ bookmarkButtonOn: isVisibleMarked }"
        :aria-label="buttonLabel"
        :icon="isVisibleMarked ? mdiBookmark : mdiBookmarkOutline"
        :title="buttonLabel"
        variant="plain"
      />
      <!--
        Here, inside the menu but rendered while it is closed, the dialog
        stacks above the menu, so answering it does not count as a click
        outside the menu. The a key asks with the menu closed.
      -->
      <ConfirmDialog
        :model-value="removeTarget !== undefined"
        confirm-text="Delete"
        :text="removeText"
        title-text="Delete bookmark"
        @confirm="confirmRemove"
        @update:model-value="onRemoveDialog"
      />
    </template>
    <BookmarkMenu @select="open = false" @toggle="onToggle" />
  </v-menu>
</template>

<script>
import { mdiBookmark, mdiBookmarkOutline } from "@mdi/js";
import { mapActions, mapState } from "pinia";

import ConfirmDialog from "@/components/confirm-dialog.vue";
import BookmarkMenu from "@/components/reader/bookmarks/bookmark-menu.vue";
import { useReaderKeyUp } from "@/components/reader/use-reader-keyup";
import { useReaderStore } from "@/stores/reader";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

/*
 * The top toolbar's bookmark button: outlined, or filled when a page on
 * screen is marked. It opens the bookmark menu and owns the keys, which work
 * with the menu closed, and the question asked before removing a bookmark
 * that has a name. The toolbar mounts it for a logged-in user only, so a
 * visitor has neither the button nor the keys.
 */
export default {
  name: "BookmarkButton",
  components: { BookmarkMenu, ConfirmDialog },
  inheritAttrs: false,
  data() {
    return {
      mdiBookmark,
      mdiBookmarkOutline,
      open: false,
      // The page whose named bookmark waits on the confirmation.
      removeTarget: undefined,
    };
  },
  computed: {
    ...mapState(useReaderBookmarksStore, [
      "bookmarksByPage",
      "isVisibleMarked",
    ]),
    ...mapState(useReaderStore, {
      storePage: (state) => state.page,
    }),
    buttonLabel() {
      return this.isVisibleMarked ? "Bookmarked" : "Bookmarks";
    },
    removeText() {
      const name = this.bookmarksByPage.get(this.removeTarget)?.name ?? "";
      return `Delete the bookmark "${name}"?`;
    },
  },
  created() {
    useReaderKeyUp(this._keyUpListener);
  },
  methods: {
    ...mapActions(useReaderBookmarksStore, ["add", "goToAdjacent", "remove"]),
    onToggle(page) {
      const bookmark = this.bookmarksByPage.get(page);
      if (!bookmark) {
        this.add(page);
      } else if (bookmark.name) {
        this.removeTarget = page;
      } else {
        this.remove(page);
      }
    },
    onRemoveDialog(open) {
      if (!open) {
        this.removeTarget = undefined;
      }
    },
    confirmRemove() {
      if (this.removeTarget !== undefined) {
        this.remove(this.removeTarget);
      }
      this.removeTarget = undefined;
    },
    _keyUpListener(event) {
      switch (event.key) {
        case "[": {
          this.goToAdjacent("prev");
          break;
        }
        case "]": {
          this.goToAdjacent("next");
          break;
        }
        case "a": {
          if (this.storePage !== undefined) {
            this.onToggle(+this.storePage);
          }
          break;
        }
        // No default
      }
    },
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order.
 * The same look as the reading list button beside it. */
@layer codex-components {
  .bookmarkButton {
    color: rgb(var(--v-theme-text-secondary));
    opacity: 0.85;
  }

  .bookmarkButton:hover {
    color: rgb(var(--v-theme-link-hover));
    opacity: 1;
  }

  .bookmarkButtonOn {
    color: rgb(var(--v-theme-primary));
    opacity: 1;
  }

  .bookmarkButtonOn:hover {
    color: rgb(var(--v-theme-link-hover));
  }
}
</style>
