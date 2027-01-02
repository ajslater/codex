<template>
  <ReaderComicActions />
  <DownloadPanel />
  <v-divider />
  <ReaderSettingsScope />
  <ReaderSettingsZoom />
  <ReaderSettingsReader />
  <v-divider />
  <ReaderKeyboardShortcutsPanel />
</template>
<script>
import DownloadPanel from "@/components/reader/drawer/download-panel.vue";
import ReaderKeyboardShortcutsPanel from "@/components/reader/drawer/keyboard-shortcuts-panel.vue";
import ReaderComicActions from "@/components/reader/drawer/reader-comic-actions.vue";

import ReaderSettingsReader from "./reader-settings-reader.vue";
import ReaderSettingsScope from "./reader-settings-scope.vue";
import ReaderSettingsZoom from "./reader-settings-zoom.vue";

export default {
  name: "ReaderSettingsPanel",
  components: {
    DownloadPanel,
    ReaderComicActions,
    ReaderKeyboardShortcutsPanel,
    ReaderSettingsReader,
    ReaderSettingsScope,
    ReaderSettingsZoom,
  },
};
</script>
