/*
 * The reader's bookmark button (``bookmark-button.vue``) in the top toolbar
 * and the menu it opens (``bookmark-menu.vue``).
 *
 * The button is outlined or filled by whether a page on screen is marked;
 * the menu ticks a page per visible page, lists the comic's bookmarks and
 * asks before removing one that has a name. Real Vuetify is mounted; the
 * store's actions are stubbed so each test sees what the menu asked for.
 * Nothing of the feature is drawn over the page.
 */
import { mdiBookmark, mdiBookmarkOutline } from "@mdi/js";
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, test } from "vitest";

import BookmarkButton from "@/components/reader/bookmarks/bookmark-button.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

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

const BOOKMARKS = Object.freeze([
  { page: 3, name: "" },
  { page: 8, name: "Splash" },
]);

const wrappers = [];

function mountWith(component, { bookmarks = BOOKMARKS, page = 3, pages } = {}) {
  const pinia = createTestingPinia({
    initialState: {
      reader: { page },
      readerBookmarks: { pk: 1, bookmarks: [...bookmarks] },
    },
  });
  const store = useReaderBookmarksStore(pinia);
  store.visiblePages = pages ?? [page];
  const wrapper = mount(component, {
    attachTo: document.body,
    global: { plugins: [pinia, vuetify] },
  });
  wrappers.push(wrapper);
  return { store, wrapper };
}

async function openMenu(wrapper) {
  await wrapper.find(".bookmarkButton").trigger("click");
  await flushPromises();
  return document.querySelector(".bookmarkMenu");
}

function pageRows(menu) {
  return [...menu.querySelectorAll(".bookmarkPageRow")];
}

// A pointer press: Vuetify's click-outside reads the mousedown, then the click.
function pointerClick(el) {
  el.dispatchEvent(new MouseEvent("mousedown", { bubbles: true }));
  el.click();
}

afterEach(() => {
  for (const wrapper of wrappers) {
    wrapper.unmount();
  }
  wrappers.length = 0;
});

describe("BookmarkButton", () => {
  test("is outlined when no page on screen is marked", () => {
    const { wrapper } = mountWith(BookmarkButton, { page: 5 });
    const button = wrapper.find(".bookmarkButton");
    expect(button.classes()).not.toContain("bookmarkButtonOn");
    expect(button.attributes("aria-label")).toBe("Bookmarks");
    expect(button.find("path").attributes("d")).toBe(mdiBookmarkOutline);
  });

  test("is filled when a page on screen is marked", () => {
    // Two-page mode: page 3 is marked beside unmarked page 2.
    const { wrapper } = mountWith(BookmarkButton, { page: 2, pages: [2, 3] });
    const button = wrapper.find(".bookmarkButton");
    expect(button.classes()).toContain("bookmarkButtonOn");
    expect(button.attributes("aria-label")).toBe("Bookmarked");
    expect(button.find("path").attributes("d")).toBe(mdiBookmark);
  });
});

describe("BookmarkMenu menu", () => {
  test("ticks one row per page on screen, then lists the bookmarks", async () => {
    const { wrapper } = mountWith(BookmarkButton, { page: 2, pages: [2, 3] });
    const menu = await openMenu(wrapper);
    expect(menu.querySelector(".bookmarkMenuHeader").textContent.trim()).toBe(
      "Bookmarks",
    );
    expect(pageRows(menu).map((row) => row.textContent.trim())).toEqual([
      "Page 2",
      "Page 3",
    ]);
    // Read aloud, a row still says what ticking it does.
    expect(pageRows(menu).map((row) => row.getAttribute("aria-label"))).toEqual(
      ["Bookmark page 2", "Bookmark page 3"],
    );
    expect(
      pageRows(menu).map((row) => row.getAttribute("aria-checked")),
    ).toEqual(["false", "true"]);
    const rows = [...menu.querySelectorAll(".nameListRow")];
    expect(
      rows.map((row) => [
        row.querySelector(".nameListLead").textContent,
        row.querySelector(".v-list-item-title").textContent,
      ]),
    ).toEqual([
      ["3", "Page 3"],
      ["8", "Splash"],
    ]);
    // The page on screen is highlighted.
    expect(rows[0].classList).toContain("v-list-item--active");
    expect(rows[1].classList).not.toContain("v-list-item--active");
  });

  test("shows no list when the comic has no bookmarks", async () => {
    const { wrapper } = mountWith(BookmarkButton, { bookmarks: [] });
    const menu = await openMenu(wrapper);
    expect(pageRows(menu)).toHaveLength(1);
    expect(menu.querySelector(".nameListEditor")).toBeNull();
  });

  test("ticking an unmarked page adds it and keeps the menu open", async () => {
    const { store, wrapper } = mountWith(BookmarkButton, { page: 5 });
    const menu = await openMenu(wrapper);
    pageRows(menu)[0].click();
    await flushPromises();
    expect(store.add).toHaveBeenCalledWith(5);
    expect(wrapper.vm.open).toBe(true);
  });

  test("unticking an unnamed bookmark removes it at once", async () => {
    const { store, wrapper } = mountWith(BookmarkButton, { page: 3 });
    const menu = await openMenu(wrapper);
    pageRows(menu)[0].click();
    await flushPromises();
    expect(store.remove).toHaveBeenCalledWith(3);
    expect(document.querySelector(".confirmDialog")).toBeNull();
  });

  test("unticking a named bookmark asks first", async () => {
    const { store, wrapper } = mountWith(BookmarkButton, { page: 8 });
    const menu = await openMenu(wrapper);
    pageRows(menu)[0].click();
    await flushPromises();
    expect(store.remove).not.toHaveBeenCalled();
    const dialog = document.querySelector(".confirmDialog");
    expect(dialog.textContent).toContain('Delete the bookmark "Splash"?');
    dialog.querySelector(".confirmButton").click();
    await flushPromises();
    expect(store.remove).toHaveBeenCalledWith(8);
  });

  test.each([
    ["Cancel", ".cancelButton", false],
    ["Delete", ".confirmButton", true],
  ])(
    "answering the question with %s keeps the menu open",
    async (_label, selector, removed) => {
      const { store, wrapper } = mountWith(BookmarkButton, { page: 8 });
      const menu = await openMenu(wrapper);
      pageRows(menu)[0].click();
      await flushPromises();
      pointerClick(document.querySelector(`.confirmDialog ${selector}`));
      // Vuetify closes a menu clicked outside of on a timer.
      await new Promise((resolve) => setTimeout(resolve, 150));
      await flushPromises();
      expect(store.remove.mock.calls).toEqual(removed ? [[8]] : []);
      expect(wrapper.vm.open).toBe(true);
    },
  );

  test("a row goes to its page and closes the menu", async () => {
    const { store, wrapper } = mountWith(BookmarkButton, { page: 0 });
    const menu = await openMenu(wrapper);
    menu.querySelectorAll(".nameListRow")[1].click();
    await flushPromises();
    expect(store.goTo).toHaveBeenCalledWith(8);
    expect(wrapper.vm.open).toBe(false);
  });

  test("Rename from a row's menu keeps the bookmark menu open", async () => {
    const { wrapper } = mountWith(BookmarkButton, { page: 0 });
    const menu = await openMenu(wrapper);
    menu.querySelectorAll(".nameListMenuBtn")[1].click();
    await flushPromises();
    const rename = [
      ...document.querySelectorAll(
        ".v-overlay--active .nameListMenu .v-list-item",
      ),
    ].find((item) => item.textContent.trim() === "Rename");
    rename.click();
    // Vuetify closes a menu and then its parent, 40ms apart, after a click.
    await new Promise((resolve) => setTimeout(resolve, 150));
    await flushPromises();
    expect(wrapper.vm.open).toBe(true);
    const field = menu.querySelector(":scope .nameListEditField input");
    expect(field.value).toBe("Splash");
  });

  test("a rename is sent for the row's page", async () => {
    const { store, wrapper } = mountWith(BookmarkButton);
    await openMenu(wrapper);
    wrapper.findComponent({ name: "BookmarkMenu" }).vm.onRename({
      pk: 8,
      name: "",
    });
    expect(store.rename).toHaveBeenCalledWith(8, "");
  });
});

function press(wrapper, key) {
  wrapper.vm._keyUpListener({ key });
}

describe("BookmarkButton keys", () => {
  test("a toggles the current page; [ and ] step between bookmarks", async () => {
    const { store, wrapper } = mountWith(BookmarkButton, { page: 5 });
    press(wrapper, "a");
    expect(store.add).toHaveBeenCalledWith(5);
    press(wrapper, "[");
    press(wrapper, "]");
    expect(store.goToAdjacent.mock.calls).toEqual([["prev"], ["next"]]);
  });

  test("a on a named bookmark asks before removing it", async () => {
    const { store, wrapper } = mountWith(BookmarkButton, { page: 8 });
    press(wrapper, "a");
    await flushPromises();
    expect(store.remove).not.toHaveBeenCalled();
    expect(wrapper.vm.open).toBe(false);
    const dialog = document.querySelector(".confirmDialog");
    expect(dialog.textContent).toContain('Delete the bookmark "Splash"?');
  });
});

// Every source file, as text, to see where the feature is mounted.
const SOURCES = import.meta.glob(["@/**/*.vue", "@/**/*.js"], {
  eager: true,
  import: "default",
  query: "?raw",
});

const byName = (a, b) => a.localeCompare(b);

// The path below the source root, or the bare file name.
const fromSrc = (file) => file.slice(file.lastIndexOf("/src/") + 5);
const baseName = (file) => file.slice(file.lastIndexOf("/") + 1);
// The text of the one source file whose path ends so.
const source = (end) =>
  Object.entries(SOURCES).find(([file]) => file.endsWith(end))[1];

function importersOf(path) {
  return Object.entries(SOURCES)
    .filter(([, text]) =>
      text.includes(`"@/components/reader/bookmarks/${path}"`),
    )
    .map(([file]) => fromSrc(file))
    .toSorted(byName);
}

describe("Bookmark placement", () => {
  test("only the top toolbar mounts the button, and only it the menu", () => {
    expect(importersOf("bookmark-button.vue")).toEqual([
      "components/reader/toolbars/top/reader-toolbar-top.vue",
    ]);
    expect(importersOf("bookmark-menu.vue")).toEqual([
      "components/reader/bookmarks/bookmark-button.vue",
    ]);
    const files = Object.keys(SOURCES).filter((file) =>
      file.includes("/components/reader/bookmarks/"),
    );
    expect(files.map((file) => baseName(file)).toSorted(byName)).toEqual([
      "bookmark-button.vue",
      "bookmark-menu.vue",
    ]);
  });

  test("the button sits in the row between reading lists and tags", () => {
    const toolbar = source("/reader-toolbar-top.vue");
    const template = toolbar.slice(
      0,
      toolbar.indexOf("</template>\n\n<script"),
    );
    const at = (tag) => template.indexOf(tag);
    expect(at("<ReadingListMenu")).toBeGreaterThan(at("<v-toolbar-items"));
    expect(at("<BookmarkButton")).toBeGreaterThan(at("<ReadingListMenu"));
    expect(at("<MetadataDialog")).toBeGreaterThan(at("<BookmarkButton"));
    // Inside the toolbar, not hung from the header below it.
    expect(at("<BookmarkButton")).toBeLessThan(at("</v-toolbar>"));
  });

  test("no control in the row is drawn small or compact", () => {
    const toolbar = source("/reader-toolbar-top.vue");
    // From the spacer after Close Book to the title extension.
    const row = toolbar.slice(
      toolbar.indexOf("<v-spacer />"),
      toolbar.indexOf("#extension>"),
    );
    const button = source("/bookmarks/bookmark-button.vue");
    for (const text of [row, button.slice(0, button.indexOf("<script>"))]) {
      expect(text).not.toMatch(/\bsize="small"/v);
      expect(text).not.toMatch(/\bdensity="compact"/v);
    }
    // ScaleButton is compact on phones unless told otherwise.
    expect(row).toContain('<SettingsDrawerButton density="default" />');
    // The list menu's own button is small for cards; the row brings its own.
    expect(row).toMatch(/<ReadingListMenu[^>]*>\s*<template #activator=/v);
  });

  test("phones find Reading Lists and Tags in the sidebar instead", () => {
    const toolbar = source("/reader-toolbar-top.vue");
    expect(toolbar).toMatch(/class="readerListButton readerWideOnly"/v);
    const xs = toolbar.slice(
      toolbar.indexOf("$display-breakpoints, 'xs')}"),
      toolbar.indexOf("}\n}", toolbar.indexOf("$display-breakpoints, 'xs')}")),
    );
    expect(xs).toContain(".readerWideOnly");
    expect(xs).toContain("#readerToolbarTop :deep(.tagButton)");
    expect(xs).toContain("display: none");
    expect(source("/drawer/reader-settings-panel.vue")).toContain(
      "<ReaderComicActions />",
    );
  });
});
