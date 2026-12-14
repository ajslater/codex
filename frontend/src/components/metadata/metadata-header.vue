<template>
  <header id="metadataHeader">
    <MetadataText
      v-if="search"
      id="search"
      :value="search"
      label="Search Query"
      :highlight="true"
    />
    <MetadataBookCover
      id="metadataBookCover"
      :collection="collection"
      :force-generic-cover="multiSelect"
    />
    <section
      v-if="!multiSelect && md.seriesList?.length === 1"
      id="seriesHeader"
    >
      <div id="seriesRow" class="inlineRow">
        <MetadataText
          id="series"
          :key="md.seriesList[0].ids"
          :value="md.seriesList[0]"
          collection="series"
          :highlight="'series' === md.collection"
        />
        <MetadataText
          v-if="md.volumeList?.length === 1"
          id="volume"
          :key="md.volumeList[0].ids"
          :value="md.volumeList[0]"
          collection="volumes"
          :highlight="'volumes' === md.collection"
        />
        <MetadataText :value="seriesVolumeCount" class="subdued" />
        <MetadataText
          id="issue"
          :value="formattedIssueNumber"
          collection="comics"
          :highlight="'comics' === md.collection"
        />
        <MetadataText :value="volumeIssueCount" class="subdued" />
      </div>
      <div v-if="seriesFacts" id="seriesFactsRow" class="subdued">
        {{ seriesFacts }}
      </div>
    </section>
    <span v-if="!multiSelect && md.name" id="titleRow">
      {{ collectionTitle }} {{ md.name }}
    </span>
    <MetadataTags
      v-if="!multiSelect && md.seriesList?.length > 1"
      id="seriesTags"
      class="groupTags"
      label="Series"
      :values="md.seriesList"
      filter="series"
    />
    <div>
      <MetadataTags
        v-if="!multiSelect && md.volumeList?.length > 1"
        id="volumeTags"
        class="groupTags"
        label="Volumes"
        :values="md.volumeList"
        filter="volumes"
      />
    </div>
    <div
      v-if="!multiSelect && md.publisherList?.length === 1"
      id="publisherRow"
      class="inlineRow"
    >
      <MetadataText
        id="publisher"
        :key="md.publisherList[0].ids"
        collection="publishers"
        :highlight="'publishers' === md.collection"
        :value="md.publisherList[0]"
      />
      <MetadataText
        v-if="md.imprintList?.length === 1"
        id="imprint"
        :key="md.imprintList[0].ids"
        collection="imprints"
        :highlight="'imprints' === md.collection"
        :value="md.imprintList[0]"
      />
    </div>
    <MetadataTags
      v-if="!multiSelect && md.publisherList?.length > 1"
      id="publisherTags"
      class="groupTags"
      label="Publishers"
      :values="md.publisherList"
      filter="publishers"
    />
    <MetadataTags
      v-if="!multiSelect && md.imprintList?.length > 1"
      id="imprintTags"
      class="groupTags"
      label="Imprints"
      :values="md.imprintList"
      filter="imprints"
    />
    <div
      v-if="pages || md.year || md.month || md.day"
      id="pageDateRow"
      class="inlineRow"
    >
      <MetadataText :value="pages" />
      <MetadataText v-if="!multiSelect" :value="date" class="datePicker" />
    </div>
  </header>
  <MetadataControls
    v-if="!editing"
    id="controls"
    :collection="collection"
    :book="book"
    @edit-tags="$emit('editTags')"
    @online-tag-started="$emit('onlineTagStarted')"
  />
</template>

<script>
import { mapState } from "pinia";
import prettyBytes from "pretty-bytes";

import { formattedIssue, formattedYearRange } from "@/comic-name";
import MetadataControls from "@/components/metadata/metadata-controls.vue";
import MetadataBookCover from "@/components/metadata/metadata-cover.vue";
import MetadataTags from "@/components/metadata/metadata-tags.vue";
import MetadataText from "@/components/metadata/metadata-text.vue";
import { NUMBER_FORMAT } from "@/datetime";
import { getReaderRoute } from "@/route";
import { useBrowserStore } from "@/stores/browser";
import { useMetadataStore } from "@/stores/metadata";

export default {
  name: "MetadataHeader",
  components: {
    MetadataBookCover,
    MetadataControls,
    MetadataTags,
    MetadataText,
  },
  props: {
    collection: {
      type: String,
      required: true,
    },
    multiSelect: {
      type: Boolean,
      default: false,
    },
    book: {
      type: Object,
      default: null,
    },
    editing: {
      type: Boolean,
      default: false,
    },
  },
  emits: ["editTags", "onlineTagStarted"],
  computed: {
    ...mapState(useBrowserStore, {
      importMetadata: (state) => state.page?.adminFlags?.importMetadata,
      search: (state) => state.settings.search,
    }),
    ...mapState(useMetadataStore, {
      md: (state) => state.md,
    }),
    collectionTitle() {
      return this.md.collectionTitle ? `${this.md.collectionTitle}:` : "";
    },
    date() {
      if (!this.md.year && !this.md.month && !this.md.day) {
        return "";
      }
      // Comic months count from 1, `Date` months from 0.
      const date = new Date(
        this.md.year || 1970,
        (this.md.month || 1) - 1,
        this.md.day || 1,
      );
      const options = {};
      if (this.md.year) {
        options.year = "numeric";
      }
      if (this.md.month) {
        options.month = this.$vuetify.display.smAndDown ? "short" : "long";
      }
      if (this.md.day) {
        options.day = "numeric";
      }
      return date.toLocaleDateString("default", options);
    },
    readerRoute() {
      return this.md?.ids ? getReaderRoute(this.md, this.importMetadata) : {};
    },
    formattedIssueNumber() {
      if (!this.md) {
        return "Unknown";
      }
      if (
        (this.md.issueNumber === null || this.md.issueNumber === undefined) &&
        !this.md.issueSuffix
      ) {
        // comic-name.formattedIssue() shows 0 for null issue.
        return;
      }
      return "#" + formattedIssue(this.md);
    },
    pages() {
      let pages = "";
      if (!this.md) {
        return pages;
      }
      if (this.md.page !== undefined) {
        /*
         * Show if any bookmark at all.
         * +1 to page for math with pageCount
         */
        const humanBookmark = NUMBER_FORMAT.format(this.md.page + 1);
        pages += this.$vuetify.display.smAndDown
          ? `${humanBookmark} / `
          : `Read ${humanBookmark} of `;
      }
      const humanPages = NUMBER_FORMAT.format(this.md.pageCount);
      pages += `${humanPages} page`;
      if (this.md.pageCount !== 1) {
        pages += "s";
      }
      if (this.$vuetify.display.smAndUp && this.md.progress > 0) {
        pages += ` (${Math.round(this.md.progress)}%)`;
      }
      return pages;
    },
    size() {
      return this?.md?.size > 0 ? prettyBytes(this.md.size) : 0;
    },
    fileType() {
      return this?.md?.fileType || "Unknown";
    },
    seriesYears() {
      return formattedYearRange(this.md.seriesStartYear, this.md.seriesEndYear);
    },
    seriesFacts() {
      return [this.seriesYears, this.md.seriesStatus]
        .filter(Boolean)
        .join(" · ");
    },
    seriesVolumeCount() {
      const count = this.md.seriesVolumeCount;
      if (!count) return "";
      return `of ${count}`;
    },
    volumeIssueCount() {
      const count = this.md.volumeIssueCount;
      return count ? `/ ${count}` : "";
    },
  },
};
</script>

<style scoped lang="scss">
@use "vuetify/styles/settings/variables" as vuetify;
@use "sass:map";

/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  #metadataHeader {
    height: fit-content;
    max-width: 100vw;
  }

  #search {
    width: 100%;
    margin-bottom: 10px;
  }

  #metadataBookCover {
    float: left;
    margin-right: 15px;
  }

  .inlineRow,
  .inlineRow > * {
    display: inline-flex;
  }

  #seriesRow {
    flex-wrap: wrap;
    margin-top: -10px;
    font-size: xx-large;
  }

  #seriesRow :deep(.text:first-child),
  #publisherRow :deep(.text:first-child),
  #pageDateRow :deep(.text:first-child) {
    padding-left: 0px;
  }

  #seriesRow * {
    padding-top: 0px;
  }

  #titleRow,
  #seriesFactsRow {
    font-size: large;
  }

  .subdued {
    color: rgb(var(--v-theme-text-disabled));
  }

  #pageDateRow {
    display: block;
    font-size: smaller;
  }

  #controls {
    margin-top: 16px;
  }

  @media #{map.get(vuetify.$display-breakpoints, 'sm-and-down')} {
    #metadataBookCover {
      margin-right: 10px;
    }

    #seriesRow {
      margin-top: 0px;
      font-size: large;
    }

    #titleRow,
    #seriesFactsRow {
      font-size: x-small;
    }
  }
}
</style>
