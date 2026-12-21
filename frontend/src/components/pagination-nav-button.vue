<template>
  <v-btn variant="plain" class="paginationNavButton" :class="classes">
    <template v-for="(props, name) in $slots" #[name]="slotData">
      <slot :name="name" :props="props" v-bind="slotData" />
    </template>
  </v-btn>
</template>

<script>
export default {
  name: "PaginationNavButton",
  props: {
    narrow: {
      type: Boolean,
      default: true,
    },
  },
  computed: {
    classes() {
      return {
        narrowButton: this.narrow,
      };
    },
  },
};
</script>

<style scoped lang="scss">
/* A full touch target: the page bar's 48px height and at least as wide. */
.paginationNavButton {
  color: rgb(var(--v-theme-text-primary));
  height: 48px;
  min-width: 48px;
}

.narrowButton {
  margin-inline-start: 0 !important;
  margin-inline-end: 0 !important;
}
</style>
