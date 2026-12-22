/*
 * ``name-list-editor.vue``, the drawer's list of named things to rename
 * and delete in place. Kept from the shelves drawer tests when shelves
 * folded into reading lists: inline rename that refuses a taken name and
 * sends nothing for an unchanged one, delete behind a confirmation, and
 * Enter mid IME composition renaming nothing. Real Vuetify is mounted.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, test } from "vitest";

import NameListEditor from "@/components/name-list-editor.vue";
import vuetify from "@/plugins/vuetify";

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

const ITEMS = Object.freeze([
  { pk: 1, name: "Favorites", count: 3 },
  { pk: 2, name: "Want to Read", count: 1 },
]);

const wrappers = [];

function mountEditor(props = {}) {
  const wrapper = mount(NameListEditor, {
    attachTo: document.body,
    global: { plugins: [vuetify] },
    props: {
      items: ITEMS,
      noun: "reading list",
      countNoun: "issue",
      ...props,
    },
  });
  wrappers.push(wrapper);
  return wrapper;
}

afterEach(() => {
  for (const wrapper of wrappers) {
    wrapper.unmount();
  }
  wrappers.length = 0;
});

describe("NameListEditor", () => {
  test("lists each name with its count; labels follow the noun", () => {
    const wrapper = mountEditor();
    expect(wrapper.text()).toContain("3 issues");
    expect(wrapper.text()).toContain("1 issue");
    expect(wrapper.find(".nameListRenameBtn").attributes("title")).toBe(
      "Rename reading list",
    );
    expect(wrapper.find(".nameListDeleteBtn").attributes("title")).toBe(
      "Delete reading list",
    );
  });

  test("counts are optional", () => {
    const wrapper = mountEditor({ items: [{ pk: 5, name: "Summer" }] });
    expect(wrapper.find(".v-list-item-subtitle").exists()).toBe(false);
  });

  test("says so when there is nothing", () => {
    const wrapper = mountEditor({ items: [], emptyText: "None yet" });
    expect(wrapper.text()).toContain("None yet");
  });

  test("renaming inline emits the trimmed name", async () => {
    const wrapper = mountEditor();
    await wrapper.findAll(".nameListRenameBtn")[0].trigger("click");
    const field = wrapper.find(".nameListEditField input");
    expect(field.element.value).toBe("Favorites");
    await field.setValue("  Best Of ");
    await wrapper.find(".nameListSaveBtn").trigger("click");
    expect(wrapper.emitted("rename")).toEqual([[{ pk: 1, name: "Best Of" }]]);
    expect(wrapper.find(".nameListEditField").exists()).toBe(false);
  });

  test("a rename to another item's name is refused", async () => {
    const wrapper = mountEditor();
    await wrapper.findAll(".nameListRenameBtn")[0].trigger("click");
    await wrapper.find(".nameListEditField input").setValue("Want to Read");
    expect(
      wrapper.find(".nameListSaveBtn").attributes("disabled"),
    ).toBeDefined();
    await wrapper.find(".nameListEditField input").trigger("keydown.enter");
    expect(wrapper.emitted("rename")).toBeUndefined();
  });

  test("an unchanged name or a cancel sends nothing", async () => {
    const wrapper = mountEditor();
    await wrapper.findAll(".nameListRenameBtn")[0].trigger("click");
    await wrapper.find(".nameListSaveBtn").trigger("click");
    await wrapper.findAll(".nameListRenameBtn")[1].trigger("click");
    await wrapper.find(".nameListCancelBtn").trigger("click");
    expect(wrapper.emitted("rename")).toBeUndefined();
  });

  test("delete asks first, then emits", async () => {
    const wrapper = mountEditor({ deleteHint: "No comic file changes." });
    await wrapper.findAll(".nameListDeleteBtn")[1].trigger("click");
    await flushPromises();
    const dialog = document.querySelector(".confirmDialog");
    expect(dialog.textContent).toContain(
      'Delete the reading list "Want to Read"? No comic file changes.',
    );
    expect(wrapper.emitted("delete")).toBeUndefined();
    dialog.querySelector(".confirmButton").click();
    await flushPromises();
    expect(wrapper.emitted("delete")).toEqual([[2]]);
  });

  test("cancelling the confirmation deletes nothing", async () => {
    const wrapper = mountEditor();
    await wrapper.findAll(".nameListDeleteBtn")[0].trigger("click");
    await flushPromises();
    document.querySelector(".confirmDialog .cancelButton").click();
    await flushPromises();
    expect(wrapper.emitted("delete")).toBeUndefined();
    expect(wrapper.vm.deleteTarget).toBeNull();
  });

  test("Enter while an IME composes renames nothing", async () => {
    const wrapper = mountEditor();
    await wrapper.findAll(".nameListRenameBtn")[0].trigger("click");
    const field = wrapper.find(".nameListEditField input");
    await field.setValue("Best Of");
    await field.trigger("keydown", { key: "Enter", isComposing: true });
    await field.trigger("keydown", { key: "Enter", keyCode: 229 });
    expect(wrapper.emitted("rename")).toBeUndefined();
    await field.trigger("keydown", { key: "Enter" });
    expect(wrapper.emitted("rename")).toEqual([[{ pk: 1, name: "Best Of" }]]);
  });

  test("by default a row is not a link and has no lead", () => {
    const wrapper = mountEditor();
    const row = wrapper.find(".nameListRow");
    expect(row.classes()).not.toContain("v-list-item--link");
    expect(row.classes()).not.toContain("v-list-item--active");
    expect(wrapper.find(".nameListLead").exists()).toBe(false);
    expect(wrapper.find(".nameListMenuBtn").exists()).toBe(false);
  });
});

/*
 * The bookmark menu's use: rows go somewhere, a page number leads the
 * title, Rename and Delete sit in a row menu, a name may be cleared or
 * repeated, and an unnamed item goes without asking.
 */
const BOOKMARKS = Object.freeze([
  { pk: 3, name: "", lead: 3, label: "Page 3" },
  { pk: 8, name: "Splash", lead: 8, label: "Splash" },
]);

function mountBookmarks() {
  return mountEditor({
    items: BOOKMARKS,
    noun: "bookmark",
    selectable: true,
    activePks: [8],
    optionsMenu: true,
    allowEmpty: true,
    uniqueNames: false,
    confirmUnnamedDelete: false,
  });
}

async function openRowMenu(wrapper, index) {
  await wrapper.findAll(".nameListMenuBtn")[index].trigger("click");
  await flushPromises();
  // A menu closed a moment ago may still be in the page, leaving.
  return [
    ...document.querySelectorAll(
      ".v-overlay--active .nameListMenu .v-list-item",
    ),
  ];
}

describe("NameListEditor for bookmarks", () => {
  test("rows lead with the page, show the label and mark the active one", () => {
    const wrapper = mountBookmarks();
    const rows = wrapper.findAll(".nameListRow");
    expect(rows.map((row) => row.find(".nameListLead").text())).toEqual([
      "3",
      "8",
    ]);
    expect(rows.map((row) => row.find(".v-list-item-title").text())).toEqual([
      "Page 3",
      "Splash",
    ]);
    expect(rows[0].classes()).not.toContain("v-list-item--active");
    expect(rows[1].classes()).toContain("v-list-item--active");
  });

  test("a click on a row selects it, not on its menu button", async () => {
    const wrapper = mountBookmarks();
    const row = wrapper.findAll(".nameListRow")[1];
    expect(row.classes()).toContain("v-list-item--link");
    await row.trigger("click");
    expect(wrapper.emitted("select")).toEqual([[8]]);
    await openRowMenu(wrapper, 0);
    expect(wrapper.emitted("select")).toEqual([[8]]);
  });

  test("the row menu holds only Rename and Delete", async () => {
    const wrapper = mountBookmarks();
    const items = await openRowMenu(wrapper, 0);
    expect(items.map((item) => item.textContent.trim())).toEqual([
      "Rename",
      "Delete",
    ]);
    expect(document.querySelector(".nameListMenu .v-divider")).toBeNull();
  });

  test("a rename may clear the name or repeat another's", async () => {
    const wrapper = mountBookmarks();
    let items = await openRowMenu(wrapper, 1);
    items[0].click();
    await flushPromises();
    const field = wrapper.find(".nameListEditField input");
    await field.setValue("  ");
    await wrapper.find(".nameListSaveBtn").trigger("click");
    expect(wrapper.emitted("rename")).toEqual([[{ pk: 8, name: "" }]]);

    await wrapper.setProps({
      items: [BOOKMARKS[0], { ...BOOKMARKS[1], name: "Same", label: "Same" }],
    });
    items = await openRowMenu(wrapper, 0);
    items[0].click();
    await flushPromises();
    await wrapper.find(".nameListEditField input").setValue("Same");
    expect(
      wrapper.find(".nameListSaveBtn").attributes("disabled"),
    ).toBeUndefined();
  });

  test("an unnamed item goes at once; a named one asks", async () => {
    const wrapper = mountBookmarks();
    let items = await openRowMenu(wrapper, 0);
    items[1].click();
    await flushPromises();
    expect(wrapper.emitted("delete")).toEqual([[3]]);
    expect(wrapper.vm.deleteTarget).toBeNull();

    items = await openRowMenu(wrapper, 1);
    items[1].click();
    await flushPromises();
    const dialog = document.querySelector(".confirmDialog");
    expect(dialog.textContent).toContain('Delete the bookmark "Splash"?');
    dialog.querySelector(".confirmButton").click();
    await flushPromises();
    expect(wrapper.emitted("delete")).toEqual([[3], [8]]);
  });
});
