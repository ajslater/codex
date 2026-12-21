/*
 * The reader's bookmark button and menu (``bookmark-menu.vue``) and the
 * passive ribbon shown with the toolbars hidden (``bookmark-ribbon.vue``).
 *
 * The button is outlined or filled by whether a page on screen is marked;
 * the menu ticks a page per visible page, lists the comic's bookmarks and
 * asks before removing one that has a name. Real Vuetify is mounted; the
 * store's actions are stubbed so each test sees what the menu asked for.
 */
import { mdiBookmark, mdiBookmarkOutline } from "@mdi/js";
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, test } from "vitest";

import BookmarkMenu from "@/components/reader/bookmarks/bookmark-menu.vue";
import BookmarkRibbon from "@/components/reader/bookmarks/bookmark-ribbon.vue";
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

function mountWith(
  component,
  { bookmarks = BOOKMARKS, page = 3, pages, showToolbars = true } = {},
) {
  const pinia = createTestingPinia({
    initialState: {
      reader: { page, showToolbars },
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

afterEach(() => {
  for (const wrapper of wrappers) {
    wrapper.unmount();
  }
  wrappers.length = 0;
});

describe("BookmarkMenu button", () => {
  test("is outlined when no page on screen is marked", () => {
    const { wrapper } = mountWith(BookmarkMenu, { page: 5 });
    const button = wrapper.find(".bookmarkButton");
    expect(button.classes()).not.toContain("bookmarkButtonOn");
    expect(button.attributes("aria-label")).toBe("Bookmarks");
    expect(button.find("path").attributes("d")).toBe(mdiBookmarkOutline);
  });

  test("is filled when a page on screen is marked", () => {
    // Two-page mode: page 3 is marked beside unmarked page 2.
    const { wrapper } = mountWith(BookmarkMenu, { page: 2, pages: [2, 3] });
    const button = wrapper.find(".bookmarkButton");
    expect(button.classes()).toContain("bookmarkButtonOn");
    expect(button.attributes("aria-label")).toBe("Bookmarked");
    expect(button.find("path").attributes("d")).toBe(mdiBookmark);
  });
});

describe("BookmarkMenu menu", () => {
  test("ticks one row per page on screen, then lists the bookmarks", async () => {
    const { wrapper } = mountWith(BookmarkMenu, { page: 2, pages: [2, 3] });
    const menu = await openMenu(wrapper);
    expect(pageRows(menu).map((row) => row.textContent.trim())).toEqual([
      "Bookmark page 2",
      "Bookmark page 3",
    ]);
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
    const { wrapper } = mountWith(BookmarkMenu, { bookmarks: [] });
    const menu = await openMenu(wrapper);
    expect(pageRows(menu)).toHaveLength(1);
    expect(menu.querySelector(".nameListEditor")).toBeNull();
  });

  test("ticking an unmarked page adds it and keeps the menu open", async () => {
    const { store, wrapper } = mountWith(BookmarkMenu, { page: 5 });
    const menu = await openMenu(wrapper);
    pageRows(menu)[0].click();
    await flushPromises();
    expect(store.add).toHaveBeenCalledWith(5);
    expect(wrapper.vm.open).toBe(true);
  });

  test("unticking an unnamed bookmark removes it at once", async () => {
    const { store, wrapper } = mountWith(BookmarkMenu, { page: 3 });
    const menu = await openMenu(wrapper);
    pageRows(menu)[0].click();
    await flushPromises();
    expect(store.remove).toHaveBeenCalledWith(3);
    expect(document.querySelector(".confirmDialog")).toBeNull();
  });

  test("unticking a named bookmark asks first", async () => {
    const { store, wrapper } = mountWith(BookmarkMenu, { page: 8 });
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

  test("a row goes to its page and closes the menu", async () => {
    const { store, wrapper } = mountWith(BookmarkMenu, { page: 0 });
    const menu = await openMenu(wrapper);
    menu.querySelectorAll(".nameListRow")[1].click();
    await flushPromises();
    expect(store.goTo).toHaveBeenCalledWith(8);
    expect(wrapper.vm.open).toBe(false);
  });

  test("a rename is sent for the row's page", () => {
    const { store, wrapper } = mountWith(BookmarkMenu);
    wrapper.vm.onRename({ pk: 8, name: "" });
    expect(store.rename).toHaveBeenCalledWith(8, "");
  });
});

function press(wrapper, key) {
  wrapper.vm._keyUpListener({ key });
}

describe("BookmarkMenu keys", () => {
  test("a toggles the current page; [ and ] step between bookmarks", async () => {
    const { store, wrapper } = mountWith(BookmarkMenu, { page: 5 });
    press(wrapper, "a");
    expect(store.add).toHaveBeenCalledWith(5);
    press(wrapper, "[");
    press(wrapper, "]");
    expect(store.goToAdjacent.mock.calls).toEqual([["prev"], ["next"]]);
  });

  test("a on a named bookmark asks before removing it", async () => {
    const { store, wrapper } = mountWith(BookmarkMenu, { page: 8 });
    press(wrapper, "a");
    await flushPromises();
    expect(store.remove).not.toHaveBeenCalled();
    expect(wrapper.vm.removeTarget).toBe(8);
  });
});

describe("BookmarkRibbon", () => {
  test("shows with the toolbars hidden and a page on screen marked", () => {
    const { wrapper } = mountWith(BookmarkRibbon, {
      page: 3,
      showToolbars: false,
    });
    expect(wrapper.find(".bookmarkRibbon").exists()).toBe(true);
    expect(wrapper.find(".bookmarkRibbon").attributes("aria-hidden")).toBe(
      "true",
    );
  });

  test("hides while the toolbars show; their button says it instead", () => {
    const { wrapper } = mountWith(BookmarkRibbon, {
      page: 3,
      showToolbars: true,
    });
    expect(wrapper.find(".bookmarkRibbon").exists()).toBe(false);
  });

  test("hides when no page on screen is marked", () => {
    const { wrapper } = mountWith(BookmarkRibbon, {
      page: 5,
      showToolbars: false,
    });
    expect(wrapper.find(".bookmarkRibbon").exists()).toBe(false);
  });
});
