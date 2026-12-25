<template>
  <header id="codexHeadToolbarWrapper">
    <AppBanner />
    <BrowserTopToolbar class="codexHeadToolbar" />
    <BrowserSearchToolbar class="codexHeadToolbar" />
    <BrowserBreadcrumbsToolbar class="codexHeadToolbar" />
    <BrowserTitleToolbar class="codexHeadToolbar" />
    <BrowserSelectManyToolbar class="codexHeadToolbar" />
  </header>
</template>

<script>
import BrowserBreadcrumbsToolbar from "@/components/browser/toolbars/breadcrumbs/browser-toolbar-breadcrumbs.vue";
import BrowserTitleToolbar from "@/components/browser/toolbars/browser-toolbar-title.vue";
import BrowserSearchToolbar from "@/components/browser/toolbars/search/browser-toolbar-search.vue";
import BrowserSelectManyToolbar from "@/components/browser/toolbars/select-many/browser-toolbar-select-many.vue";
import AppBanner from "@/components/banner.vue";
import BrowserTopToolbar from "@/components/browser/toolbars/top/browser-toolbar-top.vue";

export default {
  name: "BrowserHeader",
  components: {
    AppBanner,
    BrowserBreadcrumbsToolbar,
    BrowserSearchToolbar,
    BrowserSelectManyToolbar,
    BrowserTopToolbar,
    BrowserTitleToolbar,
  },
};
</script>

<style scoped lang="scss">
@use "vuetify/styles/settings/variables" as vuetify;
@use "sass:map";

#codexHeadToolbarWrapper {
  z-index: 100;
  position: fixed;
  width: 100vw;
}

// Only the top toolbar touches the top edge, and it pads that itself.
.codexHeadToolbar {
  padding-top: 5px;
  padding-left: max(10px, var(--codex-safe-left));
  padding-right: max(10px, var(--codex-safe-right));
}

@media #{map.get(vuetify.$display-breakpoints, 'sm-and-down')} {
  .codexHeadToolbar {
    padding-top: 0px;
    padding-left: max(5px, var(--codex-safe-left));
    padding-right: max(5px, var(--codex-safe-right));
  }
}
</style>
