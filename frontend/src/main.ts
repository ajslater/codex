import "vuetify/styles"; // Global CSS has to be imported

import "@/styles/global.scss";

import { createHead, VueHeadMixin } from "@unhead/vue/client";
import { createApp } from "vue";

import App from "@/app.vue";
import dragScrollDirective from "@/plugins/drag-scroll";
import router from "@/plugins/router";
import vuetify from "@/plugins/vuetify";
import { setupStore } from "@/stores/store";

const app = createApp(App);

app.config.performance = import.meta.env.PROD;

app.use(vuetify);
setupStore(app);
app.use(router);
app.use(createHead());
app.mixin(VueHeadMixin);
app.directive("drag-scroller", dragScrollDirective);

try {
  await router.isReady();
  app.mount("#App");
  // Safari on an iPhone or iPad, not opened from the Home Screen. A Mac has no
  // touch points and no launch image.
  if (
    "standalone" in navigator &&
    !navigator.standalone &&
    navigator.maxTouchPoints > 0
  ) {
    const { addLaunchImages } = await import("@/launch-image");
    addLaunchImages();
  }
} catch (error) {
  console.error(error);
}

export default app;
