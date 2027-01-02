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
            :disabled="pendingPrompts.length === 0"
            @click="skipAll"
          >
            Skip All
          </v-btn>
          <v-btn variant="text" size="small" @click="pause"> Pause </v-btn>
        </div>
      </v-card-title>
      <v-card-text>
        <v-expansion-panels
          v-if="pendingPrompts.length > 0"
          v-model="openPanel"
        >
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
            <v-expansion-panel-text class="promptBody">
              <!-- The comic's own id: the issue's id or URL for the source
                 that asked. An id names one issue, so it tags the comic
                 the title names and no other. It sits in the title's tint,
                 above the matches and the line that counts the series,
                 which speak for every comic the question covers. -->
              <div v-if="takesId(prompt)" class="promptIdRow">
                <v-text-field
                  :model-value="entered[promptKey(prompt)] || ''"
                  :label="idLabel(prompt)"
                  :error-messages="idErrors[promptKey(prompt)] || []"
                  hide-details="auto"
                  clearable
                  density="compact"
                  class="promptIdField"
                  @update:model-value="setEntered(prompt, $event)"
                  @change="checkEntered(prompt)"
                  @keydown.enter="tagById(prompt)"
                />
                <v-btn
                  variant="text"
                  size="small"
                  class="promptIdAction"
                  :disabled="!canTagById(prompt)"
                  :loading="submittingKey === promptKey(prompt)"
                  @click="tagById(prompt)"
                >
                  {{ tagByIdLabel(prompt) }}
                </v-btn>
              </div>
              <div class="promptMatches">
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
                <div class="promptActions">
                  <v-btn variant="text" size="small" @click="skip(prompt)">
                    Skip
                  </v-btn>
                </div>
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
import { tokenSource } from "@/components/online-tag/issue-ids";
import { sourceLabel } from "@/components/online-tag/source-labels";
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
  },
  data() {
    return {
      // Open the first match panel by default so the admin can act on it
      // immediately without an extra click. Re-opens the new top prompt as
      // each one is resolved.
      openPanel: 0,
      closeHint:
        "Matches stay queued — reopen from the menu or the Tagging tab.",
      // Per prompt, by promptKey: the id or URL typed so far, and why it
      // can't be used or why the server refused it.
      entered: {},
      idErrors: {},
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
      return count
        ? `Online Tagging Match Review — ${count} pending`
        : "Online Tagging Match Review";
    },
  },
  watch: {
    promptDialogOpen: {
      handler(open) {
        // Which sources have keys decides which prompts take an id.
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
      return parts.at(-1);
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
      if (tagged.length === 0) return "";
      const sources = [...new Set(tagged.flatMap((comic) => comic.taggedBy))];
      const names = SOURCE_LIST.format(sources.map((id) => sourceLabel(id)));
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
    takesId(prompt) {
      // The field is the asking source's, so that source needs a key.
      return this.configuredSources.has(prompt.source);
    },
    token(prompt) {
      return String(this.entered[promptKey(prompt)] ?? "").trim();
    },
    entrySource(prompt) {
      // The source the entry names: the one that asked for a bare number,
      // another for its url, ``source:`` prefix or 4000- code. Null for
      // what is nobody's, and for nothing at all.
      const { source, empty } = tokenSource(this.token(prompt), prompt.source);
      return empty ? null : source;
    },
    idLabel(prompt) {
      // Another source's id, if it can be used, renames the field. Short
      // enough to show whole in the field at phone width.
      const named = this.entrySource(prompt);
      const source =
        named && this.configuredSources.has(named) ? named : prompt.source;
      return `${sourceLabel(source)} ID or URL`;
    },
    entryProblem(prompt) {
      if (!this.token(prompt)) return "";
      const named = this.entrySource(prompt);
      if (!named) {
        const asked = sourceLabel(prompt.source);
        return `Not a ${asked} issue ID or URL. Enter a number or paste the issue's URL.`;
      }
      if (this.configuredSources.has(named)) return "";
      const name = sourceLabel(named);
      return `That is a ${name} ID. ${name} has no API key.`;
    },
    tagByIdLabel(prompt) {
      // An id names one issue: on a series prompt it tags the comic shown,
      // and the rest of the series is asked again.
      return this.coveredCount(prompt) > 1
        ? "Tag this comic by ID"
        : "Tag by ID";
    },
    setEntered(prompt, value) {
      const key = promptKey(prompt);
      this.entered[key] = value ?? "";
      this.idErrors[key] = "";
    },
    checkEntered(prompt) {
      // Said once the field is left, not while a url is half-typed.
      this.idErrors[promptKey(prompt)] = this.entryProblem(prompt);
    },
    canTagById(prompt) {
      return Boolean(
        this.token(prompt) && !this.entryProblem(prompt) && !this.submittingKey,
      );
    },
    async tagById(prompt) {
      if (!this.canTagById(prompt)) {
        this.checkEntered(prompt);
        return;
      }
      const key = promptKey(prompt);
      this.submittingKey = key;
      try {
        await this.resolvePromptByIds(prompt.fingerprint, {
          [this.entrySource(prompt)]: this.token(prompt),
        });
        delete this.entered[key];
        delete this.idErrors[key];
      } catch (error) {
        // The prompt and the text stay for another try.
        this.idErrors[key] = getErrors(error).join(" ");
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

.promptActions {
  display: flex;
  justify-content: flex-end;
  padding-top: 8px;
}

/*
 * The body's own padding moves to its two blocks, so the id row's tint
 * reaches the panel's edges and joins the title's.
 */
.promptBody :deep(.v-expansion-panel-text__wrapper) {
  padding: 0;
}

.promptMatches {
  padding: 8px 24px 16px;
}

/*
 * The comic's id, in the title's tint and under its accent line: part of
 * the file under review, not of the matches below. The field takes the room
 * the button leaves, and on a phone a line of its own above it. Top-aligned:
 * an error under the field must not move the button, which sits level with
 * the field's input.
 */
.promptIdRow {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  align-items: flex-start;
  column-gap: 8px;
  row-gap: 4px;
  padding: 4px 24px 12px;
  background-color: rgba(var(--v-theme-primary), 0.08);
  border-left: 3px solid rgb(var(--v-theme-primary));
}

.promptIdAction {
  margin-top: 6px;
}

.promptIdField {
  flex: 1 1 14em;
  min-width: 12em;
}
</style>
