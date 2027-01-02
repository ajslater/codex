<!--
  A check for `tsc`; nothing imports this file, so it is never bundled.

  vuetify-components.d.ts makes the type check report misspelled props on
  Vuetify components. "Unused '@vue-expect-error' directive" here means they
  pass again: a Vuetify or @vue/content-mapper update has broken that file.
-->
<template>
  <!-- @vue-expect-error `colour` is misspelled on purpose -->
  <v-btn colour="red" />
</template>

<script lang="ts">
import { defineComponent } from "vue";

export default defineComponent({ name: "VuetifyPropsCheck" });
</script>
