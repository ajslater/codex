/*
 * A saved view's options: the button on its row in the settings drawer's
 * "Load Saved View" menu, the OPDS icon beside it, and the dialog the
 * button opens, whose checkbox places the view on the OPDS start pages.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, test, vi } from "vitest";

vi.mock("@/plugins/router", () => ({
  default: { currentRoute: { value: { params: {}, query: {} } } },
}));
vi.mock("@/api/v4/browser", () => ({ getSavedSettingsList: vi.fn() }));

import BrowserSettingsSaved from "@/components/browser/drawer/browser-settings-saved.vue";
import vuetify from "@/plugins/vuetify";
import { useBrowserStore } from "@/stores/browser";

const SAVED = Object.freeze([
  Object.freeze({ pk: 3, name: "Added Recently", opdsStart: true }),
  Object.freeze({ pk: 7, name: "DC by Year", opdsStart: false }),
]);
const SIGNED_IN = Object.freeze({
  user: { pk: 1 },
  adminFlags: { opds: true },
});

const optionsButtons = () => [
  ...document.querySelectorAll(".savedSettingsOptionsBtn"),
];
const rows = () => [...document.querySelectorAll('[role="option"]')];
const dialog = () => document.querySelector(".savedSettingsOptions");
// The dialog's one checkbox: Show on OPDS start page.
const checkbox = () =>
  document.querySelector(".savedSettingsOptions input[type='checkbox']");
const buttonNamed = (text) =>
  [...document.querySelectorAll("button")].find(
    (button) => button.textContent.trim() === text,
  );

describe("saved view options", () => {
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

  const mountSaved = async (auth = SIGNED_IN) => {
    const pinia = createTestingPinia({
      initialState: { auth, browser: { savedSettingsList: SAVED } },
    });
    wrapper = mount(BrowserSettingsSaved, {
      attachTo: document.body,
      global: { plugins: [vuetify, pinia] },
    });
    // Open the combobox menu so its items render.
    await wrapper.find(".v-field").trigger("mousedown");
    await flushPromises();
    return useBrowserStore(pinia);
  };

  const openOptions = async (auth = SIGNED_IN) => {
    const store = await mountSaved(auth);
    optionsButtons()[1].click();
    await flushPromises();
    return store;
  };

  test("every view gets one options button, named for it", async () => {
    await mountSaved();

    expect(
      optionsButtons().map((button) => button.getAttribute("aria-label")),
    ).toStrictEqual(["Options for Added Recently", "Options for DC by Year"]);
    // Delete lives in the dialog now, not in the row.
    expect(document.querySelectorAll(".savedSettingsDeleteBtn")).toHaveLength(
      0,
    );
  });

  test("only a placed view shows the OPDS icon", async () => {
    await mountSaved();

    const [placed, unplaced] = rows();
    expect(placed.querySelector(".savedSettingsOpdsIcon")).not.toBeNull();
    expect(unplaced.querySelector(".savedSettingsOpdsIcon")).toBeNull();
  });

  test("the options button opens the dialog and doesn't load the view", async () => {
    const store = await openOptions();

    expect(dialog().textContent).toContain("DC by Year");
    expect(dialog().textContent).toContain("Show on OPDS start page");
    expect(dialog().textContent).toContain(
      "Adds this view to the start page of your OPDS reader apps.",
    );
    expect(checkbox().checked).toBe(false);
    expect(checkbox().disabled).toBe(false);
    expect(store.loadSavedSettings).not.toHaveBeenCalled();
  });

  test("ticking the checkbox places that view", async () => {
    const store = await openOptions();

    checkbox().click();
    await flushPromises();

    expect(store.setSavedSettingsOpdsStart).toHaveBeenCalledExactlyOnceWith(
      7,
      true,
    );
  });

  test("the checkbox follows the reloaded list", async () => {
    const store = await openOptions();
    expect(checkbox().checked).toBe(false);

    store.savedSettingsList = [SAVED[0], { ...SAVED[1], opdsStart: true }];
    await flushPromises();

    expect(checkbox().checked).toBe(true);
    expect(rows()[1].querySelector(".savedSettingsOpdsIcon")).not.toBeNull();
  });

  test("signed out, the checkbox is disabled and says why", async () => {
    await openOptions({ user: undefined, adminFlags: { opds: true } });

    expect(checkbox().disabled).toBe(true);
    expect(dialog().textContent).toContain(
      "Log in to show saved views in OPDS.",
    );
  });

  test("with OPDS off, the checkbox is disabled and says why", async () => {
    await openOptions({ user: { pk: 1 }, adminFlags: { opds: false } });

    expect(checkbox().disabled).toBe(true);
    expect(dialog().textContent).toContain(
      "OPDS is turned off on this server.",
    );
  });

  test("the dialog closes when the view leaves the list", async () => {
    const store = await openOptions();
    expect(dialog()).not.toBeNull();

    store.savedSettingsList = [SAVED[0]];
    await flushPromises();

    expect(dialog()).toBeNull();
  });

  test("Close closes the dialog", async () => {
    await openOptions();

    buttonNamed("Close").click();
    await flushPromises();

    expect(dialog()).toBeNull();
  });
});

export default {};
