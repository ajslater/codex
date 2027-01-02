<template>
  <v-dialog v-model="dialog" fullscreen transition="dialog-bottom-transition">
    <template v-if="!noActivator" #activator="{ props: activatorProps }">
      <MetadataActivator
        v-bind="activatorProps"
        :book="book"
        :toolbar="toolbar"
        :size="size"
        :density="density"
      />
    </template>
    <CloseButton class="closeButton" title="Close Tags (esc)" @click="close" />
    <div v-if="showContainer" id="metadataContainer" @keyup.esc="close">
      <MetadataHeader
        :collection="book.collection"
        :multi-select="isMultiSelect"
        :book="book"
        :editing="editing"
        @edit-tags="editing = true"
        @online-tag-started="close"
      />
      <component
        :is="editPanelComponent"
        v-if="editing"
        :book="book"
        @cancel="editing = false"
        @saved="onSaved"
      />
      <MetadataBody v-else :book="book" />
    </div>
    <div v-else id="placeholderContainer">
      <div id="placeholderTitle">Tags Loading</div>
      <PlaceholderLoading
        :model-value="progress"
        :indeterminate="progress >= 100"
        class="placeholder"
      />
    </div>
  </v-dialog>
</template>

<script>
import { mapActions, mapState } from "pinia";
import { defineAsyncComponent } from "vue";

import CloseButton from "@/components/close-button.vue";
import MetadataActivator from "@/components/metadata/metadata-activator.vue";
import MetadataBody from "@/components/metadata/metadata-body.vue";
import MetadataHeader from "@/components/metadata/metadata-header.vue";
import PlaceholderLoading from "@/components/placeholder-loading.vue";
import { useAuthStore } from "@/stores/auth";
import { useMetadataStore } from "@/stores/metadata";
import { useReadingListsStore } from "@/stores/reading-lists";

/*
 * Progress circle
 * Can take 19 seconds for 22k children
 */
const CHILDREN_PER_SECOND = 1160;
const MIN_SECS = 0.05;
const UPDATE_INTERVAL = 250;

export default {
  name: "MetadataButton",
  components: {
    CloseButton,
    MetadataActivator,
    MetadataBody,
    MetadataHeader,
    PlaceholderLoading,
  },
  props: {
    book: {
      type: Object,
      required: true,
    },
    toolbar: {
      type: Boolean,
      default: false,
    },
    noActivator: {
      type: Boolean,
      default: false,
    },
    size: {
      type: String,
      default: undefined,
    },
    density: {
      type: String,
      default: undefined,
    },
  },
  emits: ["close"],
  data() {
    return {
      dialog: false,
      progress: 0,
      editing: false,
    };
  },
  computed: {
    ...mapState(useMetadataStore, {
      md: (state) => state.md,
    }),
    ...mapState(useAuthStore, ["isUserAdmin"]),
    ...mapState(useReadingListsStore, ["membershipVersion"]),
    editPanelComponent() {
      return this.editing
        ? defineAsyncComponent(
            () => import("@/components/metadata/edit-mode/edit-panel.vue"),
          )
        : null;
    },
    showContainer() {
      return this.md?.loaded || false;
    },
    children() {
      return this.book.childCount || 0;
    },
    isMultiSelect() {
      return this.noActivator && (this.book.ids?.length ?? 0) > 1;
    },
    metadataTarget() {
      return {
        collection: this.book.collection,
        pks: this.book.ids || [this.book.pk],
      };
    },
  },
  watch: {
    dialog(to) {
      if (to) {
        this.dialogOpened();
      } else {
        this.clearMetadata();
        if (this.noActivator) {
          this.$emit("close");
        }
      }
    },
    membershipVersion() {
      /*
       * The Reading Lists row lists what the server works out through
       * series and the other collections a list holds whole, so refetch
       * after a membership change. The current tags stay up
       * until the reply replaces them.
       */
      if (this.dialog && this.md) {
        this.loadMetadata(this.metadataTarget);
      }
    },
  },
  created() {
    if (this.noActivator) {
      this.dialog = true;
    }
  },
  beforeUnmount() {
    clearTimeout(this._progressTimer);
  },
  methods: {
    ...mapActions(useMetadataStore, ["clearMetadata", "loadMetadata"]),
    close() {
      this.editing = false;
      this.dialog = false;
    },
    onSaved() {
      this.close();
    },
    dialogOpened() {
      this.loadMetadata(this.metadataTarget);
      this.startProgress();
    },
    startProgress() {
      this.startTime = Date.now();
      this.estimatedMS =
        Math.max(MIN_SECS, this.children / CHILDREN_PER_SECOND) * 1000;
      this.updateProgress();
    },
    updateProgress() {
      const elapsed = Date.now() - this.startTime;
      this.progress = (elapsed / this.estimatedMS) * 100;
      if (this.progress >= 100 || this.md) {
        return;
      }
      /*
       * Stash the timer ID so ``beforeUnmount`` can clear it.
       * Without that, closing the dialog mid-progress lets the
       * chained setTimeout fire on a torn-down component, writing
       * ``this.progress`` and re-scheduling against null refs.
       */
      this._progressTimer = setTimeout(() => {
        this.updateProgress();
      }, UPDATE_INTERVAL);
    },
  },
};
</script>

<style scoped lang="scss">
@use "vuetify/styles/settings/variables" as vuetify;
@use "sass:map";

.closeButton {
  position: fixed;
  top: var(--codex-safe-top);
  right: var(--codex-safe-right);
  opacity: 0.5;
}

#metadataContainer {
  display: flex;
  flex-direction: column;
  max-width: 100vw;
  overflow-y: auto !important;
}

#placeholderContainer {
  min-height: 100%;
  min-width: 100%;
  text-align: center;
}

#placeholderTitle {
  font-size: xx-large;
  color: rgb(var(--v-theme-text-disabled));
}

#metadataContainer,
#placeholderContainer {
  padding-top: max(20px, var(--codex-safe-top));
  padding-left: max(20px, var(--codex-safe-left));
  padding-right: max(20px, var(--codex-safe-right));
  padding-bottom: max(20px, var(--codex-safe-bottom));
}

.placeholder {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
}

@media #{map.get(vuetify.$display-breakpoints, 'sm-and-down')} {
  #metadataContainer {
    font-size: 12px;
  }
}
</style>
