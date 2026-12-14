/*
 * The Save View dialog's name field in the settings drawer.
 *
 * The server refuses a name over its limit. The field used to take any
 * length, so a long name closed the dialog and saved nothing.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, test, vi } from "vitest";

vi.mock("@/plugins/router", () => ({
  default: { currentRoute: { value: { params: {}, query: {} } } },
}));
vi.mock("@/api/v4/browser", () => ({ getSavedSettingsList: vi.fn() }));

import LIMITS from "@/choices/limits.json";
import BrowserSettingsSaved from "@/components/browser/drawer/browser-settings-saved.vue";
import vuetify from "@/plugins/vuetify";
import { useBrowserStore } from "@/stores/browser";

const MAX = LIMITS.maxNameLen;

const nameInput = () => document.querySelector(".saveNameField input");
const counter = () => document.querySelector(".saveNameField .v-counter");
const saveButton = () =>
  [...document.querySelectorAll(".saveDialog button")].find(
    (button) => button.textContent.trim() === "Save",
  );

const typeName = async (name) => {
  const input = nameInput();
  input.value = name;
  input.dispatchEvent(new Event("input"));
  await flushPromises();
};

describe("the Save View name field", () => {
  let wrapper;

  beforeAll(() => {
    // VOverlay reads the bare global; happy-dom has no visual viewport.
    globalThis.visualViewport ??= {
      width: 1024,
      height: 768,
      offsetLeft: 0,
      offsetTop: 0,
      scale: 1,
      addEventListener() {},
      removeEventListener() {},
    };
  });

  afterEach(() => {
    wrapper?.unmount();
    document.body.replaceChildren();
  });

  const openDialog = async () => {
    const pinia = createTestingPinia({
      initialState: { browser: { savedSettingsList: [] } },
    });
    wrapper = mount(BrowserSettingsSaved, {
      attachTo: document.body,
      global: { plugins: [vuetify, pinia] },
    });
    await wrapper.find(".savedSettingsSaveBtn").trigger("click");
    await flushPromises();
    return useBrowserStore(pinia);
  };

  test("the field stops at the server's limit", async () => {
    await openDialog();
    expect(nameInput().maxLength).toBe(MAX);
  });

  test("the field shows the limit", async () => {
    await openDialog();
    expect(counter().textContent).toContain(`0 / ${MAX}`);
    await typeName("Added Recently");
    expect(counter().textContent).toContain(`14 / ${MAX}`);
  });

  test("a name at the limit saves", async () => {
    const store = await openDialog();
    const name = "x".repeat(MAX);
    await typeName(name);
    expect(saveButton().disabled).toBe(false);
    saveButton().click();
    await flushPromises();
    expect(store.saveCurrentSettings).toHaveBeenCalledWith(name);
  });

  test("a name over the limit never reaches the server", async () => {
    const store = await openDialog();
    await typeName("x".repeat(MAX + 1));
    expect(saveButton().disabled).toBe(true);
    nameInput().dispatchEvent(new KeyboardEvent("keyup", { key: "Enter" }));
    await flushPromises();
    expect(store.saveCurrentSettings).not.toHaveBeenCalled();
  });

  test("a blank name never reaches the server", async () => {
    const store = await openDialog();
    await typeName(" ".repeat(3));
    expect(saveButton().disabled).toBe(true);
    nameInput().dispatchEvent(new KeyboardEvent("keyup", { key: "Enter" }));
    await flushPromises();
    expect(store.saveCurrentSettings).not.toHaveBeenCalled();
  });
});
