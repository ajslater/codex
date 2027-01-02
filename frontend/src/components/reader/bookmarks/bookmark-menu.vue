<template>
  <v-sheet class="bookmarkMenu">
    <v-list class="bookmarkPages" density="compact">
      <v-list-subheader class="bookmarkMenuHeader">Bookmarks</v-list-subheader>
      <v-list-item
        v-for="page of visiblePages"
        :key="page"
        class="bookmarkPageRow"
        density="compact"
        role="menuitemcheckbox"
        :aria-checked="String(markedPages.has(page))"
        :aria-label="`Bookmark page ${page}`"
        :title="`Page ${page}`"
        @click="$emit('toggle', page)"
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
    <template v-if="items.length > 0">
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
</template>

<script>
import { mapActions, mapState } from "pinia";

import LIMITS from "@/choices/limits.json";
import NameListEditor from "@/components/name-list-editor.vue";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

/*
 * The bookmark menu's content: under a Bookmarks header, a "Page N" row per
 * page on screen, then the comic's bookmarks. Ticking emits toggle, so the
 * opener can ask before removing a named bookmark; going to a bookmark emits
 * select, so it can close. Rename and Delete are the list's own.
 */
export default {
  name: "BookmarkMenu",
  components: { NameListEditor },
  emits: ["select", "toggle"],
  data() {
    return {
      maxLength: LIMITS.bookmarkNameMaxLength,
    };
  },
  computed: {
    ...mapState(useReaderBookmarksStore, [
      "labelledBookmarks",
      "markedPages",
      "visiblePages",
    ]),
    // The editor's shape: the page is the key, and stands before the name.
    items() {
      return this.labelledBookmarks.map(({ page, name, label }) => ({
        pk: page,
        name,
        lead: page,
        label,
      }));
    },
  },
  methods: {
    ...mapActions(useReaderBookmarksStore, ["goTo", "remove", "rename"]),
    onSelect(page) {
      this.$emit("select", page);
      this.goTo(page);
    },
    onRename({ pk, name }) {
      this.rename(pk, name);
    },
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  .bookmarkMenu {
    min-width: 14em;
    max-width: min(24em, calc(100vw - 24px));
  }

  .bookmarkPages {
    padding-bottom: 0;
  }

  /* As the filter menu's header. */
  .bookmarkMenuHeader {
    font-variant: small-caps;
    font-weight: bold;
    color: rgb(var(--v-theme-text-disabled));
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
