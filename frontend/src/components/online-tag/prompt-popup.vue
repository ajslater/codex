<template>
  <v-dialog v-model="promptDialogOpen" max-width="900">
    <v-card>
      <!-- Vuetify's .v-card-title is nowrap + overflow:hidden, so as a
         flex container it clips its last child: the buttons cannot
         shrink below their content and the title will not yield.
         ``text-truncate`` makes the title the elastic one (and gives it
         min-width:0), ``flex-shrink-0`` pins the buttons. -->
      <v-card-title class="d-flex justify-space-between align-center">
        <span class="flex-grow-1 text-truncate">{{ title }}</span>
        <div class="flex-shrink-0">
          <v-btn
            variant="text"
            size="small"
            :title="closeHint"
            @click="promptDialogOpen = false"
          >
            {{ dismissLabel }}
          </v-btn>
          <v-btn
            variant="text"
            size="small"
            :disabled="!pendingPrompts.length"
            @click="skipAll"
          >
            Skip All
          </v-btn>
          <v-btn variant="text" size="small" @click="pause"> Pause </v-btn>
        </div>
      </v-card-title>
      <v-card-text>
        <v-expansion-panels v-if="pendingPrompts.length" v-model="openPanel">
          <v-expansion-panel
            v-for="prompt in pendingPrompts"
            :key="promptKey(prompt)"
          >
            <!-- The title is the file under review; the tint sets it
               apart from the candidate matches listed under it. -->
            <v-expansion-panel-title class="promptFileTitle">
              <div class="promptHeader">
                <!-- The file's own cover, to compare the candidates against.
                   Absent (undefined) from an older backend: no cover. -->
                <FileCoverThumb
                  v-if="prompt.fileCover !== undefined"
                  :file-cover="prompt.fileCover"
                />
                <div class="promptTitle">
                  <div class="promptPath">
                    {{ promptFilename(prompt.path) }}
                  </div>
                  <div class="promptMeta">
                    <v-chip size="x-small">{{
                      sourceLabel(prompt.source)
                    }}</v-chip>
                    <v-chip size="x-small" class="ml-1">
                      {{ prompt.candidates.length }} candidates
                    </v-chip>
                    <!-- One question is asked per series, so a pick usually
                     writes more than the comic it names. Say how many. -->
                    <v-chip
                      v-if="coveredCount(prompt) > 1"
                      size="x-small"
                      class="ml-1"
                      color="primary"
                    >
                      + {{ coveredCount(prompt) - 1 }} more of this series
                    </v-chip>
                  </div>
                  <!-- A later source wrote the comic anyway. It still needs
                     review: the sources' data don't overlap. -->
                  <div v-if="taggedNote(prompt)" class="promptTagged">
                    {{ taggedNote(prompt) }}
                  </div>
                </div>
              </div>
            </v-expansion-panel-title>
            <v-expansion-panel-text>
              <CandidateRow
                v-for="(candidate, idx) in prompt.candidates"
                :key="idx"
                :candidate="candidate"
                @pick="pick(prompt, idx)"
              />
              <div v-if="coveredCount(prompt) > 1" class="promptCovers">
                Applies to {{ coveredCount(prompt) }} comics:
                {{ coveredNames(prompt) }}
              </div>
              <!-- None of the candidates is right: the admin enters the
                 issue by id or URL beside its source. -->
              <section v-if="idSources(prompt).length" class="promptById">
                <div class="promptByIdTitle">{{ byIdTitle }}</div>
                <div class="promptByIdHint">
                  {{ byIdHint }}
                  <template v-if="coveredCount(prompt) > 1">
                    {{ byIdOneComicNote(prompt) }}
                  </template>
                </div>
                <OnlineTagSourceIdFields
                  :model-value="enteredIds[promptKey(prompt)] || {}"
                  :sources="idSources(prompt)"
                  :disabled-sources="unconfiguredReasons"
                  :invalid="Boolean(idsInvalid[promptKey(prompt)])"
                  @update:model-value="setEnteredIds(prompt, $event)"
                  @update:invalid="setIdsInvalid(prompt, $event)"
                  @submit="tagById(prompt)"
                />
                <div
                  v-if="byIdErrors[promptKey(prompt)]"
                  class="promptByIdError"
                >
                  {{ byIdErrors[promptKey(prompt)] }}
                </div>
              </section>
              <div class="promptActions">
                <v-btn
                  v-if="idSources(prompt).length"
                  variant="text"
                  size="small"
                  :disabled="!canTagById(prompt)"
                  :loading="submittingKey === promptKey(prompt)"
                  @click="tagById(prompt)"
                >
                  Tag by ID
                </v-btn>
                <v-btn variant="text" size="small" @click="skip(prompt)">
                  Skip
                </v-btn>
              </div>
            </v-expansion-panel-text>
          </v-expansion-panel>
        </v-expansion-panels>
        <div v-else class="text-center pa-4">No matches need review.</div>
      </v-card-text>
    </v-card>
  </v-dialog>
</template>

<script>
import { mapActions, mapState, mapWritableState } from "pinia";

import CandidateRow from "@/components/online-tag/candidate-row.vue";
import FileCoverThumb from "@/components/online-tag/file-cover-thumb.vue";
import OnlineTagSourceIdFields from "@/components/online-tag/source-id-fields.vue";
import {
  SUPPORTED_SOURCES,
  sourceLabel,
} from "@/components/online-tag/source-labels";
import { useAdminStore } from "@/stores/admin";
import { getErrors } from "@/stores/common";
import {
  promptComics,
  promptKey,
  useOnlineTagStore,
} from "@/stores/online-tag";

// How many filenames a prompt lists before it stops naming them.
const NAMED_COMICS = 3;
const SOURCE_LIST = new Intl.ListFormat("en", { type: "conjunction" });

export default {
  name: "OnlineTagPromptPopup",
  components: {
    CandidateRow,
    FileCoverThumb,
    OnlineTagSourceIdFields,
  },
  data() {
    return {
      // Open the first match panel by default so the admin can act on it
      // immediately without an extra click. Re-opens the new top prompt as
      // each one is resolved.
      openPanel: 0,
      closeHint:
        "Matches stay queued — reopen from the menu or the Tagging tab.",
      byIdTitle: "None of these? Tag by ID",
      byIdHint: "Enter the issue's ID or URL beside its source.",
      // Per prompt, by promptKey: the ids typed so far, whether any of them
      // can't be used, and why the server refused them.
      enteredIds: {},
      idsInvalid: {},
      byIdErrors: {},
      // The promptKey of the answer in flight, so it can't be sent twice.
      submittingKey: "",
    };
  },
  computed: {
    ...mapState(useOnlineTagStore, ["pendingPrompts", "snapshot"]),
    ...mapWritableState(useOnlineTagStore, ["promptDialogOpen"]),
    ...mapState(useAdminStore, ["taggingDefaults"]),
    configuredSources() {
      return new Set(this.taggingDefaults?.configuredSources || []);
    },
    unconfiguredReasons() {
      // Why an id naming one of these can't be used here. They get no field.
      return Object.fromEntries(
        SUPPORTED_SOURCES.filter(
          (source) => !this.configuredSources.has(source),
        ).map((source) => [source, `${sourceLabel(source)} has no API key.`]),
      );
    },
    // The session has finished only when a snapshot exists and reports the scan
    // is neither active nor resumable (paused). Until then, closing the dialog
    // is a "Cancel" out of an in-progress session rather than a "Dismiss".
    sessionFinished() {
      return Boolean(
        this.snapshot && !this.snapshot.active && !this.snapshot.resumable,
      );
    },
    dismissLabel() {
      return this.sessionFinished ? "Dismiss" : "Close";
    },
    title() {
      const count = this.pendingPrompts.length;
      if (!count) return "Online Tagging Match Review";
      return `Online Tagging Match Review — ${count} pending`;
    },
  },
  watch: {
    promptDialogOpen: {
      handler(open) {
        // Which sources have keys decides which id fields there are.
        if (open) this.loadTaggingDefaults();
      },
      immediate: true,
    },
  },
  methods: {
    ...mapActions(useOnlineTagStore, [
      "resolvePrompt",
      "resolvePromptByIds",
      "pauseSession",
      "skipAllPrompts",
    ]),
    ...mapActions(useAdminStore, ["loadTaggingDefaults"]),
    promptKey,
    sourceLabel,
    promptFilename(path) {
      if (!path) return "Unknown";
      const parts = path.split("/");
      return parts[parts.length - 1];
    },
    coveredCount(prompt) {
      return promptComics(prompt).length;
    },
    coveredNames(prompt) {
      const names = promptComics(prompt).map((comic) =>
        this.promptFilename(comic.path),
      );
      const shown = names.slice(0, NAMED_COMICS).join(", ");
      const rest = names.length - NAMED_COMICS;
      return rest > 0 ? `${shown} and ${rest} more` : shown;
    },
    taggedNote(prompt) {
      // Which other sources wrote this prompt's comics during the scan.
      // Absent from a prompt cached before the field existed: no note.
      const comics = promptComics(prompt);
      const tagged = comics.filter((comic) => comic.taggedBy?.length);
      if (!tagged.length) return "";
      const sources = [...new Set(tagged.flatMap((comic) => comic.taggedBy))];
      const names = SOURCE_LIST.format(sources.map(sourceLabel));
      let which = `${tagged.length} of these ${comics.length} comics`;
      if (comics.length === 1) {
        which = "this comic";
      } else if (tagged.length === comics.length) {
        which = `these ${comics.length} comics`;
      }
      return `${names} already tagged ${which}`;
    },
    pick(prompt, candidateIndex) {
      // The candidate's parent container id narrows the re-search replay to
      // that volume. Absent for sources that don't expose one.
      const volumeId = prompt.candidates[candidateIndex]?.volumeId ?? null;
      this.resolvePrompt(
        prompt.fingerprint,
        "choose",
        candidateIndex,
        volumeId,
      );
    },
    skip(prompt) {
      this.resolvePrompt(prompt.fingerprint, "skip", null, null);
    },
    idSources(prompt) {
      // A field for every source with a key, the one that asked first.
      return [prompt.source, ...SUPPORTED_SOURCES].filter(
        (source, index, all) =>
          this.configuredSources.has(source) && all.indexOf(source) === index,
      );
    },
    byIdOneComicNote(prompt) {
      const rest = this.coveredCount(prompt) - 1;
      const others =
        rest === 1 ? "the other comic is" : `the other ${rest} are`;
      return `An ID tags ${this.promptFilename(prompt.path)} only; ${others} asked again.`;
    },
    setEnteredIds(prompt, ids) {
      const key = promptKey(prompt);
      this.enteredIds[key] = ids;
      this.byIdErrors[key] = "";
    },
    setIdsInvalid(prompt, invalid) {
      this.idsInvalid[promptKey(prompt)] = invalid;
    },
    canTagById(prompt) {
      const key = promptKey(prompt);
      const entered = Object.values(this.enteredIds[key] || {});
      return (
        entered.some((token) => String(token).trim()) &&
        !this.idsInvalid[key] &&
        !this.submittingKey
      );
    },
    async tagById(prompt) {
      if (!this.canTagById(prompt)) return;
      const key = promptKey(prompt);
      this.submittingKey = key;
      try {
        await this.resolvePromptByIds(prompt.fingerprint, {
          ...this.enteredIds[key],
        });
        delete this.enteredIds[key];
        delete this.idsInvalid[key];
      } catch (error) {
        // The prompt and the text stay for another try.
        this.byIdErrors[key] = getErrors(error).join(" ");
      } finally {
        this.submittingKey = "";
      }
    },
    skipAll() {
      this.skipAllPrompts();
    },
    pause() {
      // Stop the in-flight scan, keeping the remainder resumable from the
      // admin Tagging tab; lingering prompts are left intact for review.
      this.pauseSession();
    },
  },
};
</script>

<style scoped lang="scss">
/* The file under review, tinted apart from the candidates under it. */
.promptFileTitle {
  background-color: rgba(var(--v-theme-primary), 0.08);
  border-left: 3px solid rgb(var(--v-theme-primary));
}

/*
 * The file's cover beside the title text. Vuetify's hover overlay is an
 * absolutely positioned layer over the whole title, which would sit on
 * top of the cover and swallow its hover and clicks. Lift the header
 * above it; the title's :hover tint still shows through.
 */
.promptHeader {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 12px;
  flex: 1 1 0;
  min-width: 0;
}

.promptTitle {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 4px;
  flex: 1 1 0;
  min-width: 0;
}

/* Filename gets its own full-width line. The dialog grows with the name up to
 * its max-width, after which the name scrolls horizontally so the full path is
 * always reachable. */
.promptPath {
  font-weight: 500;
  white-space: nowrap;
  overflow-x: auto;
  max-width: 100%;
}

.promptMeta {
  display: flex;
  align-items: center;
}

.promptTagged {
  color: rgb(var(--v-theme-text-secondary));
  font-size: 0.75rem;
}

.promptCovers {
  padding-top: 8px;
  color: rgb(var(--v-theme-text-secondary));
  font-size: 0.75rem;
}

.promptById {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding-top: 12px;
}

.promptByIdTitle {
  font-weight: 500;
}

.promptByIdHint {
  color: rgb(var(--v-theme-text-secondary));
  font-size: 0.75rem;
}

.promptByIdError {
  color: rgb(var(--v-theme-error));
  font-size: 0.75rem;
}

.promptActions {
  display: flex;
  justify-content: flex-end;
  padding-top: 8px;
}
</style>
