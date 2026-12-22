<template>
  <div class="arcSelectBox" :title="tooltip">
    <!--
      The tooltip is on a box around the select: Vuetify gives a select's
      title to its inner input, which the pointer passes through, as it does
      the whole select when disabled.
    -->
    <ToolbarSelect
      :model-value="arc"
      class="arcSelect"
      :select-label="label"
      hide-label
      :items="items"
      :disabled="!items || items.length <= 1"
      @update:model-value="onUpdate"
    >
      <template #prepend-item>
        <v-list-subheader class="arcMenuHeader">{{ label }}</v-list-subheader>
      </template>
      <!--
        Vuetify 4: ``#item`` slot scope is ``{ internalItem, props }``;
        the custom ``prependIcon`` / ``subtitle`` / ``appendIcon`` fields
        attached to each entry by the ``items`` computed below come off
        ``internalItem.raw``. Pre-V4 the slot exposed the raw object
        directly so ``item.prependIcon`` worked; after the upgrade those
        reads silently resolved to ``undefined``.
      -->
      <template #item="{ internalItem, props }">
        <v-list-item
          v-bind="props"
          density="compact"
          variant="plain"
          :prepend-icon="internalItem.raw.prependIcon"
          :subtitle="internalItem.raw.subtitle"
          :append-icon="internalItem.raw.appendIcon"
        />
      </template>
      <template #selection="{ props }">
        <v-icon
          :icon="prependIcon(arc.collection)"
          size="large"
          v-bind="props"
          class="arcSelectIcon"
        />
        <span id="arcPos"> {{ arc.index }} / {{ arc.count }} </span>
      </template>
    </ToolbarSelect>
  </div>
</template>
<script>
import {
  mdiBookMultiple,
  mdiBookshelf,
  mdiCheck,
  mdiChessRook,
  mdiContentDuplicate,
  mdiFeather,
  mdiFolderOutline,
  mdiRedo,
} from "@mdi/js";
import { mapActions, mapState } from "pinia";

import { TOP_COLLECTION } from "@/choices/browser-map";
import ToolbarSelect from "@/components/toolbar-select.vue";
import { useReaderStore } from "@/stores/reader";

const ARC_ICONS = {
  arcs: mdiRedo,
  folders: mdiFolderOutline,
  publishers: mdiChessRook,
  imprints: mdiFeather,
  reprints: mdiContentDuplicate,
  series: mdiBookshelf,
  volumes: mdiBookMultiple,
};
/*
 * Subtitles otherwise come from the browse TOP_COLLECTION labels,
 * singularized. ``reprints`` is a reader-only reading order with no
 * browse collection, so it has no label there to singularize — and
 * slicing ``undefined`` used to throw.
 */
const ARC_SUBTITLES = {
  reprints: "Reprints",
};

export default {
  name: "ReaderArcSelect",
  components: {
    ToolbarSelect,
  },
  data() {
    return {
      label: "Reading Order",
    };
  },
  computed: {
    ...mapState(useReaderStore, {
      arc: (state) => state.arc,
      arcs: (state) => state.arcs,
    }),
    items() {
      const items = [];
      if (!this.arcs) {
        return items;
      }
      for (const [collection, arcIdsInfo] of Object.entries(this.arcs)) {
        for (const [ids, arcInfo] of Object.entries(arcIdsInfo)) {
          let subtitle = Reflect.get(ARC_SUBTITLES, collection);
          if (!subtitle) {
            subtitle = Reflect.get(TOP_COLLECTION, collection);
            if (collection !== "series") {
              subtitle = subtitle.slice(0, -1);
            }
          }
          const prependIcon = Reflect.get(ARC_ICONS, collection);
          const appendIcon =
            collection === this.arc?.collection && ids == this.arc?.ids
              ? mdiCheck
              : "";
          const value = { collection, ids, prependIcon, ...arcInfo };
          const item = {
            collection,
            value,
            title: arcInfo.name,
            subtitle,
            prependIcon,
            appendIcon,
          };
          items.push(item);
        }
      }
      return items;
    },
    tooltip() {
      // Named in the words of the checked row.
      const item = this.items.find(({ appendIcon }) => appendIcon);
      if (!item) {
        return this.label;
      }
      const { title, subtitle } = item;
      const name = title ? `${title} (${subtitle})` : subtitle;
      return `${this.label}: ${name}`;
    },
    arcInfo() {
      if (!this.arcs || !this.arc) {
        return {};
      }
      const arcIdsInfo = this.arcs[this.arc?.collection];
      if (!arcIdsInfo) {
        return {};
      }
      return arcIdsInfo[this.arc?.ids];
    },
    arcIcon() {
      return ARC_ICONS[this.arc?.collection];
    },
  },
  methods: {
    ...mapActions(useReaderStore, ["loadBooks"]),
    onUpdate(item) {
      const arc = {
        collection: item.collection,
        ids: item.ids.split(",").map(Number),
      };
      this.loadBooks({ arc });
    },
    prependIcon(collection) {
      return Reflect.get(ARC_ICONS, collection);
    },
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  .arcSelectBox {
    display: flex;
  }

  .arcSelect {
    min-width: 79px;
  }

  /* As the bookmark menu's header, whose list is compact. */
  .arcMenuHeader {
    min-height: 32px;
    font-variant: small-caps;
    font-weight: bold;
    color: rgb(var(--v-theme-text-disabled));
  }

  #arcPos {
    height: 22.75px;
    padding-top: 4px;
    font-size: 16px;
    letter-spacing: -0.15em;
  }

  :deep(.v-select__selection) {
    color: rgb(var(--v-theme-text-secondary));
  }

  :deep(.v-select__selection .arcSelectIcon) {
    top: 4px;
    color: rgb(var(--v-theme-text-secondary));
  }

  :deep(.v-select__selection:hover) .arcSelectIcon {
    color: white;
  }

  :deep(.v-list-item__spacer) {
    max-width: 12px;
  }
}
</style>
