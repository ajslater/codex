/*
 * The reader drawer's keyboard shortcuts write reading directions and fit
 * modes. Every value they send must be one the server accepts. The two page
 * key flips the open panel's own value, or what the reader shows when that
 * panel's scope inherits it.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import READER_CHOICES from "@/choices/reader-choices.json";
import ReaderSettingsScope from "@/components/reader/drawer/reader-settings-scope.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";

const DIRECTION_KEYS = Object.freeze(["l", "r", "t", "b"]);
const FIT_TO_KEYS = Object.freeze(["w", "h", "s", "o"]);
const TWO_PAGES_CASES = Object.freeze([
  {
    name: "an inheriting comic turns off the two pages it shows",
    openPanels: [],
    comic: { twoPages: null },
    shown: true,
    expected: ["updateComicSettings", false],
  },
  {
    name: "the default panel flips the default, whatever the comic holds",
    openPanels: ["global"],
    global: { twoPages: true },
    comic: { twoPages: null },
    shown: true,
    expected: ["updateGlobalSettings", false],
  },
  {
    name: "the comic panel flips the comic's own value",
    openPanels: ["comic", "global"],
    global: { twoPages: false },
    comic: { twoPages: false },
    shown: false,
    expected: ["updateComicSettings", true],
  },
  {
    name: "a collection panel flips its own value, not the comic's",
    openPanels: ["intermediate"],
    intermediate: { twoPages: true },
    comic: { twoPages: false },
    shown: false,
    expected: ["updateIntermediateSettings", false],
  },
]);
const UPDATE_ACTIONS = Object.freeze([
  "updateComicSettings",
  "updateIntermediateSettings",
  "updateGlobalSettings",
]);

function pressKeys(keys) {
  const pinia = createTestingPinia();
  const wrapper = mount(ReaderSettingsScope, {
    global: { plugins: [pinia, vuetify] },
  });
  for (const key of keys) {
    wrapper.vm._keyUpListener({ key, stopPropagation() {} });
  }
  return useReaderStore().updateComicSettings.mock.calls.map(
    ([updates]) => updates,
  );
}

function pressTwoPages({
  openPanels,
  global = {},
  intermediate,
  comic,
  shown,
}) {
  const pinia = createTestingPinia();
  const store = useReaderStore();
  store.globalSettings = global;
  if (intermediate) {
    store.intermediateInfo = { scopeType: "series", name: "Series" };
    store.intermediateSettings = intermediate;
  }
  store.books = { ...store.books, current: { pk: 1, settings: comic } };
  // What the reader shows: the merged settings of the open comic.
  store.activeSettings = { twoPages: shown };
  const wrapper = mount(ReaderSettingsScope, {
    global: { plugins: [pinia, vuetify] },
  });
  wrapper.vm.openPanels = openPanels;
  wrapper.vm._keyUpListener({ key: "2", stopPropagation() {} });
  return UPDATE_ACTIONS.flatMap((action) =>
    store[action].mock.calls.map(([updates]) => [action, updates.twoPages]),
  );
}

describe("ReaderSettingsScope keyboard shortcuts", () => {
  test("direction keys send every reading direction", () => {
    const sent = pressKeys(DIRECTION_KEYS).map(
      ({ readingDirection }) => readingDirection,
    );
    const choices = READER_CHOICES.READING_DIRECTION.map(({ value }) => value);
    expect(sent).toStrictEqual(["ltr", "rtl", "ttb", "btt"]);
    expect(new Set(sent)).toStrictEqual(new Set(choices));
  });

  test("fit keys send every fit mode", () => {
    const sent = pressKeys(FIT_TO_KEYS).map(({ fitTo }) => fitTo);
    const choices = READER_CHOICES.FIT_TO.map(({ value }) => value);
    expect(new Set(sent)).toStrictEqual(new Set(choices));
  });

  test.each(TWO_PAGES_CASES)(
    "two page key: $name",
    ({ expected, ...state }) => {
      expect(pressTwoPages(state)).toStrictEqual([expected]);
    },
  );
});

export default {};
