<template>
  <div class="settingsSubHeader">Navigation</div>
  <v-table class="shortcutsTable" striped="odd">
    <tbody>
      <tr>
        <td>
          <v-hotkey keys="k" />, <v-hotkey keys="arrowleft" />,
          <v-hotkey keys="shift+space" />
        </td>
        <td>Previous page</td>
      </tr>
      <tr>
        <td>
          <v-hotkey keys="j" />, <v-hotkey keys="arrowright" />,
          <v-hotkey keys="space" />
        </td>
        <td>Next page</td>
      </tr>
      <tr>
        <td><v-hotkey keys="," /></td>
        <td>Previous <em>only</em> one page in two page mode.</td>
      </tr>
      <tr>
        <td><v-hotkey keys="." /></td>
        <td>Next <em>only</em> one page in two page mode.</td>
      </tr>
      <tr>
        <td><v-hotkey keys="p" /></td>
        <td>Previous Book</td>
      </tr>
      <tr>
        <td><v-hotkey keys="n" /></td>
        <td>Next Book</td>
      </tr>
      <tr>
        <td><v-hotkey keys="esc" /></td>
        <td>Close book</td>
      </tr>
    </tbody>
  </v-table>
  <template v-if="isLoggedIn">
    <div class="settingsSubHeader">Bookmarks</div>
    <v-table class="shortcutsTable" striped="odd">
      <tbody>
        <tr>
          <td><v-hotkey keys="a" /></td>
          <td>Add or remove a bookmark on this page</td>
        </tr>
        <tr>
          <td><v-hotkey keys="[" /></td>
          <td>Previous bookmark</td>
        </tr>
        <tr>
          <td><v-hotkey keys="]" /></td>
          <td>Next bookmark</td>
        </tr>
      </tbody>
    </v-table>
  </template>
  <div class="settingsSubHeader">Fit Page To</div>
  <v-table class="shortcutsTable" striped="odd">
    <tbody>
      <tr>
        <td><v-hotkey keys="s" /></td>
        <td>Screen</td>
      </tr>
      <tr>
        <td>
          <v-hotkey keys="h" />
        </td>
        <td>Screen height</td>
      </tr>
      <tr>
        <td><v-hotkey keys="w" /></td>
        <td>Screen width</td>
      </tr>
      <tr>
        <td><v-hotkey keys="o" /></td>
        <td>Show page at original size</td>
      </tr>
      <tr>
        <td><v-hotkey keys="2" /></td>
        <td>Toggle two page view</td>
      </tr>
      <tr>
        <td><v-hotkey keys="r" /></td>
        <td>Read Right to Left</td>
      </tr>
      <tr>
        <td><v-hotkey keys="l" /></td>
        <td>Read Left to Right</td>
      </tr>
      <tr>
        <td><v-hotkey keys="t" /></td>
        <td>Read Top to Bottom</td>
      </tr>
      <tr>
        <td><v-hotkey keys="b" /></td>
        <td>Read Bottom to Top</td>
      </tr>
    </tbody>
  </v-table>
  <div class="settingsSubHeader">Other</div>
  <v-table class="shortcutsTable" striped="odd">
    <tbody>
      <tr>
        <td><v-hotkey keys="m" /></td>
        <td>Show comic's tags</td>
      </tr>
      <tr v-if="isFullscreenSupported">
        <td><v-hotkey keys="f" /></td>
        <td>Full screen on or off</td>
      </tr>
      <tr>
        <td>Double-click, <v-hotkey keys="plus" /></td>
        <td>Zoom in</td>
      </tr>
      <tr>
        <td><v-hotkey keys="shift" /> + double-click, <v-hotkey keys="-" /></td>
        <td>Zoom out</td>
      </tr>
      <tr>
        <td><v-hotkey keys="0" /></td>
        <td>Reset zoom</td>
      </tr>
    </tbody>
  </v-table>
</template>
<script>
import { mapState } from "pinia";

import { useAppFullscreen } from "@/components/settings/use-app-fullscreen";
import { useAuthStore } from "@/stores/auth";

export default {
  name: "KeyboardShortcutsTable",
  setup() {
    const { isFullscreenSupported } = useAppFullscreen();
    return { isFullscreenSupported };
  },
  computed: {
    ...mapState(useAuthStore, {
      isLoggedIn: (state) => Boolean(state.user),
    }),
  },
};
</script>

<style scoped lang="scss">
@forward "./expansion-panel-overrides";

// settingsSubHeader defined in styles/global.scss

/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  :deep(.v-expansion-panel-text__wrapper) {
    padding-left: 10px;
    padding-right: 10px;
  }

  .shortcutsTable {
    margin-top: 10px;
    background-color: inherit;
    color: rgb(var(--v-theme-text-disabled));
  }

  .shortcutsTable td {
    padding: 5px;
  }

  .shortcutsTable td:first-child {
    width: 105px;
  }
}
</style>
