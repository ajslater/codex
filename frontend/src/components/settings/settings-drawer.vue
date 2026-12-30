<template>
  <v-navigation-drawer
    v-model="open"
    class="settingsDrawer"
    disable-route-watcher
    location="right"
    touchless
  >
    <div class="settingsDrawerContainer">
      <div id="topBlock">
        <header class="text-title-large settingsHeader">
          {{ title }}
        </header>
        <v-divider />
        <CodexListItem
          v-if="isFullscreenSupported"
          class="fullscreenItem"
          :prepend-icon="fullscreenIcon"
          :title="fullscreenTitle"
          @click="toggleFullscreen"
        />
        <slot v-if="isAuthorized" name="panel" />
        <v-divider v-if="isAuthorized" />
        <AuthMenu />
        <component :is="AdminMenu" v-if="isUserAdmin" />
        <v-divider />
      </div>
      <div id="scrollFooter" class="footer">
        <template v-if="isAuthorized">
          <ApiAccessButton />
          <ApiAccessDialog />
        </template>
        <DocsFooter />
      </div>
    </div>
    <template #append>
      <v-footer id="bottomFooter" class="footer">
        <VersionFooter />
      </v-footer>
    </template>
  </v-navigation-drawer>
</template>

<script>
import { mapActions, mapState } from "pinia";
import { defineAsyncComponent, markRaw } from "vue";

import ApiAccessButton from "@/components/api-access/api-access-button.vue";
import ApiAccessDialog from "@/components/api-access/api-access-dialog.vue";
import AuthMenu from "@/components/auth/auth-menu.vue";
import CodexListItem from "@/components/codex-list-item.vue";
import DocsFooter from "@/components/settings/docs-footer.vue";
import { useAppFullscreen } from "@/components/settings/use-app-fullscreen";
import VersionFooter from "@/components/settings/version-footer.vue";
import { useAuthStore } from "@/stores/auth";
import { useCommonStore } from "@/stores/common";
const AdminMenu = markRaw(
  defineAsyncComponent(
    () => import("@/components/admin/drawer/admin-menu.vue"),
  ),
);

export default {
  name: "SettingsDrawer",
  components: {
    ApiAccessButton,
    ApiAccessDialog,
    AuthMenu,
    CodexListItem,
    DocsFooter,
    VersionFooter,
  },
  props: {
    title: {
      type: String,
      required: true,
    },
  },
  setup() {
    return useAppFullscreen();
  },
  data() {
    return {
      AdminMenu,
    };
  },
  computed: {
    ...mapState(useAuthStore, ["isUserAdmin", "isAuthorized"]),
    ...mapState(useCommonStore, {
      isSettingsDrawerOpen: (state) => state.isSettingsDrawerOpen,
    }),
    open: {
      get() {
        return this.isSettingsDrawerOpen || !this.isAuthorized;
      },
      set(value) {
        this.setSettingsDrawerOpen(value);
      },
    },
  },
  methods: {
    ...mapActions(useCommonStore, ["setSettingsDrawerOpen"]),
  },
};
</script>

<style scoped lang="scss">
/* Layered: these rules beat Vuetify's component CSS by position,
 * and lose to a `color`/utility prop, which is the intended order. */
@layer codex-components {
  // Wider by the inset, so what is in it keeps its room.
  .settingsDrawer {
    width: calc(256px + var(--codex-safe-right)) !important;
  }

  .settingsDrawerContainer {
    padding-right: var(--codex-safe-right);
    position: relative !important;
    display: flex;
    flex-direction: column;
    height: 100%;
    background-color: rgb(var(--v-theme-background));
  }

  #topBlock {
    background-color: rgb(var(--v-theme-background));
  }

  .settingsHeader {
    margin-right: calc(-1 * var(--codex-safe-right));
    padding-top: max(10px, var(--codex-safe-top));
    padding-left: 15px;
    padding-bottom: 10px;
    background-color: rgb(var(--v-theme-surface-light));
    font-weight: bolder;
  }

  :deep(.v-list-item .v-icon) {
    color: rgb(var(--v-theme-icons-inactive));
    margin-right: 0.33em;
  }

  .footer {
    display: block;
    margin-top: auto;
    padding-top: 0px;
    font-size: small;
    text-align: center;
    color: rgb(var(--v-theme-text-disabled));
    background-color: rgb(var(--v-theme-surface));
  }

  #scrollFooter {
    padding-bottom: 0px;
  }

  #bottomFooter {
    padding-right: max(16px, var(--codex-safe-right));
    padding-bottom: max(5px, var(--codex-safe-bottom));
  }
}
</style>
