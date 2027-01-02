/*
 * Only the clear button may reset the sort. Enter and the magnifier pass
 * their event to the handler, which once read as "clear": refining a search
 * with Enter dropped its relevance order for Name.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import BrowserSearchCombobox from "@/components/browser/toolbars/search/search-combobox.vue";
import vuetify from "@/plugins/vuetify";
import { useBrowserStore } from "@/stores/browser";

function mountSearch() {
  const pinia = createTestingPinia();
  const store = useBrowserStore();
  store.settings.search = "batman";
  const wrapper = mount(BrowserSearchCombobox, {
    global: { plugins: [vuetify, pinia] },
  });
  return { store, wrapper };
}

describe("BrowserSearchCombobox", () => {
  test("Enter searches and leaves the sort alone", async () => {
    const { store, wrapper } = mountSearch();

    const input = wrapper.find("input#searchbox");
    await input.setValue("batman 1940");
    await input.trigger("keyup.enter");

    expect(store.setSettings).toHaveBeenLastCalledWith({
      search: "batman 1940",
    });
  });

  test("the magnifier searches and leaves the sort alone", async () => {
    const { store, wrapper } = mountSearch();

    await wrapper.find(".v-field__prepend-inner .v-icon").trigger("click");

    expect(store.setSettings).toHaveBeenLastCalledWith({ search: "batman" });
  });

  test("the clear button ends the search and resets the sort", async () => {
    const { store, wrapper } = mountSearch();

    await wrapper.find(".v-field__clearable .v-icon").trigger("click");

    expect(store.setSettings).toHaveBeenLastCalledWith({
      search: "",
      orderBy: "sort_name",
      orderReverse: false,
    });
  });
});

export default {};
