<template>
  <section v-if="details" class="mdSection readingListDetails">
    <div class="detailsHeadline">
      <span v-if="typeLabel" class="detailsType">{{ typeLabel }}</span>
      <span v-if="years" class="detailsYears">{{ years }}</span>
      <span v-if="details.personal" class="detailsPersonal">Your list</span>
    </div>
    <p class="detailsCoverage">{{ coverage }}</p>
    <MetadataText :value="details.description" :max-height="100" />
    <table class="detailsTable">
      <tbody>
        <tr v-if="details.sources.length > 0">
          <td class="key">Sources</td>
          <td>
            <span
              v-for="(source, index) in details.sources"
              :key="index"
              class="detailsSource"
            >
              {{ source.label }}
              <template v-if="source.attribution">
                ·
                <a
                  v-if="source.attributionUrl"
                  :href="source.attributionUrl"
                  target="_blank"
                  rel="noreferrer noopener"
                  >{{ source.attribution.toUpperCase() }}</a
                >
                <span v-else>{{ source.attribution.toUpperCase() }}</span>
              </template>
            </span>
          </td>
        </tr>
        <tr v-for="neighbour in neighbours" :key="neighbour.label">
          <td class="key">{{ neighbour.label }}</td>
          <td>
            <a
              v-if="neighbour.pk"
              href="#"
              @click.prevent="open(neighbour.pk)"
              >{{ neighbour.name }}</a
            >
            <span v-else>{{ neighbour.name }} (not in the library)</span>
          </td>
        </tr>
      </tbody>
    </table>
    <div class="detailsActions">
      <v-btn
        variant="tonal"
        size="small"
        :disabled="!details.continue"
        @click="continueReading(details.pk)"
      >
        Continue Reading
      </v-btn>
      <v-menu>
        <template #activator="{ props }">
          <v-btn v-bind="props" variant="text" size="small">Export</v-btn>
        </template>
        <v-list density="compact">
          <ReadingListExportMenu :pk="details.pk" />
          <ReadingListExportMenu
            v-if="details.missing"
            :pk="details.pk"
            missing
          />
        </v-list>
      </v-menu>
      <!-- In words: a title never shows on a disabled button. -->
      <span v-if="!details.continue" class="detailsHint">
        {{ continueHint }}
      </span>
    </div>
  </section>
</template>

<script>
import { mapActions, mapState } from "pinia";

import MetadataText from "@/components/metadata/metadata-text.vue";
import ReadingListExportMenu from "@/components/reading-list-export-menu.vue";
import { useBrowserStore } from "@/stores/browser";
import { useMetadataStore } from "@/stores/metadata";
import { listTypeLabel, useReadingListsStore } from "@/stores/reading-lists";

const ARCS = "arcs";

/*
 * One reading list's own details, when the metadata dialog shows a list:
 * what it is, how much of it is here and read, where it came from, the
 * lists around it, Continue Reading and Export, Export Missing too.
 */
export default {
  name: "MetadataReadingListDetails",
  components: { MetadataText, ReadingListExportMenu },
  data() {
    return {
      // Why there is nowhere to continue, by the details' continueBlocked.
      CONTINUE_HINTS: Object.freeze({
        all_read:
          "Every issue of this list the library has is read. Mark one unread to read it again.",
        filtered:
          "The browser's filters hide every unread issue of this list. Clear them to continue.",
        none_in_library:
          "No issue of this list is in the library. Continue Reading opens once one is imported.",
      }),
    };
  },
  computed: {
    ...mapState(useMetadataStore, {
      details: (state) => state.md?.readingListDetails,
    }),
    typeLabel() {
      return listTypeLabel(this.details?.listType);
    },
    continueHint() {
      return this.CONTINUE_HINTS[this.details?.continueBlocked] || "";
    },
    years() {
      const { startYear, endYear } = this.details || {};
      if (!startYear) return "";
      return endYear && endYear !== startYear
        ? `${startYear}–${endYear}`
        : String(startYear);
    },
    neighbours() {
      // The lists before and after this one: links when the library has them.
      const { previous, next } = this.details || {};
      return [
        previous && { ...previous, label: "Before" },
        next && { ...next, label: "After" },
      ].filter(Boolean);
    },
    coverage() {
      const { inLibrary, total, read } = this.details;
      return `${inLibrary} of ${total} in the library, ${read} read`;
    },
  },
  methods: {
    ...mapActions(useBrowserStore, ["routeWithSettings"]),
    ...mapActions(useReadingListsStore, ["continueReading"]),
    open(pk) {
      const route = {
        name: "browser",
        params: { collection: ARCS, pks: String(pk), page: 1 },
      };
      this.routeWithSettings({ topCollection: ARCS }, route);
    },
  },
};
</script>

<style scoped lang="scss">
@use "./table";

@layer codex-components {
  .detailsHeadline {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    color: rgb(var(--v-theme-text-secondary));
  }

  .detailsType {
    font-weight: bold;
  }

  .detailsCoverage {
    margin: 4px 0;
  }

  .detailsSource + .detailsSource::before {
    content: " + ";
  }

  .detailsActions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
    margin-top: 8px;
  }

  .detailsHint {
    flex-basis: 100%;
    order: 1;
    font-size: 12px;
    color: rgb(var(--v-theme-text-secondary));
  }
}
</style>
