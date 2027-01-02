<template>
  <!-- The group is the root, so a label, hint or error the parent gives
     this component lands on it. -->
  <v-checkbox-group
    :model-value="currentSelected"
    class="sourceRows"
    @update:model-value="select"
  >
    <div v-for="source in rows" :key="source" class="sourceRow">
      <v-checkbox
        :value="source"
        :label="sourceLabel(source)"
        :disabled="isDisabled(source)"
        hide-details
        density="compact"
        class="sourceCheckbox"
      />
      <v-btn-toggle
        v-if="showsMode(source)"
        :model-value="modeOf(source)"
        :aria-label="`${sourceLabel(source)} search or by ID`"
        role="group"
        mandatory
        border
        divided
        variant="flat"
        density="compact"
        color="primary"
        class="sourceMode"
        @update:model-value="setMode(source, $event)"
      >
        <v-btn
          :value="SEARCH"
          :aria-pressed="String(modeOf(source) === SEARCH)"
          size="small"
          >Search</v-btn
        >
        <v-btn
          :value="BY_ID"
          :aria-pressed="String(modeOf(source) === BY_ID)"
          size="small"
          >By ID</v-btn
        >
      </v-btn-toggle>
      <v-text-field
        v-if="showsField(source)"
        :ref="(el) => setField(source, el)"
        :model-value="currentIds[source] || ''"
        :placeholder="placeholder"
        :aria-label="`${sourceLabel(source)} issue ID or URL`"
        :error-messages="errors[source] || []"
        hide-details="auto"
        clearable
        density="compact"
        class="sourceIdField"
        @update:model-value="input(source, $event)"
        @paste="pasted = source"
        @change="commit(source)"
        @keydown.enter="enter(source)"
      />
    </div>
  </v-checkbox-group>
</template>

<script>
import { BY_ID, SEARCH, tokenSource } from "@/components/online-tag/issue-ids";
import { sourceLabel } from "@/components/online-tag/source-labels";

/*
 * A row per source: its checkbox, and for a checked source a switch
 * between searching it and tagging it by an issue id, with the id's field
 * only on By ID.
 *
 * ``ids`` is ``{source: token}`` as typed. It outlives a switch to Search
 * or an unchecked box, so the text is there again when the row comes back;
 * the parent sends only a checked By ID row's. A token that names another
 * source (its url, ``source:`` prefix or Comic Vine's 4000- code) moves to
 * that source's row once it is pasted or the field is left, and that row
 * turns on, By ID, while the row it left goes back to Search. One with no
 * usable row there, or that is neither a number nor any source's, stays and
 * says why. Moving on every keystroke would carry ``comicvine`` off
 * half-typed.
 */
export default {
  name: "OnlineTagSourceRows",
  props: {
    // The rows, in order.
    rows: {
      type: Array,
      required: true,
    },
    // The checked sources.
    selected: {
      type: Array,
      default: () => [],
    },
    // {source: SEARCH | BY_ID}. A source not named searches.
    modes: {
      type: Object,
      default: () => ({}),
    },
    ids: {
      type: Object,
      default: () => ({}),
    },
    // {source: why it can't be used}. A source named here that has no row
    // still explains why a token naming it can't go anywhere.
    disabledSources: {
      type: Object,
      default: () => ({}),
    },
    // Without modes the rows are their checkboxes alone.
    showModes: {
      type: Boolean,
      default: true,
    },
    invalid: {
      type: Boolean,
      default: false,
    },
  },
  emits: [
    "update:selected",
    "update:modes",
    "update:ids",
    "update:invalid",
    "submit",
  ],
  data() {
    return {
      SEARCH,
      BY_ID,
      placeholder: "Issue ID or URL",
      // {source: [message]} for the tokens a field could not place.
      errors: {},
      // The field a paste just landed in: placed at once, not on leaving.
      pasted: null,
      // What was last emitted for each model, until the parent hands it
      // back: an input and a change can land in one turn.
      emitted: {},
    };
  },
  computed: {
    currentSelected() {
      return this.emitted.selected ?? this.selected;
    },
    currentModes() {
      return this.emitted.modes ?? this.modes;
    },
    currentIds() {
      return this.emitted.ids ?? this.ids;
    },
    currentlyInvalid() {
      return this.isInvalid(this.currentState());
    },
  },
  watch: {
    currentlyInvalid: {
      handler(to) {
        if (to !== this.invalid) this.$emit("update:invalid", to);
      },
      immediate: true,
    },
    selected() {
      this.forget("selected");
    },
    modes() {
      this.forget("modes");
    },
    ids(to) {
      this.forget("ids");
      // A field the parent emptied has nothing left to complain about.
      for (const source of Object.keys(this.errors)) {
        if (!String(to?.[source] ?? "").trim()) this.dropError(source);
      }
    },
  },
  created() {
    // The mounted id fields by source, to focus one. Not reactive.
    this.fields = {};
  },
  methods: {
    sourceLabel,
    forget(key) {
      const { [key]: _handedBack, ...rest } = this.emitted;
      this.emitted = rest;
    },
    currentState() {
      return {
        selected: this.currentSelected,
        modes: this.currentModes,
        ids: this.currentIds,
      };
    },
    isDisabled(source) {
      return Object.hasOwn(this.disabledSources, source);
    },
    isUsable(source) {
      return this.rows.includes(source) && !this.isDisabled(source);
    },
    modeOf(source, modes = this.currentModes) {
      return modes[source] === BY_ID ? BY_ID : SEARCH;
    },
    byId(source, { selected, modes }) {
      return (
        this.showModes &&
        this.isUsable(source) &&
        selected.includes(source) &&
        this.modeOf(source, modes) === BY_ID
      );
    },
    showsMode(source) {
      return (
        this.showModes &&
        !this.isDisabled(source) &&
        this.currentSelected.includes(source)
      );
    },
    showsField(source) {
      return this.byId(source, this.currentState());
    },
    isInvalid(state) {
      // A By ID row that would send nothing usable: empty, a token for
      // another source not yet moved, or one that is nobody's.
      return this.rows.some((source) => {
        if (!this.byId(source, state)) return false;
        const { source: target, empty } = tokenSource(
          state.ids[source],
          source,
        );
        return empty || target !== source;
      });
    },
    setField(source, el) {
      if (el) {
        this.fields[source] = el;
      } else {
        delete this.fields[source];
      }
    },
    dropError(source) {
      if (!Object.hasOwn(this.errors, source)) return;
      const { [source]: _dropped, ...rest } = this.errors;
      this.errors = rest;
    },
    setError(source, message) {
      this.errors = { ...this.errors, [source]: [message] };
    },
    misplacedMessage(target) {
      const name = sourceLabel(target);
      const reason = this.disabledSources[target];
      return reason
        ? `That is a ${name} ID. ${reason}`
        : `That is a ${name} ID, which can't be used here.`;
    },
    place(state, source) {
      // Settle the token in ``source``'s field: keep it, move it to the
      // row it names, or say why neither works.
      const { ids } = state;
      const token = String(ids[source] ?? "").trim();
      const { source: target, empty } = tokenSource(token, source);
      this.dropError(source);
      if (empty) {
        const { [source]: _blank, ...rest } = ids;
        return { ...state, ids: rest };
      }
      if (target === source) return state;
      if (target === null) {
        this.setError(
          source,
          `Not a ${sourceLabel(source)} issue ID or URL. Enter a number or paste the issue's URL.`,
        );
        return state;
      }
      if (!this.isUsable(target)) {
        this.setError(source, this.misplacedMessage(target));
        return state;
      }
      const { [source]: _moved, ...rest } = ids;
      this.dropError(target);
      const selected = state.selected.includes(target)
        ? state.selected
        : [...state.selected, target];
      return {
        selected,
        modes: { ...state.modes, [source]: SEARCH, [target]: BY_ID },
        ids: { ...rest, [target]: token },
      };
    },
    emitState(state) {
      const before = this.currentState();
      for (const key of ["selected", "modes", "ids"]) {
        if (state[key] === before[key]) continue;
        this.emitted = { ...this.emitted, [key]: state[key] };
        this.$emit(`update:${key}`, state[key]);
      }
      // Now, not on the watcher's turn: an Enter submits right after this.
      this.$emit("update:invalid", this.isInvalid(state));
    },
    select(selected) {
      this.emitState({ ...this.currentState(), selected });
    },
    async setMode(source, mode) {
      const modes = { ...this.currentModes, [source]: mode };
      this.emitState({ ...this.currentState(), modes });
      if (mode !== BY_ID) return;
      // The field mounts on the next render.
      await this.$nextTick();
      this.fields[source]?.focus();
    },
    input(source, value) {
      const { [source]: _previous, ...rest } = this.currentIds;
      const ids = value ? { ...rest, [source]: value } : rest;
      let state = { ...this.currentState(), ids };
      this.dropError(source);
      if (this.pasted === source) {
        this.pasted = null;
        state = this.place(state, source);
      }
      this.emitState(state);
    },
    commit(source) {
      const state = this.place(this.currentState(), source);
      this.emitState(state);
      return state;
    },
    enter(source) {
      const state = this.commit(source);
      if (!this.isInvalid(state)) this.$emit("submit");
    },
  },
};
</script>

<style scoped lang="scss">
/*
 * Checkbox and switch side by side, the id field after them. The field
 * drops below the two on a phone.
 */
.sourceRow {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  column-gap: 12px;
}

/* Wide enough for the longest name, so the switches line up. */
.sourceCheckbox {
  flex: 0 0 auto;
  min-width: 8em;
}

.sourceMode {
  flex: 0 0 auto;
}

.sourceIdField {
  flex: 1 1 10em;
  min-width: 10em;
}
</style>
