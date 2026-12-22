/*
 * The browser's page bar buttons are ``PaginationNavButton``'s one size,
 * the same full touch target as the reader's page bar: the bar's 48px
 * height and at least as wide.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { expect, test } from "vitest";
import { createRouter, createWebHistory } from "vue-router";

import BrowserNavButton from "@/components/browser/toolbars/nav/browser-nav-button.vue";
import vuetify from "@/plugins/vuetify";

const SOURCES = import.meta.glob("@/components/pagination-nav-button.vue", {
  eager: true,
  import: "default",
  query: "?raw",
});

test("the browser's page buttons are full size", async () => {
  const router = createRouter({
    history: createWebHistory(),
    routes: [
      {
        path: "/:collection/:parentIds",
        name: "browser",
        component: BrowserNavButton,
      },
    ],
  });
  router.push("/series/1?page=2");
  await router.isReady();
  const pinia = createTestingPinia({
    initialState: { browser: { page: { numPages: 3 } } },
  });
  const wrapper = mount(BrowserNavButton, {
    props: { back: true },
    global: { plugins: [router, vuetify, pinia] },
  });

  const btn = wrapper.findComponent({ name: "v-btn" });
  expect(btn.attributes("title")).toBe("Page 1");
  expect(btn.classes()).toContain("paginationNavButton");
  expect(btn.classes()).toContain("narrowButton");
  expect(btn.classes()).toContain("v-btn--density-default");
  expect(btn.classes()).toContain("v-btn--size-default");
});

test("the shared page button has one size and no option for another", () => {
  const [text] = Object.values(SOURCES);
  const template = text.slice(0, text.indexOf("</template>"));
  expect(template).not.toMatch(/density|size=/v);
  const rule = text.slice(text.indexOf(".paginationNavButton {"));
  expect(rule.slice(0, rule.indexOf("}"))).toMatch(
    /height: 48px;\s+min-width: 48px;/v,
  );
  expect(text).not.toContain("fullSize");
});
