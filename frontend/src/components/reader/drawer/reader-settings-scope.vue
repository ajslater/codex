<template>
  <v-expansion-panels v-model="openPanels" multiple>
    <v-expansion-panel value="global">
      <v-expansion-panel-title class="scopePanelTitle">
        <span>Default Settings</span>
        <SettingsIndicatorDot :active="hasGlobalOverrides" />
      </v-expansion-panel-title>
      <v-expansion-panel-text>
        <ReaderSettingsControls
          :settings="globalSettings"
          show-clear
          :clear-disabled="isGlobalClearDisabled"
          :clear-tooltip="globalClearTooltip"
          @update="updateGlobalSettings"
          @clear="clearGlobalSettings"
        />
      </v-expansion-panel-text>
    </v-expansion-panel>
    <v-expansion-panel value="intermediate" :disabled="!hasIntermediate">
      <v-expansion-panel-title class="scopePanelTitle">
        <div class="intermediateTitleWrap">
          <span class="intermediateTitleMain">
            <span>{{ intermediateTitle }}</span>
            <SettingsIndicatorDot :active="hasIntermediateOverrides" />
          </span>
          <span class="intermediateSubtitle">{{ intermediateName }}</span>
        </div>
      </v-expansion-panel-title>
      <v-expansion-panel-text>
        <ReaderSettingsControls
          :settings="intermediateSettingsData"
          show-clear
          :clear-disabled="isIntermediateClearDisabled"
          @update="updateIntermediateSettings"
          @clear="clearIntermediateSettings"
        />
      </v-expansion-panel-text>
    </v-expansion-panel>
    <v-expansion-panel value="comic" :disabled="!validBook">
      <v-expansion-panel-title class="scopePanelTitle">
        <span>Comic Settings</span>
        <SettingsIndicatorDot :active="hasComicOverrides" />
      </v-expansion-panel-title>
      <v-expansion-panel-text>
        <ReaderSettingsControls
          :settings="comicSettings"
          show-clear
          :clear-disabled="isClearDisabled"
          @update="updateComicSettings"
          @clear="clearComicSettings"
        />
      </v-expansion-panel-text>
    </v-expansion-panel>
  </v-expansion-panels>
  <v-divider />
</template>

<script>
import { mapActions, mapState } from "pinia";

import GLOBAL_DEFAULTS from "@/choices/reader-defaults.json";
import { useReaderKeyUp } from "@/components/reader/use-reader-keyup";
import { useAuthStore } from "@/stores/auth";
import { useReaderStore } from "@/stores/reader";

import ReaderSettingsControls from "./reader-settings-controls.vue";
import SettingsIndicatorDot from "./settings-indicator-dot.vue";

const ATTRS = Object.freeze([
  "fitTo",
  "readingDirection",
  "twoPages",
  "pageTransition",
  "cacheBook",
]);

// Each settings panel's values and the action that writes them, most
// specific first: a shortcut writes to the first open one.
const PANEL_SCOPES = Object.freeze([
  Object.freeze({
    panel: "comic",
    settings: "comicSettings",
    update: "updateComicSettings",
  }),
  Object.freeze({
    panel: "intermediate",
    settings: "intermediateSettingsData",
    update: "updateIntermediateSettings",
  }),
  Object.freeze({
    panel: "global",
    settings: "globalSettings",
    update: "updateGlobalSettings",
  }),
]);

const SCOPE_TYPE_TITLES = Object.freeze({
  series: "Series Settings",
  folders: "Folder Settings",
  arcs: "Reading List Settings",
});

/*
 * Global settings have a special "is overridden" criterion: rather than
 * checking for null/undefined (as intermediate and comic settings do), they
 * are compared against the default values, since after initialization every
 * key is populated. The defaults are the admin's site defaults when
 * ``/session`` delivered them, else the factory JSON.
 */
export const differsFromDefaults = (settings, defaults = GLOBAL_DEFAULTS) => {
  if (!settings) {
    return false;
  }
  for (const attr of ATTRS) {
    if (settings[attr] !== defaults[attr]) {
      return true;
    }
  }
  return false;
};

export default {
  name: "ReaderSettingsScope",
  components: { ReaderSettingsControls, SettingsIndicatorDot },
  data() {
    return {
      openPanels: [],
      globalClearTooltip: "Reset to the site defaults",
    };
  },
  computed: {
    ...mapState(useAuthStore, {
      globalDefaults: (state) => state.defaults?.reader ?? GLOBAL_DEFAULTS,
    }),
    ...mapState(useReaderStore, {
      globalSettings: (state) => state.globalSettings,
      intermediateSettingsData: (state) => state.intermediateSettings || {},
      intermediateInfo: (state) => state.intermediateInfo,
      nullValues: (state) => state.choices.nullValues,
      comicSettings(state) {
        return state.books?.current?.settings || {};
      },
      activeSettings: (state) => state.activeSettings,
      validBook: (state) => Boolean(state.books?.current),
      isClearDisabled(state) {
        const settings = state.books?.current?.settings;
        if (!settings) {
          return true;
        }
        for (const attr of ATTRS) {
          const val = Reflect.get(settings, attr);
          if (!state.choices.nullValues.has(val)) {
            return false;
          }
        }
        return true;
      },
    }),
    isGlobalClearDisabled() {
      return !differsFromDefaults(this.globalSettings, this.globalDefaults);
    },
    hasIntermediate() {
      return Boolean(this.intermediateInfo);
    },
    intermediateTitle() {
      return this.intermediateInfo
        ? SCOPE_TYPE_TITLES[this.intermediateInfo.scopeType] ||
            "Collection Settings"
        : "Collection Settings";
    },
    intermediateName() {
      return this.intermediateInfo?.name || "";
    },
    isIntermediateClearDisabled() {
      if (!this.intermediateInfo) {
        return true;
      }
      const settings = this.intermediateSettingsData;
      if (!settings) {
        return true;
      }
      for (const attr of ATTRS) {
        const val = Reflect.get(settings, attr);
        if (!this.nullValues.has(val)) {
          return false;
        }
      }
      return true;
    },
    hasGlobalOverrides() {
      return differsFromDefaults(this.globalSettings, this.globalDefaults);
    },
    hasIntermediateOverrides() {
      return this.hasIntermediate && !this.isIntermediateClearDisabled;
    },
    hasComicOverrides() {
      return this.validBook && !this.isClearDisabled;
    },
  },
  created() {
    useReaderKeyUp(this._keyUpListener);
  },
  methods: {
    ...mapActions(useReaderStore, [
      "clearComicSettings",
      "clearGlobalSettings",
      "clearIntermediateSettings",
      "updateGlobalSettings",
      "updateComicSettings",
      "updateIntermediateSettings",
    ]),
    _openPanelScope() {
      // The most specific open panel; with none open, the comic.
      return (
        PANEL_SCOPES.find(({ panel }) => this.openPanels.includes(panel)) ||
        PANEL_SCOPES[0]
      );
    },
    _toggledTwoPages() {
      // Flip the open scope's own value, or what the reader shows when that
      // scope inherits it.
      const own = this[this._openPanelScope().settings]?.twoPages;
      return !(own ?? this.activeSettings?.twoPages);
    },
    _updateOpenPanelSettings(updates) {
      this[this._openPanelScope().update](updates);
    },
    _keyUpListener(event) {
      event.stopPropagation();
      let updates;
      switch (event.key) {
        case "2": {
          updates = { twoPages: this._toggledTwoPages() };
          break;
        }
        case "b": {
          updates = {
            readingDirection: "btt",
          };
          break;
        }
        case "h": {
          updates = { fitTo: "H" };
          break;
        }
        case "l": {
          updates = {
            readingDirection: "ltr",
          };
          break;
        }
        case "o": {
          updates = { fitTo: "O" };
          break;
        }
        case "r": {
          updates = {
            readingDirection: "rtl",
          };
          break;
        }
        case "s": {
          updates = { fitTo: "S" };
          break;
        }
        case "t": {
          updates = {
            readingDirection: "ttb",
          };
          break;
        }
        case "w": {
          updates = { fitTo: "W" };
          break;
        }
      }
      if (updates) {
        this._updateOpenPanelSettings(updates);
      }
      /*
       * metadata and close are attached to to title-toolbar
       * No default
       */
    },
  },
};
</script>

<style scoped lang="scss">
@forward "./expansion-panel-overrides";

/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  :deep(.v-expansion-panel) {
    background-color: rgb(var(--v-theme-background));
  }

  .scopePanelTitle {
    padding-left: 15px;
    padding-right: 10px;
    font-weight: bolder;
    color: rgb(var(--v-theme-text-disabled));
  }

  .intermediateTitleWrap {
    display: flex;
    flex-direction: column;
    line-height: 1.3;
  }

  .intermediateTitleMain {
    display: inline-flex;
    align-items: center;
  }

  .intermediateSubtitle {
    font-size: 0.75rem;
    font-weight: normal;
    opacity: 0.7;
  }

  :deep(.v-expansion-panel--active:not(:first-child)) {
    // Fix for default behavior that makes an unsightly margin on active
    margin-top: 0px;
  }

  :deep(.v-expansion-panel-text__wrapper) {
    padding-left: 10px;
    padding-right: 10px;
  }
}
</style>
