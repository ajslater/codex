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
          <!-- One row per source: its checkbox, and for a single comic an
             issue id field that tags that source by id. -->
          <v-checkbox-group
            v-model="sources"
            label="Sources"
            :hint="sourcesHint"
            :error-messages="sourcesError"
            persistent-hint
            density="compact"
            class="mt-4"
          >
            <OnlineTagSourceIdFields
              v-model="ids"
              v-model:invalid="idsInvalid"
              :sources="supportedSources"
              :disabled-sources="disabledSourceReasons"
              :show-fields="idTaggable"
              @submit="submit"
            >
              <template #row-prepend="{ source }">
                <v-checkbox
                  :value="source"
                  :label="itemFor(source).title"
                  :disabled="itemFor(source).disabled"
                  hide-details
                  density="compact"
                />
              </template>
            </OnlineTagSourceIdFields>
          </v-checkbox-group>
          <div
            v-if="idTaggable && existingOptions.length"
            class="existingIds mt-3"
          >
            <span class="existingIdsLabel">This comic's IDs:</span>
            <v-chip
              v-for="opt in existingOptions"
              :key="opt.value"
              class="existingIdChip"
              size="small"
              variant="outlined"
              @click="addId(opt)"
            >
              {{ opt.title }}
            </v-chip>
          </div>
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
import { tokenSource } from "@/components/online-tag/issue-ids";
import OnlineTagSourceIdFields from "@/components/online-tag/source-id-fields.vue";
import {
  sourceLabel,
  sourceShortLabel,
  SUPPORTED_SOURCES,
} from "@/components/online-tag/source-labels";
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
    OnlineTagSourceIdFields,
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
      idFieldsHint:
        "A source with an ID is fetched by it; the rest are searched.",
      supportedSources: SUPPORTED_SOURCES,
      // Pinned ids, as typed: {source: token}. Sent only for checked
      // sources, so unchecking a row keeps its text without using it.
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
      return [...this.sources].sort((a, b) => rank(a) - rank(b));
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
    sourcesHint() {
      return [
        this.idTaggable ? this.idFieldsHint : "",
        this.unconfiguredSourcesHint,
      ]
        .filter(Boolean)
        .join(" ");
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
      return this.searchDisabled ? ["Pick at least one source"] : [];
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
    // --- pinned ids -----------------------------------------------------
    existingOptions() {
      // Offer the comic's own Metron / Comic Vine issue identifiers as
      // one-click fills (``source:code``) so the operator can re-tag from a
      // known id without retyping it.
      const seen = new Set();
      const options = [];
      for (const row of this.identifiers) {
        if (!TAGGABLE_SOURCES.has(row.source) || !row.code) {
          continue;
        }
        if (row.type && !ISSUE_TYPES.has(row.type)) {
          continue;
        }
        const value = `${row.source}:${row.code}`;
        if (seen.has(value)) {
          continue;
        }
        seen.add(value);
        // A code that reads as its source's own on its own fills the field
        // bare; anything else keeps the prefix that says whose it is.
        const bare = tokenSource(row.code, row.source).source === row.source;
        options.push({
          value,
          source: row.source,
          fill: bare ? String(row.code) : value,
          title: `${row.displayName || row.source} ${row.code}`,
        });
      }
      return options;
    },
    pinnedIds() {
      // The checked sources' ids. The server rejects an id for a source
      // the run doesn't include, so an unchecked row's text stays unsent.
      const ids = {};
      if (!this.idTaggable) return ids;
      for (const source of this.activeSources) {
        const token = String(this.ids[source] ?? "").trim();
        if (token) ids[source] = token;
      }
      return ids;
    },
    anySelectedPinned() {
      return this.activeSources.some((s) => s in this.pinnedIds);
    },
    allSelectedPinned() {
      return (
        this.activeSources.length > 0 &&
        this.activeSources.every((s) => s in this.pinnedIds)
      );
    },
    searchControlsDisabled() {
      // A pinned id is unambiguous: nothing to match or prompt about.
      return this.allSelectedPinned;
    },
    // --- action button --------------------------------------------------
    actionLabel() {
      if (!this.anySelectedPinned) return "Search";
      return this.allSelectedPinned ? "Tag by ID" : "Tag by ID & Search";
    },
    searchDisabled() {
      return !this.sources.some((s) => this.enabledSources.has(s));
    },
    actionDisabled() {
      // An id no field can take says why in its field.
      return Boolean(
        this.allSourcesDisabled ||
        this.searchDisabled ||
        (this.idTaggable && this.idsInvalid),
      );
    },
    // --- search hints / estimates ---------------------------------------
    matchModeHint() {
      if (this.searchControlsDisabled) return this.pinnedControlsHint;
      return MATCH_MODE_HINTS[this.matchMode] || "";
    },
    effortHint() {
      if (this.searchControlsDisabled) return this.pinnedControlsHint;
      let hint = EFFORT_HINTS[this.effort] || "";
      // The request count is Comic Vine's alone; the effort-blind sources
      // cost the same whatever effort asks for, and the hint says so.
      if (this.activeSources.includes("comicvine")) {
        const requests = callsForSource("comicvine", this.effort);
        if (requests) hint = `${hint} ~${requests} Comic Vine requests/comic.`;
      }
      const blind = this.activeSources.filter((source) =>
        EFFORT_BLIND_SOURCES.has(source),
      );
      if (blind.length) {
        const names = SOURCE_NAME_AND_LIST.format(blind.map(sourceShortLabel));
        const verb = blind.length === 1 ? "ignores" : "ignore";
        hint = `${hint} ${names} ${verb} it.`;
      }
      return hint;
    },
    promptsModeHint() {
      if (this.searchControlsDisabled) return this.pinnedControlsHint;
      return PROMPTS_MODE_HINTS[this.promptsMode] || "";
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
      // A pinned source is one fetch, no search.
      const perSource = this.activeSources.map((s) =>
        s in this.pinnedIds ? 1 : callsForSource(s, this.effort),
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
      if (this.activeSources.length === 0) return "N/A";
      return formatDuration(this.estimatedMinutes);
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
      if (warnings.length === 0) return "";
      return `Will be rate-limited by: ${warnings.join(", ")}`;
    },
  },
  watch: {
    dialog(to) {
      if (to) {
        this.ids = {};
        this.initFromDefaults();
      }
    },
    ids(to, from) {
      // Entering an id in a row is reading as "use this source", so it
      // checks the row's box. Only rows whose text just changed: a row the
      // operator unchecked keeps its text and stays unchecked.
      const entered = Object.keys(to).filter(
        (source) =>
          to[source] !== from?.[source] &&
          String(to[source] ?? "").trim() &&
          this.enabledSources.has(source) &&
          !this.sources.includes(source),
      );
      if (entered.length) {
        this.sources = [...this.sources, ...entered];
      }
    },
  },
  methods: {
    ...mapActions(useAdminStore, ["loadTaggingDefaults"]),
    ...mapActions(useOnlineTagStore, ["startSession"]),
    itemFor(source) {
      return this.sourceItems.find((item) => item.value === source);
    },
    addId(option) {
      // A chip fills its source's field, which checks the row.
      this.ids = { ...this.ids, [option.source]: option.fill };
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
      if (this.allSelectedPinned) {
        message = "Tagging by ID started.";
      } else if (this.anySelectedPinned) {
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

.existingIds {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-bottom: 12px;
}

.existingIdsLabel {
  font-size: 0.85em;
  color: rgb(var(--v-theme-text-secondary));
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
