<!--
  A check for `tsc`; nothing imports this file, so it is never bundled.

  patches/vuetify@*.patch makes the type check report misspelled props on
  Vuetify components. A Vuetify version change makes bun drop the patch with
  only a warning. "Unused '@vue-expect-error' directive" here means misspelled
  props pass again. frontend/README.md says how to carry the patch over.
-->
<template>
  <!-- @vue-expect-error `colour` is misspelled on purpose -->
  <v-btn colour="red" />
</template>

<script lang="ts">
import { defineComponent } from "vue";

export default defineComponent({ name: "VuetifyPropsCheck" });
</script>
