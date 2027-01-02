<template>
  <header id="adminHeader" :class="{ drawerMargin: !mdAndDown }">
    <AppBanner />
    <v-toolbar id="titleBar" flat density="compact">
      <span id="buttonSpacer" />
      <v-toolbar-title id="adminTitle"> Codex Administration </v-toolbar-title>
      <OnlineTagReviewButton />
      <SettingsDrawerButton
        :key="mdAndDown"
        class="adminSettingsButton"
        :class="{ invisible: !mdAndDown }"
        :disabled="!mdAndDown"
      />
    </v-toolbar>
    <v-tabs class="adminTabs" grow show-arrows>
      <v-tab
        v-for="tab in TABS"
        :key="tab"
        v-model="activeTab"
        :to="tabSlug(tab)"
      >
        {{ tab }}
      </v-tab>
    </v-tabs>
  </header>
</template>
<script>
import { mapWritableState } from "pinia";
import { capitalCase } from "text-case";

import AppBanner from "@/components/banner.vue";
import OnlineTagReviewButton from "@/components/online-tag/review-button.vue";
import SettingsDrawerButton from "@/components/settings/button.vue";
import { TABS, useAdminStore } from "@/stores/admin";
export default {
  name: "AdminTitleToolbar",
  components: {
    AppBanner,
    OnlineTagReviewButton,
    SettingsDrawerButton,
  },
  data() {
    return {
      TABS,
    };
  },
  head() {
    const title = "Admin / " + this.activeTab;
    const content = `Admin tab for ${this.activeTab}`;
    return {
      title,
      meta: [{ name: "description", content }],
    };
  },
  computed: {
    ...mapWritableState(useAdminStore, ["activeTab"]),
    mdAndDown() {
      return this.$vuetify.display.mdAndDown;
    },
  },
  watch: {
    $route(to) {
      const parts = to.path.split("/");
      const lastPart = parts.at(-1);
      this.activeTab = capitalCase(lastPart);
    },
  },
  methods: {
    tabSlug(tab) {
      return tab.toLowerCase().replaceAll(/\s+/gu, "-");
    },
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  #adminHeader {
    position: fixed;
    top: 0px;
    z-index: 10;
    display: block;
    width: 100%;
  }

  .drawerMargin {
    // The drawer is always open here, and it has the right edge.
    width: calc(100% - 256px - var(--codex-safe-right)) !important;
  }

  .invisible {
    visibility: hidden;
  }

  #buttonSpacer {
    width: 48px;
  }

  #titleBar {
    padding-top: var(--codex-safe-top);
  }

  #titleBar,
  .adminTabs {
    padding-left: var(--codex-safe-left);
    padding-right: var(--codex-safe-right);
  }

  .drawerMargin #titleBar,
  .drawerMargin .adminTabs {
    padding-right: 0px;
  }

  #adminTitle {
    text-align: center;
  }

  .adminSettingsButton {
    margin: 0px !important;
  }

  .adminTabs {
    background-color: rgb(var(--v-theme-surface));
  }

  :deep(.tabHeader) {
    padding: 10px;
  }

  :deep(.v-tab) {
    color: rgb(var(--v-theme-text-primary));
  }
}
</style>
