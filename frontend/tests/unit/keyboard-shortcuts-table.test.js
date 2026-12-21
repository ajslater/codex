/*
 * The reader's shortcut help must say what the keys do. Each Navigation row
 * is pinned to its keys and label, and every key in a page or book row is
 * pressed through the reader's own key handler to prove the label right.
 * The table describes left to right reading.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import KeyboardShortcutsTable from "@/components/reader/drawer/keyboard-shortcuts-table.vue";
import ReaderToolbarNav from "@/components/reader/toolbars/nav/reader-toolbar-nav.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";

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
  const wrapper = mount(KeyboardShortcutsTable, {
    global: { plugins: [vuetify] },
  });
  const table = wrapper.findAll(".shortcutsTable")[0];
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

export default {};
