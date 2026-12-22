<template>
  <v-select
    v-bind="$attrs"
    :label="hideLabel ? undefined : selectLabel"
    :aria-label="selectLabel"
    class="toolbarSelect"
    density="compact"
    full-width
    :list-props="listProps"
    :menu-props="{ maxHeight: undefined }"
    hide-details="auto"
    :style="style"
    variant="plain"
  >
    <template v-for="(props, name) in $slots" #[name]="slotData">
      <slot :name="name" :props="props" v-bind="slotData" />
    </template>
    <template #item="{ internalItem, props }">
      <v-list-item
        v-bind="props"
        density="compact"
        variant="plain"
        :title="internalItem.title"
        :value="internalItem.value"
      />
    </template>
  </v-select>
</template>

<script>
export default {
  name: "ToolbarSelect",
  props: {
    selectLabel: {
      type: String,
      default: "",
    },
    // No caption floating above the field: the name is its accessible label
    // only. A tooltip goes on an element around this one, since Vuetify puts
    // a select's title where the pointer never reaches it.
    hideLabel: {
      type: Boolean,
      default: false,
    },
    maxSelectLen: {
      type: Number,
      default: 0,
    },
  },
  computed: {
    // The caption names the open list too, so without one the list is given
    // the name itself.
    listProps() {
      return this.hideLabel
        ? { "aria-label": this.selectLabel, "aria-labelledby": undefined }
        : undefined;
    },
    style() {
      if (this.maxSelectLen) {
        const attr = this.$vuetify.display.xs ? "max-width" : "width";
        const len = this.maxSelectLen * 0.7 + "em";
        return `${attr}: ${len}`;
      }
      return "";
    },
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  :deep(.v-label.v-field-label) {
    top: 13px;
  }

  :deep(.v-label.v-field-label--floating) {
    opacity: var(--v-disabled-opacity) !important;
  }

  :deep(.v-field:hover .v-label.v-field-label--floating),
  :deep(.v-field--focused .v-label.v-field-label--floating) {
    opacity: var(--v-medium-emphasis-opacity) !important;
  }

  :deep(.v-field__input) {
    padding-right: 0px;
  }

  :deep(.v-select__menu-icon) {
    margin-left: 0px !important;
  }

  :deep(.v-select__selection) {
    font-size: small;
  }
}
</style>
