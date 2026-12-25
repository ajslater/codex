<template>
  <PaginationNavButton
    :key="isVertical"
    :disabled="disabled"
    class="readerNavButton"
    :title="title"
    :to="toRoute"
    @click="onClick"
  >
    {{ value }}
  </PaginationNavButton>
</template>

<script>
import { mapActions, mapState } from "pinia";

import PaginationNavButton from "@/components/pagination-nav-button.vue";
import { useReaderStore } from "@/stores/reader";
export default {
  name: "ReaderNavButton",
  components: {
    PaginationNavButton,
  },
  props: {
    value: {
      type: Number,
      required: true,
    },
    twoPages: {
      type: Boolean,
      default: false,
    },
  },
  computed: {
    ...mapState(useReaderStore, ["isVertical"]),
    ...mapState(useReaderStore, {
      storePage: (state) => state.page,
      toRoute(state) {
        if (!this.isVertical) {
          return {
            name: "reader",
            params: { pk: state.books.current.pk },
            query: { page: this.value },
          };
        }
      },
    }),
    title() {
      return "Page " + this.value;
    },
    disabled() {
      return (
        this.value === this.storePage ||
        (this.twoPages &&
          Boolean(this.value % 2) &&
          this.value - 1 === this.storePage)
      );
    },
  },
  methods: {
    ...mapActions(useReaderStore, ["setActivePage"]),
    onClick() {
      if (this.isVertical) {
        this.setActivePage(this.value, true);
      }
    },
  },
};
</script>
<style scoped lang="scss">
.readerNavButton {
  padding-left: 15px;
  padding-right: 15px;
  color: rgb(var(--v-theme-text-primary));
}
</style>
