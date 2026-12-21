<template>
  <v-menu v-model="open" :close-on-content-click="false" location="bottom end">
    <template #activator="{ props: activatorProps }">
      <v-btn
        v-bind="activatorProps"
        class="bookmarkButton"
        :class="{ bookmarkButtonOn: isVisibleMarked }"
        :aria-label="buttonLabel"
        :icon="isVisibleMarked ? mdiBookmark : mdiBookmarkOutline"
        :title="buttonLabel"
        density="comfortable"
        rounded="0"
        variant="flat"
      />
    </template>
    <v-sheet class="bookmarkMenu">
      <v-list class="bookmarkPages" density="compact">
        <v-list-item
          v-for="page of visiblePages"
          :key="page"
          class="bookmarkPageRow"
          density="compact"
          role="menuitemcheckbox"
          :aria-checked="String(markedPages.has(page))"
          :title="`Bookmark page ${page}`"
          @click="onToggle(page)"
        >
          <template #prepend>
            <v-checkbox-btn
              density="compact"
              :model-value="markedPages.has(page)"
              tabindex="-1"
              readonly
            />
          </template>
        </v-list-item>
      </v-list>
      <template v-if="items.length">
        <v-divider />
        <NameListEditor
          class="bookmarkList"
          :items="items"
          noun="bookmark"
          :max-length="maxLength"
          selectable
          :active-pks="visiblePages"
          options-menu
          allow-empty
          :unique-names="false"
          :confirm-unnamed-delete="false"
          @select="onSelect"
          @rename="onRename"
          @delete="remove"
        />
      </template>
    </v-sheet>
  </v-menu>
  <ConfirmDialog
    :model-value="removeTarget !== undefined"
    confirm-text="Delete"
    :text="removeText"
    title-text="Delete bookmark"
    @confirm="confirmRemove"
    @update:model-value="onRemoveDialog"
  />
</template>

<script>
import { mdiBookmark, mdiBookmarkOutline } from "@mdi/js";
import { mapActions, mapState } from "pinia";

import LIMITS from "@/choices/limits.json";
import ConfirmDialog from "@/components/confirm-dialog.vue";
import NameListEditor from "@/components/name-list-editor.vue";
import { useReaderKeyUp } from "@/components/reader/use-reader-keyup";
import { useReaderStore } from "@/stores/reader";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

/*
 * The open comic's bookmarks: a button hanging from the top toolbar's lower
 * edge, outlined or filled by whether a page on screen is marked, and the
 * menu it opens. The menu stays open while ticking, like the reading list
 * menu. Removing a bookmark that has a name asks first.
 */
export default {
  name: "BookmarkMenu",
  components: { ConfirmDialog, NameListEditor },
  data() {
    return {
      maxLength: LIMITS.bookmarkNameMaxLength,
      mdiBookmark,
      mdiBookmarkOutline,
      open: false,
      // The page whose named bookmark waits on the confirmation.
      removeTarget: undefined,
    };
  },
  computed: {
    ...mapState(useReaderBookmarksStore, [
      "bookmarks",
      "bookmarksByPage",
      "isVisibleMarked",
      "markedPages",
      "visiblePages",
    ]),
    ...mapState(useReaderStore, {
      storePage: (state) => state.page,
    }),
    buttonLabel() {
      return this.isVisibleMarked ? "Bookmarked" : "Bookmarks";
    },
    // The editor's shape: the page is the key, and stands before the name.
    items() {
      return this.bookmarks.map(({ page, name }) => ({
        pk: page,
        name,
        lead: page,
        label: name || `Page ${page}`,
      }));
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
    ...mapActions(useReaderBookmarksStore, [
      "add",
      "goTo",
      "goToAdjacent",
      "remove",
      "rename",
    ]),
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
    onSelect(page) {
      this.open = false;
      this.goTo(page);
    },
    onRename({ pk, name }) {
      this.rename(pk, name);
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
        case "a":
          if (this.storePage !== undefined) {
            this.onToggle(+this.storePage);
          }
          break;
        case "[":
          this.goToAdjacent("prev");
          break;
        case "]":
          this.goToAdjacent("next");
          break;
        // No default
      }
    },
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  /*
   * Hangs from the toolbar's lower edge, so it takes no toolbar width and
   * follows the toolbar's height.
   */
  .bookmarkButton {
    position: absolute;
    top: 100%;
    right: max(12px, env(safe-area-inset-right));
    background-color: rgb(var(--v-theme-surface-light));
    border-bottom-left-radius: 4px;
    border-bottom-right-radius: 4px;
    color: rgb(var(--v-theme-text-secondary));
  }

  .bookmarkButton:hover {
    color: rgb(var(--v-theme-link-hover));
  }

  .bookmarkButtonOn {
    color: rgb(var(--v-theme-primary));
  }

  .bookmarkMenu {
    min-width: 14em;
    max-width: min(24em, calc(100vw - 24px));
  }

  .bookmarkPages {
    padding-bottom: 0;
  }

  .bookmarkPageRow :deep(.v-list-item__prepend > .v-list-item__spacer) {
    width: 8px;
  }

  .bookmarkList :deep(.nameList) {
    max-height: 50vh;
    overflow-y: auto;
  }
}
</style>
