<template>
  <v-dialog v-model="dialog" max-width="500">
    <template #activator="{ props: activatorProps }">
      <v-btn v-bind="activatorProps" variant="tonal" :size="size">
        Tag Online
      </v-btn>
    </template>
    <v-card>
      <v-card-title>Online Tagging</v-card-title>
      <v-card-text>
        <div v-if="allSourcesDisabled" class="credentialWarning">
          No online source API keys configured.
          <router-link :to="{ name: 'admin-tagging' }">
            Configure in Admin &rarr; Tagging
          </router-link>
        </div>
        <template v-else>
          <!-- One row per source: its checkbox, and for a single comic a
             Search / By ID switch with the id's field on By ID. -->
          <OnlineTagSourceRows
            v-model:selected="sources"
            v-model:modes="modes"
            v-model:ids="ids"
            v-model:invalid="idsInvalid"
            :rows="supportedSources"
            :disabled-sources="disabledSourceReasons"
            :show-modes="idTaggable"
            label="Sources"
            :hint="unconfiguredSourcesHint"
            :error-messages="sourcesError"
            persistent-hint
            density="compact"
            class="mt-4"
            @submit="submit"
          />
          <v-checkbox
            v-if="multipleConfigured"
            v-model="mergeAllSources"
            label="Merge all sources"
            :hint="mergeAllSourcesHint"
            :disabled="!canMerge || searchControlsDisabled"
            persistent-hint
            density="compact"
            class="mt-3"
          />
          <v-select
            v-model="matchMode"
            :items="matchModeChoices"
            label="Match Mode"
            :hint="matchModeHint"
            :disabled="searchControlsDisabled"
            persistent-hint
            density="compact"
            class="mt-3"
          />
          <v-select
            v-model="effort"
            :items="effortChoices"
            label="Effort"
            :hint="effortHint"
            :disabled="searchControlsDisabled"
            persistent-hint
            density="compact"
            class="mt-3"
          />
          <v-select
            v-model="promptsMode"
            :items="promptsModeChoices"
            label="Prompts"
            :hint="promptsModeHint"
            :disabled="searchControlsDisabled"
            persistent-hint
            density="compact"
            class="mt-3"
          />
          <v-checkbox
            v-model="rename"
            label="Rename files to comicbox scheme"
            :hint="renameHint"
            persistent-hint
            density="compact"
            class="mt-3"
          />
          <div class="tagInfo">
            <div class="comicCount">
              {{ comicCount }} comic{{ comicCount === 1 ? "" : "s" }} to look up
            </div>
            <div v-if="rateLimitWarning" class="rateLimitWarning">
              {{ rateLimitWarning }}
            </div>
            <div class="timeEstimate">Estimated time: {{ timeEstimate }}</div>
            <div v-if="needConversion > 0" class="conversionWarning">
              <div>
                {{ needConversion }}
                comic{{ needConversion === 1 ? "" : "s" }} will be converted to
                CBZ.
              </div>
              <div class="conversionHelpText">
                Writing tags to CBR, CB7, or CBT archives converts them to CBZ.
                Enable this to delete the original file after conversion.
              </div>
              <v-checkbox
                v-model="deleteOriginal"
                label="Delete original files after conversion"
                hide-details
                density="compact"
                class="mt-2"
              />
            </div>
          </div>
        </template>
      </v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn variant="text" @click="dialog = false">Cancel</v-btn>
        <v-btn
          color="primary"
          variant="flat"
          :loading="working"
          :disabled="actionDisabled"
          @click="submit"
        >
          {{ actionLabel }}
        </v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

<script>
import { mapActions, mapState } from "pinia";

import { HTTP } from "@/api/v4/base";
import TAGGING_CHOICES from "@/choices/tagging-choices.json";
import TAGGING_ESTIMATE from "@/choices/tagging-estimate.json";
import { BY_ID, tokenSource } from "@/components/online-tag/issue-ids";
import {
  sourceLabel,
  sourceShortLabel,
  SUPPORTED_SOURCES,
} from "@/components/online-tag/source-labels";
import OnlineTagSourceRows from "@/components/online-tag/source-rows.vue";
import { useAdminStore } from "@/stores/admin";
import { useCommonStore } from "@/stores/common";
import { useOnlineTagStore } from "@/stores/online-tag";

// Match mode decides how a verdict is applied once the calls are spent,
// so it changes no request count. Effort is what buys calls, and only
// against Comic Vine: Metron and VerseDB spend the same whatever you ask.
const MATCH_MODE_HINTS = {
  ask: "Writes nothing on its own. Every match becomes a prompt to review, a clear Metron cover match first, so Prompts must be set to Ask.",
  careful:
    "Only accepts high-confidence, unambiguous matches and a clear Metron cover match. Defers anything uncertain for manual review.",
  auto: "Balances accuracy and speed. Accepts confident matches automatically and defers uncertain ones.",
  eager:
    "Accepts the best available match with minimal verification. Fastest, but least precise.",
};
const EFFORT_AUTO = "";
// What an unset effort spends on a run small enough not to be spared.
const EFFORT_AUTO_BUDGET = "balanced";
const EFFORT_HINTS = {
  [EFFORT_AUTO]:
    "Lets Codex pick. A large unattended run drops to Minimal so Comic Vine's hourly limit doesn't stretch it into hours; anything smaller is Balanced.",
  minimal:
    "Spends the fewest Comic Vine calls per comic. Fastest, and likeliest to miss a hard-to-find issue.",
  balanced: "Spends a bounded number of Comic Vine calls per comic.",
  thorough:
    "Searches Comic Vine without a call budget. Finds the most, and costs the most against the hourly limit.",
};
const PROMPTS_MODE_HINTS = {
  ask: "Pauses on ambiguous matches and asks you to choose the correct result.",
  never:
    "Skips all ambiguous matches without prompting. Unmatched comics are left unchanged.",
};

// Display names are UI copy (see source-labels); the per-source rates and
// per-comic request model derive from comicbox via tagging-estimate.json
// (build-choices), so the client estimate tracks the backend instead of
// hand-syncing constants.
const SOURCE_RATES = Object.fromEntries(
  Object.entries(TAGGING_ESTIMATE.sourceRates).map(([source, rate]) => [
    source,
    { ...rate, label: sourceLabel(source) },
  ]),
);

function callsForSource(source, effort) {
  // Unset is answered by comicbox once the run starts, so price it as
  // what it spends on a run it does not spare.
  const budget = effort === EFFORT_AUTO ? EFFORT_AUTO_BUDGET : effort;
  return (
    TAGGING_ESTIMATE.requestsPerComic[source]?.[budget] ||
    TAGGING_ESTIMATE.defaultRequestsPerComic
  );
}

// Only these sources support online id tagging: the ones the backend can
// drive (tagging choices) and this UI can describe. Other identifiers a
// comic carries aren't offered.
const TAGGABLE_SOURCES = Object.freeze(new Set(SUPPORTED_SOURCES));
const SOURCE_NAME_AND_LIST = new Intl.ListFormat("en", { type: "conjunction" });
// Sources that cost the same at every effort, so effort buys them nothing.
// Read off comicbox's pricing rather than named: Metron and VerseDB today.
const EFFORT_BLIND_SOURCES = Object.freeze(
  new Set(
    SUPPORTED_SOURCES.filter((source) => {
      const costs = Object.values(
        TAGGING_ESTIMATE.requestsPerComic[source] || {},
      );
      return costs.length > 0 && new Set(costs).size === 1;
    }),
  ),
);
// A comic's own issue identifier is stored with id_type "comic" — codex's
// IdentifierType.ISSUE value is the table name, not "issue". Accept that (and
// a bare "issue" defensively); skip non-issue types like publisher / series.
const ISSUE_TYPES = Object.freeze(new Set(["comic", "issue"]));

function formatDuration(minutes) {
  if (minutes < 1) return "under a minute";
  if (minutes < 60) {
    const m = Math.ceil(minutes);
    return `~${m} minute${m === 1 ? "" : "s"}`;
  }
  const h = Math.floor(minutes / 60);
  const m = Math.ceil(minutes % 60);
  if (m === 0) return `~${h} hour${h === 1 ? "" : "s"}`;
  return `~${h}h ${m}m`;
}

export default {
  name: "OnlineTagLauncherDialog",
  components: {
    OnlineTagSourceRows,
  },
  props: {
    book: {
      type: Object,
      required: true,
    },
    identifiers: {
      type: Array,
      default: () => [],
    },
    size: {
      type: String,
      default: "default",
    },
  },
  emits: ["started"],
  data() {
    return {
      dialog: false,
      working: false,
      matchModeChoices: TAGGING_CHOICES.matchMode,
      effortChoices: TAGGING_CHOICES.effort,
      promptsModeChoices: TAGGING_CHOICES.promptsMode,
      sources: [...SUPPORTED_SOURCES],
      matchMode: "auto",
      // Empty is Auto: comicbox picks, and may spare a large run.
      effort: "",
      promptsMode: "ask",
      mergeAllSources: false,
      mergeAllSourcesBaseHint:
        "Off: the highest-priority selected source that matches tags the comic and the rest are skipped. On: every selected source is queried and their results are merged, the higher-priority source winning where they disagree — but that roughly multiplies API calls by the number of sources, so it's slower and rate-limited sooner.",
      // A pinned source is always fetched, first-wins or not, so with every
      // selected source pinned their results merge no matter the setting.
      allPinnedMergeHint:
        "Always on when every selected source is tagged by ID — each pinned id is fetched and merged.",
      needConversion: 0,
      deleteOriginal: false,
      rename: false,
      renameHint:
        "Rename each tagged comic file to the comicbox scheme derived from its new tags.",
      pinnedControlsHint: "Not used when all sources are tagged by ID.",
      supportedSources: SUPPORTED_SOURCES,
      // {source: SEARCH | BY_ID}, for a single comic. A source not named
      // is searched.
      modes: {},
      // Issue ids, as typed: {source: token}. Sent only for a checked By ID
      // row, so switching to Search or unchecking keeps the text unused.
      ids: {},
      idsInvalid: false,
    };
  },
  computed: {
    ...mapState(useAdminStore, ["taggingDefaults"]),
    orderedSelectedSources() {
      // Checkbox v-model arrays append in click order; submit in the
      // admin-configured priority order instead, since source order is
      // priority: the first match wins, and when merging the first source
      // wins where sources disagree. Unlisted sources keep their relative
      // selection order after the listed ones.
      const priority = this.taggingDefaults?.defaultSources || [];
      const rank = (s) => {
        const index = priority.indexOf(s);
        return index === -1 ? priority.length : index;
      };
      return this.sources.toSorted((a, b) => rank(a) - rank(b));
    },
    configuredSources() {
      // The supported sources with a stored API key, in comicbox's order.
      const configured = new Set(this.taggingDefaults?.configuredSources || []);
      return SUPPORTED_SOURCES.filter((source) => configured.has(source));
    },
    multipleConfigured() {
      return this.configuredSources.length >= 2;
    },
    sourceItems() {
      return SUPPORTED_SOURCES.map((source) => ({
        title: sourceLabel(source),
        value: source,
        disabled: !this.configuredSources.includes(source),
      }));
    },
    unconfiguredSourcesHint() {
      // Why a source's checkbox is disabled, and where to fix it.
      const names = this.sourceItems
        .filter((s) => s.disabled)
        .map((s) => s.title);
      if (names.length === 0) return "";
      const verb = names.length === 1 ? "has" : "have";
      return `${SOURCE_NAME_AND_LIST.format(names)} ${verb} no API key. Add one in Admin → Tagging.`;
    },
    disabledSourceReasons() {
      // Why a source's id field is disabled, and why a token naming it
      // can't be moved there.
      return Object.fromEntries(
        this.sourceItems
          .filter((item) => item.disabled)
          .map((item) => [item.value, `${item.title} has no API key.`]),
      );
    },
    sourcesError() {
      // Why the action button is disabled.
      if (this.searchDisabled) return ["Pick at least one source"];
      const empty = this.emptyIdSources;
      if (empty.length === 0) return [];
      const names = SOURCE_NAME_AND_LIST.format(
        empty.map((id) => sourceLabel(id)),
      );
      const them = empty.length === 1 ? "it" : "them";
      return [`Enter an ID for ${names}, or switch ${them} to Search.`];
    },
    allSourcesDisabled() {
      return this.configuredSources.length === 0;
    },
    enabledSources() {
      // The sources that could run at all: credentials configured.
      return new Set(
        this.sourceItems.filter((s) => !s.disabled).map((s) => s.value),
      );
    },
    idTaggable() {
      // Pinning an id is per-issue: only when the selection is exactly one
      // comic. Search still works for any number of them.
      return (
        this.book?.collection === "comics" &&
        (this.book?.ids?.length ?? 0) === 1
      );
    },
    // --- issue ids ------------------------------------------------------
    storedIds() {
      // The comic's own issue id for each source that can use one,
      // {source: token}: the rows it fills, and starts on By ID.
      const ids = {};
      const identifiers = this.identifiers || [];
      for (const row of identifiers) {
        const { source, code } = row;
        if (
          !code ||
          !TAGGABLE_SOURCES.has(source) ||
          Object.hasOwn(ids, source)
        ) {
          continue;
        }
        if (row.type && !ISSUE_TYPES.has(row.type)) {
          continue;
        }
        // A code that reads as its source's own on its own fills the field
        // bare; anything else keeps the prefix that says whose it is.
        const isBare = tokenSource(code, source).source === source;
        ids[source] = isBare ? String(code) : `${source}:${code}`;
      }
      return ids;
    },
    byIdSources() {
      // The checked sources tagged by id. Only a single comic has modes.
      return this.idTaggable
        ? this.activeSources.filter((s) => this.modes[s] === BY_ID)
        : [];
    },
    emptyIdSources() {
      return this.byIdSources.filter(
        (source) => !String(this.ids[source] ?? "").trim(),
      );
    },
    pinnedIds() {
      // The By ID rows' ids. An unchecked or Search row's text stays unsent.
      const ids = {};
      for (const source of this.byIdSources) {
        const token = String(this.ids[source] ?? "").trim();
        if (token) ids[source] = token;
      }
      return ids;
    },
    anyById() {
      return this.byIdSources.length > 0;
    },
    allById() {
      return (
        this.activeSources.length > 0 &&
        this.byIdSources.length === this.activeSources.length
      );
    },
    searchControlsDisabled() {
      // An issue id is unambiguous: nothing to match or prompt about.
      return this.allById;
    },
    // --- action button --------------------------------------------------
    actionLabel() {
      if (!this.anyById) return "Search";
      return this.allById ? "Tag by ID" : "Tag by ID & Search";
    },
    searchDisabled() {
      return this.sources.every((s) => !this.enabledSources.has(s));
    },
    actionDisabled() {
      // An empty By ID row says why in the group, an id its row can't use
      // in its field.
      return Boolean(
        this.allSourcesDisabled ||
        this.searchDisabled ||
        this.emptyIdSources.length > 0 ||
        (this.idTaggable && this.idsInvalid),
      );
    },
    // --- search hints / estimates ---------------------------------------
    matchModeHint() {
      return this.searchControlsDisabled
        ? this.pinnedControlsHint
        : MATCH_MODE_HINTS[this.matchMode] || "";
    },
    effortHint() {
      if (this.searchControlsDisabled) return this.pinnedControlsHint;
      let hint = EFFORT_HINTS[this.effort] || "";
      // The request count is Comic Vine's alone; the effort-blind sources
      // cost the same whatever effort asks for, and the hint says so.
      if (this.activeSources.includes("comicvine")) {
        const requests = callsForSource("comicvine", this.effort);
        if (requests) hint += ` ~${requests} Comic Vine requests/comic.`;
      }
      const blind = this.activeSources.filter((source) =>
        EFFORT_BLIND_SOURCES.has(source),
      );
      if (blind.length > 0) {
        const names = SOURCE_NAME_AND_LIST.format(
          blind.map((id) => sourceShortLabel(id)),
        );
        const verb = blind.length === 1 ? "ignores" : "ignore";
        hint += ` ${names} ${verb} it.`;
      }
      return hint;
    },
    promptsModeHint() {
      return this.searchControlsDisabled
        ? this.pinnedControlsHint
        : PROMPTS_MODE_HINTS[this.promptsMode] || "";
    },
    comicCount() {
      return this.book.childCount || 1;
    },
    activeSources() {
      return this.sources.filter((s) => this.enabledSources.has(s));
    },
    canMerge() {
      // Nothing to merge with fewer than two sources selected.
      return this.activeSources.length >= 2;
    },
    mergeAllSourcesHint() {
      return this.searchControlsDisabled
        ? this.allPinnedMergeHint
        : this.mergeAllSourcesBaseHint;
    },
    totalCalls() {
      // Per-comic API calls are counted per source. Merge mode queries every
      // active source per comic (sum); first-match-wins stops at the first
      // source that answers, so bill the costliest single source. Keep this in
      // sync with estimate_seconds in codex/librarian/onlinetag/estimate.py.
      // A source tagged by id is one fetch, no search.
      const perSource = this.activeSources.map((s) =>
        this.byIdSources.includes(s) ? 1 : callsForSource(s, this.effort),
      );
      if (perSource.length === 0) return 0;
      const callsPerComic = this.mergeAllSources
        ? perSource.reduce((sum, n) => sum + n, 0)
        : Math.max(...perSource);
      return this.comicCount * callsPerComic;
    },
    slowestRate() {
      let minRate = Infinity;
      for (const src of this.activeSources) {
        const rate = SOURCE_RATES[src];
        if (rate && rate.perMinute < minRate) {
          minRate = rate.perMinute;
        }
      }
      return minRate === Infinity ? 10 : minRate;
    },
    estimatedMinutes() {
      return this.totalCalls / this.slowestRate;
    },
    timeEstimate() {
      return this.activeSources.length === 0
        ? "N/A"
        : formatDuration(this.estimatedMinutes);
    },
    rateLimitWarning() {
      if (this.activeSources.length === 0) return "";
      const warnings = [];
      for (const src of this.activeSources) {
        const rate = SOURCE_RATES[src];
        if (!rate) continue;
        if (rate.perDay && this.totalCalls > rate.perDay) {
          warnings.push(`${rate.label} (${rate.perDay}/day limit)`);
        } else if (this.totalCalls > rate.perHour) {
          warnings.push(`${rate.label} (${rate.perHour}/hr limit)`);
        } else if (this.totalCalls > rate.perMinute) {
          warnings.push(`${rate.label} (${rate.perMinute}/min limit)`);
        }
      }
      return warnings.length === 0
        ? ""
        : `Will be rate-limited by: ${warnings.join(", ")}`;
    },
  },
  watch: {
    dialog(to) {
      if (!to) {
        return;
      }

      this.ids = {};
      this.modes = {};
      this.prefillStoredIds();
      this.initFromDefaults();
    },
    storedIds() {
      // The comic's tags can arrive after the dialog opened.
      if (this.dialog) this.prefillStoredIds();
    },
  },
  methods: {
    ...mapActions(useAdminStore, ["loadTaggingDefaults"]),
    ...mapActions(useOnlineTagStore, ["startSession"]),
    prefillStoredIds() {
      // Each stored id fills its row's empty field and puts the row on By
      // ID. Whether the row is checked stays the admin default's call.
      const ids = { ...this.ids };
      const modes = { ...this.modes };
      for (const [source, token] of Object.entries(this.storedIds)) {
        if (String(ids[source] ?? "").trim()) continue;
        ids[source] = token;
        modes[source] = BY_ID;
      }
      this.ids = ids;
      this.modes = modes;
    },
    async initFromDefaults() {
      await this.loadTaggingDefaults();
      if (this.taggingDefaults) {
        const defaults = this.taggingDefaults.defaultSources || [];
        this.sources = defaults.filter((s) => this.enabledSources.has(s));
        this.matchMode =
          this.taggingDefaults.defaultMatchMode || this.matchMode;
        this.effort = this.taggingDefaults.defaultEffort ?? this.effort;
        this.promptsMode =
          this.taggingDefaults.defaultPromptsMode || this.promptsMode;
        this.mergeAllSources = Boolean(this.taggingDefaults.mergeAllSources);
        this.rename = Boolean(this.taggingDefaults.renameFiles);
      }
      const pks = this.book.ids || [this.book.pk];
      try {
        const response = await HTTP.post("/admin/tag-write/preflight", {
          collection: this.book.collection,
          pks: pks.map(String),
          formats: this.taggingDefaults?.defaultFormats || ["COMIC_INFO"],
        });
        this.needConversion = response.data.needConversion || 0;
        this.deleteOriginal = response.data.deleteOriginal || false;
      } catch {
        this.needConversion = 0;
      }
    },
    startedMessage(skipped) {
      let message = "Online tagging started.";
      if (this.allById) {
        message = "Tagging by ID started.";
      } else if (this.anyById) {
        message = "Tagging by ID & search started.";
      }
      if (skipped > 0) {
        message += ` ${skipped} comic${skipped === 1 ? "" : "s"} in read-only libraries skipped.`;
      }
      return message;
    },
    async submit() {
      if (this.actionDisabled) {
        return;
      }
      this.working = true;
      const pks = this.book.ids || [this.book.pk];
      try {
        const data = await this.startSession({
          collection: this.book.collection,
          pks,
          sources: this.orderedSelectedSources,
          mode: this.matchMode,
          effort: this.effort,
          promptsMode: this.promptsMode,
          deleteOriginal: this.deleteOriginal,
          mergeAllSources: this.mergeAllSources && this.canMerge,
          rename: this.rename,
          ids: this.pinnedIds,
          // One comic's rows say how to use every source, so a Search row
          // searches even where the comic has that source's id.
          rematch: this.idTaggable,
        });
        useCommonStore().setSuccess(this.startedMessage(data?.skipped || 0));
        this.dialog = false;
        this.$emit("started");
      } catch (error) {
        useCommonStore().setErrorNotice(error);
      } finally {
        this.working = false;
      }
    },
  },
};
</script>

<style scoped lang="scss">
.credentialWarning {
  font-size: 0.85em;
  color: rgb(var(--v-theme-warning));
  padding: 8px 0 0;
}

.tagInfo {
  margin-top: 16px;
  font-size: 0.85em;
  color: rgb(var(--v-theme-text-secondary));
}

.comicCount {
  font-weight: 500;
}

.rateLimitWarning {
  color: rgb(var(--v-theme-warning));
  padding: 4px 0;
}

.timeEstimate {
  padding-top: 2px;
}

.conversionWarning {
  margin-top: 8px;
  padding: 8px;
  border-radius: 4px;
  background-color: rgba(var(--v-theme-warning), 0.1);
}

.conversionHelpText {
  font-size: 0.85em;
  color: rgb(var(--v-theme-text-secondary));
  margin-top: 4px;
}
</style>
