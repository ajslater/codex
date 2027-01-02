<template>
  <v-btn
    aria-label="tags"
    class="tagButton cardControlButton"
    :variant="variant"
    :icon="mdiTagOutline"
    :size="size"
    :density="density"
    title="Tags"
    @mouseenter="onMouseEnter"
    @click.prevent
  />
</template>
<script>
import { mdiTagOutline } from "@mdi/js";
import { mapActions, mapState } from "pinia";

import { useAuthStore } from "../../stores/auth";
import { useMetadataStore } from "../../stores/metadata";

export default {
  name: "MetadataActivator",
  props: {
    book: { type: Object, required: true },
    toolbar: { type: Boolean, require: true },
    size: { type: String, default: undefined },
    density: { type: String, default: undefined },
  },
  data() {
    return {
      mdiTagOutline,
      lazyImportStarted: false,
    };
  },
  computed: {
    ...mapState(useAuthStore, {
      stateLazyImportEnabled: (state) => state.adminFlags?.lazyImportMetadata,
    }),
    lazyImportEnabled() {
      return (
        this.stateLazyImportEnabled &&
        this.book &&
        this.book.collection === "comics" &&
        !this.book.hasMetadata &&
        !this.lazyImportStarted
      );
    },
    variant() {
      return this.toolbar ? "plain" : "text";
    },
  },
  methods: {
    ...mapActions(useMetadataStore, ["lazyImport"]),
    async onMouseEnter() {
      if (!this.lazyImportEnabled) {
        return;
      }

      const ids = this.book.ids || [this.book.pk];
      try {
        await this.lazyImport({ collection: this.book.collection, ids });
        this.lazyImportStarted = true;
      } catch (error) {
        console.warn(error);
      }
    },
  },
};
</script>
