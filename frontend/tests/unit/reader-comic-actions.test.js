/*
 * ``reader-comic-actions.vue``: the open comic's Tags and Reading Lists rows
 * at the top of the reader sidebar, where phones find them now that the top
 * toolbar has no room. Tags starts the lazy metadata import, closes the
 * sidebar and asks the toolbar, which owns the one tags dialog, to open it.
 * Reading Lists is the list checklist, accented when the comic is in a list
 * and absent for a visitor. Real Vuetify is mounted; store actions are
 * stubbed so each test sees what the rows asked for.
 */
import { mdiChevronRight, mdiPlaylistPlus, mdiTagOutline } from "@mdi/js";
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, test } from "vitest";

import ReaderComicActions from "@/components/reader/drawer/reader-comic-actions.vue";
import vuetify from "@/plugins/vuetify";
import { useCommonStore } from "@/stores/common";
import { useMetadataStore } from "@/stores/metadata";
import { useReaderStore } from "@/stores/reader";
import { LIST_ITEM_COLLECTIONS } from "@/stores/reading-lists";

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

const PK = 7;

const listHolding = (comics) => ({
  pk: 1,
  name: "Favorites",
  personal: true,
  editable: true,
  count: comics.length,
  items: Object.fromEntries(
    LIST_ITEM_COLLECTIONS.map((collection) => [
      collection,
      new Set(collection === "comics" ? comics : []),
    ]),
  ),
});

const wrappers = [];

function mountActions({
  loggedIn = true,
  lazyImportMetadata = true,
  hasMetadata = false,
  lists = [],
} = {}) {
  const pinia = createTestingPinia({
    initialState: {
      auth: {
        user: loggedIn ? { pk: 1 } : null,
        adminFlags: { lazyImportMetadata },
      },
      reader: { books: { current: { pk: PK, hasMetadata } } },
      readingLists: { myLists: lists, myListsLoaded: true },
    },
  });
  const wrapper = mount(ReaderComicActions, {
    attachTo: document.body,
    global: { plugins: [pinia, vuetify] },
  });
  wrappers.push(wrapper);
  return {
    wrapper,
    common: useCommonStore(),
    metadata: useMetadataStore(),
    reader: useReaderStore(),
  };
}

const icons = (row) =>
  row.findAll(".v-icon path").map((path) => path.attributes("d"));

afterEach(() => {
  for (const wrapper of wrappers) wrapper.unmount();
  wrappers.length = 0;
  document.body.replaceChildren();
});

describe("ReaderComicActions", () => {
  test("Tags then Reading Lists, with their icons", () => {
    const { wrapper } = mountActions();
    const rows = wrapper.findAll(".v-list-item");
    expect(rows.map((row) => row.text())).toEqual(["Tags", "Reading Lists"]);
    expect(icons(rows[0])).toEqual([mdiTagOutline]);
    expect(icons(rows[1])).toEqual([mdiPlaylistPlus, mdiChevronRight]);
  });

  test("Tags imports, closes the sidebar and asks for the dialog", async () => {
    const { wrapper, common, metadata, reader } = mountActions();
    await wrapper.find(".comicTagsItem").trigger("click");

    expect(metadata.lazyImport).toHaveBeenCalledExactlyOnceWith({
      collection: "comics",
      ids: [PK],
    });
    expect(common.setSettingsDrawerOpen).toHaveBeenCalledExactlyOnceWith(false);
    expect(reader.tagsDialogRequested).toBe(true);

    // The import starts once per comic, as the toolbar button's hover does.
    reader.tagsDialogRequested = false;
    await wrapper.find(".comicTagsItem").trigger("click");
    expect(metadata.lazyImport).toHaveBeenCalledOnce();
    expect(reader.tagsDialogRequested).toBe(true);
  });

  test.each([
    ["the admin flag is off", { lazyImportMetadata: false }],
    ["the comic has metadata", { hasMetadata: true }],
  ])("Tags imports nothing when %s", async (_name, options) => {
    const { wrapper, metadata, reader } = mountActions(options);
    await wrapper.find(".comicTagsItem").trigger("click");
    expect(metadata.lazyImport).not.toHaveBeenCalled();
    expect(reader.tagsDialogRequested).toBe(true);
  });

  test("Reading Lists is accented when the comic is in a list", () => {
    const off = mountActions().wrapper.find(".comicListsItem");
    expect(off.classes()).not.toContain("comicListsItemOn");

    const on = mountActions({ lists: [listHolding([PK])] }).wrapper.find(
      ".comicListsItem",
    );
    expect(on.classes()).toContain("comicListsItemOn");
  });

  test("a visitor gets Tags and no Reading Lists", () => {
    const { wrapper } = mountActions({ loggedIn: false });
    expect(wrapper.find(".comicTagsItem").exists()).toBe(true);
    expect(wrapper.find(".comicListsItem").exists()).toBe(false);
  });
});

const SOURCES = import.meta.glob("@/components/reader/drawer/*.vue", {
  query: "?raw",
  import: "default",
  eager: true,
});

describe("Reader sidebar order", () => {
  test("the comic's actions, a divider, settings, a divider, shortcuts", () => {
    const [panel] = Object.entries(SOURCES)
      .find(([file]) => file.endsWith("/reader-settings-panel.vue"))[1]
      .split("<script>", 1);
    const tags = panel
      .matchAll(/<(?<tag>[\w\-]+)/gv)
      .map(({ groups }) => groups.tag)
      .toArray();
    expect(tags).toEqual([
      "template",
      "ReaderComicActions",
      "DownloadPanel",
      "v-divider",
      "ReaderSettingsScope",
      "ReaderSettingsZoom",
      "ReaderSettingsReader",
      "v-divider",
      "ReaderKeyboardShortcutsPanel",
    ]);
  });
});
