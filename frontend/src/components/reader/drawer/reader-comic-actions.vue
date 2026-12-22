<template>
  <div v-if="currentBook" id="readerComicActions">
    <CodexListItem
      class="comicTagsItem"
      :prepend-icon="mdiTagOutline"
      :title="tagsTitle"
      @click="openTags"
    />
    <ReadingListMenu collection="comics" :pk="currentBook.pk" location="bottom">
      <template #activator="{ props: listProps, on, disabled }">
        <CodexListItem
          v-bind="listProps"
          class="comicListsItem"
          :class="{ comicListsItemOn: on }"
          :disabled="disabled"
          :prepend-icon="mdiPlaylistPlus"
          :append-icon="mdiChevronRight"
          :title="listsTitle"
        />
      </template>
    </ReadingListMenu>
  </div>
</template>

<script>
import { mdiChevronRight, mdiPlaylistPlus, mdiTagOutline } from "@mdi/js";
import { mapActions, mapState, mapWritableState } from "pinia";

import CodexListItem from "@/components/codex-list-item.vue";
import ReadingListMenu from "@/components/reading-list-menu.vue";
import { useAuthStore } from "@/stores/auth";
import { useCommonStore } from "@/stores/common";
import { useMetadataStore } from "@/stores/metadata";
import { useReaderStore } from "@/stores/reader";

/*
 * The open comic's own actions at the top of the reader sidebar: Tags and
 * Reading Lists, which on phones have no room in the top toolbar. Tags asks
 * the toolbar, which owns the one tags dialog, to open it. Reading Lists is
 * the same checklist the toolbar button opens; ReadingListMenu draws nothing
 * for a visitor, so the row is there for logged-in users only.
 */
export default {
  name: "ReaderComicActions",
  components: { CodexListItem, ReadingListMenu },
  data() {
    return {
      // The comic whose metadata import this row already started.
      lazyImportedPk: undefined,
      listsTitle: "Reading Lists",
      mdiChevronRight,
      mdiPlaylistPlus,
      mdiTagOutline,
      tagsTitle: "Tags",
    };
  },
  computed: {
    ...mapState(useAuthStore, {
      lazyImportMetadata: (state) => state.adminFlags?.lazyImportMetadata,
    }),
    ...mapState(useReaderStore, {
      currentBook: (state) => state.books?.current,
    }),
    ...mapWritableState(useReaderStore, ["tagsDialogRequested"]),
  },
  methods: {
    ...mapActions(useCommonStore, ["setSettingsDrawerOpen"]),
    ...mapActions(useMetadataStore, ["lazyImport"]),
    openTags() {
      // What the toolbar's tags button starts on hover.
      const { hasMetadata, pk } = this.currentBook;
      if (
        this.lazyImportMetadata &&
        !hasMetadata &&
        this.lazyImportedPk !== pk
      ) {
        this.lazyImportedPk = pk;
        this.lazyImport({ collection: "comics", ids: [pk] });
      }
      this.setSettingsDrawerOpen(false);
      this.tagsDialogRequested = true;
    },
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  #readerComicActions {
    background-color: rgb(var(--v-theme-background));
  }

  .comicListsItemOn :deep(.v-list-item__prepend .v-icon) {
    color: rgb(var(--v-theme-primary));
    opacity: 1;
  }
}
</style>
