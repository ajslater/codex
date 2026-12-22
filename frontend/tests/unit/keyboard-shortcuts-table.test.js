/*
 * The reader's shortcut help must say what the keys do. Each Navigation row
 * is pinned to its keys and label, and every key in a page or book row is
 * pressed through the reader's own key handler to prove the label right.
 * The table describes left to right reading. The bookmark keys are listed for
 * a logged-in user only, as they work for no one else.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import BookmarkButton from "@/components/reader/bookmarks/bookmark-button.vue";
import KeyboardShortcutsTable from "@/components/reader/drawer/keyboard-shortcuts-table.vue";
import ReaderToolbarNav from "@/components/reader/toolbars/nav/reader-toolbar-nav.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

const BOOKMARK_ROWS = Object.freeze([
  { keys: ["a"], label: "Add or remove a bookmark on this page" },
  { keys: ["["], label: "Previous bookmark" },
  { keys: ["]"], label: "Next bookmark" },
]);

// What each bookmark key asks of the bookmarks store, on unmarked page 5.
const BOOKMARK_CALLS = Object.freeze({
  a: [["add", 5]],
  "[": [["goToAdjacent", "prev"]],
  "]": [["goToAdjacent", "next"]],
});

const BOOKMARK_ACTIONS = Object.freeze(["add", "goToAdjacent", "remove"]);

const NAVIGATION_ROWS = Object.freeze([
  { keys: ["k", "arrowleft", "shift+space"], label: "Previous page" },
  { keys: ["j", "arrowright", "space"], label: "Next page" },
  { keys: [","], label: "Previous only one page in two page mode." },
  { keys: ["."], label: "Next only one page in two page mode." },
  { keys: ["p"], label: "Previous Book" },
  { keys: ["n"], label: "Next Book" },
  { keys: ["esc"], label: "Close book" },
]);

// v-hotkey key names as the KeyboardEvent the reader receives.
const HOTKEY_EVENTS = Object.freeze({
  arrowleft: { key: "ArrowLeft" },
  arrowright: { key: "ArrowRight" },
  space: { key: " " },
  "shift+space": { key: " ", shiftKey: true },
});

const ACTIONS = Object.freeze([
  "routeToBook",
  "routeToDirection",
  "routeToDirectionOne",
]);

function expectedCall(label) {
  const direction = label.startsWith("Previous") ? "prev" : "next";
  if (label.endsWith("Book")) {
    return ["routeToBook", direction];
  }
  if (label.includes("only one page")) {
    return ["routeToDirectionOne", direction];
  }
  return ["routeToDirection", direction];
}

function mountTable(user) {
  const pinia = createTestingPinia({ initialState: { auth: { user } } });
  return mount(KeyboardShortcutsTable, {
    global: { plugins: [pinia, vuetify] },
  });
}

function pressKey(hotkey) {
  const pinia = createTestingPinia();
  const wrapper = mount(ReaderToolbarNav, {
    global: { plugins: [pinia, vuetify] },
  });
  const event = HOTKEY_EVENTS[hotkey] ?? { key: hotkey };
  wrapper.vm._keyUpListener({ ...event, stopPropagation() {} });
  const store = useReaderStore();
  const calls = ACTIONS.flatMap((action) =>
    store[action].mock.calls.map((args) => [action, ...args]),
  );
  wrapper.unmount();
  return calls;
}

function readNavigationRows() {
  return readRows(0);
}

function readRows(tableIndex) {
  const wrapper = mountTable({ id: 1 });
  const table = wrapper.findAll(".shortcutsTable")[tableIndex];
  return table.findAll("tr").map((row) => ({
    keys: row
      .findAllComponents({ name: "VHotkey" })
      .map((hotkey) => hotkey.props("keys")),
    label: row.findAll("td")[1].text(),
  }));
}

describe("KeyboardShortcutsTable navigation", () => {
  test("each row shows its keys and label", () => {
    expect(readNavigationRows()).toStrictEqual(NAVIGATION_ROWS);
  });

  test("each key in a page or book row does what its label says", () => {
    // Escape belongs to the top toolbar, not the nav toolbar's handler.
    const rows = readNavigationRows().filter(
      ({ label }) => label !== "Close book",
    );
    const pressed = rows.flatMap(({ keys, label }) =>
      keys.map((hotkey) => ({ hotkey, label, calls: pressKey(hotkey) })),
    );
    const expected = rows.flatMap(({ keys, label }) =>
      keys.map((hotkey) => ({ hotkey, label, calls: [expectedCall(label)] })),
    );
    expect(pressed).toHaveLength(10);
    expect(pressed).toStrictEqual(expected);
  });
});

function pressBookmarkKey(key) {
  const pinia = createTestingPinia({
    initialState: {
      reader: { page: 5 },
      readerBookmarks: { pk: 1, bookmarks: [] },
    },
  });
  const wrapper = mount(BookmarkButton, {
    global: { plugins: [pinia, vuetify] },
  });
  wrapper.vm._keyUpListener({ key, stopPropagation() {} });
  const store = useReaderBookmarksStore();
  const calls = BOOKMARK_ACTIONS.flatMap((action) =>
    store[action].mock.calls.map((args) => [action, ...args]),
  );
  wrapper.unmount();
  return calls;
}

describe("KeyboardShortcutsTable bookmarks", () => {
  test.each([
    ["a logged-in user", { id: 1 }, true],
    ["a visitor", undefined, false],
  ])("the section for %s", (_name, user, shown) => {
    const wrapper = mountTable(user);
    const sections = wrapper
      .findAll(".settingsSubHeader")
      .map((header) => header.text());
    expect(sections).toStrictEqual([
      "Navigation",
      ...(shown ? ["Bookmarks"] : []),
      "Fit Page To",
      "Other",
    ]);
    expect(wrapper.findAll(".shortcutsTable")).toHaveLength(sections.length);
    expect(wrapper.text().toLowerCase().includes("bookmark")).toBe(shown);
  });

  test("each row shows its key and label", () => {
    expect(readRows(1)).toStrictEqual(BOOKMARK_ROWS);
  });

  test("each key does what its label says", () => {
    const pressed = readRows(1).map(({ keys }) => ({
      key: keys[0],
      calls: pressBookmarkKey(keys[0]),
    }));
    expect(pressed).toStrictEqual(
      Object.entries(BOOKMARK_CALLS).map(([key, calls]) => ({ key, calls })),
    );
  });
});

export default {};
