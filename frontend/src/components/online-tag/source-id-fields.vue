<template>
  <div class="sourceIdRows">
    <div v-for="source in sources" :key="source" class="sourceIdRow">
      <div class="sourceIdLabel">
        <slot name="row-prepend" :source="source">
          <span class="sourceIdName">{{ sourceLabel(source) }}</span>
        </slot>
      </div>
      <v-text-field
        v-if="showFields"
        :model-value="current[source] || ''"
        :placeholder="placeholder"
        :aria-label="`${sourceLabel(source)} issue ID or URL`"
        :disabled="isDisabled(source)"
        :hint="disabledSources[source] || ''"
        :error-messages="errors[source] || []"
        persistent-hint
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
  </div>
</template>

<script>
import { tokenSource } from "@/components/online-tag/issue-ids";
import { sourceLabel } from "@/components/online-tag/source-labels";

/*
 * One issue id field beside each source.
 *
 * The model is ``{source: token}`` as typed. A token that names another
 * source (its url, ``source:`` prefix or Comic Vine's 4000- code) moves to
 * that source's field once it is pasted or the field is left; one with no
 * usable field there, or that is neither a number nor any source's, stays
 * and says why. Moving on every keystroke would carry ``comicvine`` off
 * half-typed.
 */
export default {
  name: "OnlineTagSourceIdFields",
  props: {
    modelValue: {
      type: Object,
      default: () => ({}),
    },
    // The rows, in order.
    sources: {
      type: Array,
      required: true,
    },
    // {source: why it can't take an id}. A source named here that has no
    // row still explains why a token naming it can't go anywhere.
    disabledSources: {
      type: Object,
      default: () => ({}),
    },
    // Without fields the rows are their prepended controls alone.
    showFields: {
      type: Boolean,
      default: true,
    },
    invalid: {
      type: Boolean,
      default: false,
    },
  },
  emits: ["update:modelValue", "update:invalid", "submit"],
  data() {
    return {
      placeholder: "Issue ID or URL",
      // {source: [message]} for the tokens a field could not place.
      errors: {},
      // The field a paste just landed in: placed at once, not on leaving.
      pasted: null,
      // What was last emitted, until the parent hands it back as the
      // model: an input and a change can land in one turn.
      emitted: null,
    };
  },
  computed: {
    current() {
      return this.emitted ?? this.modelValue;
    },
    currentlyInvalid() {
      return this.isInvalid(this.current);
    },
  },
  watch: {
    currentlyInvalid: {
      handler(to) {
        if (to !== this.invalid) this.$emit("update:invalid", to);
      },
      immediate: true,
    },
    modelValue(to) {
      this.emitted = null;
      // A field the parent emptied has nothing left to complain about.
      for (const source of Object.keys(this.errors)) {
        if (!String(to?.[source] ?? "").trim()) this.dropError(source);
      }
    },
  },
  methods: {
    sourceLabel,
    isDisabled(source) {
      return Object.hasOwn(this.disabledSources, source);
    },
    isUsable(source) {
      return this.sources.includes(source) && !this.isDisabled(source);
    },
    isInvalid(ids) {
      // Text that would not be sent where it sits: a token for another
      // source not yet moved, or one that is nobody's.
      if (!this.showFields) return false;
      return this.sources.some((source) => {
        if (this.isDisabled(source)) return false;
        const { source: target, empty } = tokenSource(ids?.[source], source);
        return !empty && target !== source;
      });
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
      if (reason) return `That is a ${name} ID. ${reason}`;
      return `That is a ${name} ID, which can't be used here.`;
    },
    place(ids, source) {
      // Settle the token in ``source``'s field: keep it, move it to the
      // field it names, or say why neither works.
      const token = String(ids[source] ?? "").trim();
      const { source: target, empty } = tokenSource(token, source);
      this.dropError(source);
      if (empty) {
        const { [source]: _blank, ...rest } = ids;
        return rest;
      }
      if (target === source) return ids;
      if (target === null) {
        this.setError(
          source,
          `Not a ${sourceLabel(source)} issue ID or URL. Enter a number or paste the issue's URL.`,
        );
        return ids;
      }
      if (!this.isUsable(target)) {
        this.setError(source, this.misplacedMessage(target));
        return ids;
      }
      const { [source]: _moved, ...rest } = ids;
      this.dropError(target);
      return { ...rest, [target]: token };
    },
    emitModel(ids) {
      this.emitted = ids;
      this.$emit("update:modelValue", ids);
      // Now, not on the watcher's turn: an Enter submits right after this.
      this.$emit("update:invalid", this.isInvalid(ids));
    },
    input(source, value) {
      const { [source]: _previous, ...rest } = this.current;
      let ids = value ? { ...rest, [source]: value } : rest;
      this.dropError(source);
      if (this.pasted === source) {
        this.pasted = null;
        ids = this.place(ids, source);
      }
      this.emitModel(ids);
    },
    commit(source) {
      const ids = this.place({ ...this.current }, source);
      this.emitModel(ids);
      return ids;
    },
    enter(source) {
      const ids = this.commit(source);
      if (!this.isInvalid(ids)) this.$emit("submit");
    },
  },
};
</script>

<style scoped lang="scss">
.sourceIdRows {
  display: flex;
  flex-direction: column;
  row-gap: 4px;
}

/* Label and field side by side; the field drops below on a phone. */
.sourceIdRow {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  column-gap: 12px;
}

.sourceIdLabel {
  flex: 0 0 auto;
  min-width: 9.5em;
}

/* As tall as a compact field, so the name sits level with its input. */
.sourceIdName {
  display: inline-block;
  line-height: 40px;
}

.sourceIdField {
  flex: 1 1 12em;
  min-width: 12em;
}
</style>
