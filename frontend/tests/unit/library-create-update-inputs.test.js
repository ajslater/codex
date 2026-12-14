/*
 * The library Add/Edit inputs.
 *
 *   - Editing shows the folder as fixed text with a hint that says why and
 *     what to do when the comics move, and no folder picker: the server
 *     refuses a changed folder.
 *   - Adding shows the folder picker and no hint.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import LibraryCreateUpdateInputs from "@/components/admin/create-update-dialog/library-create-update-inputs.vue";
import AdminServerFolderTree from "@/components/admin/create-update-dialog/server-folder-tree.vue";
import vuetify from "@/plugins/vuetify";
import { useAdminStore } from "@/stores/admin";

const HINT =
  "A library's folder can't be changed. If the comics move, mount or link them at this path again. Deleting the library erases its reading progress for everyone.";
const OLD_ROW = Object.freeze({
  pk: 1,
  path: "/comics/a/very/long/path/that/must/wrap/inside/the/narrow/dialog",
  events: true,
  poll: true,
  readOnly: false,
  pollEvery: "01:00:00",
  groups: [],
});

function mountInputs(oldRow) {
  const pinia = createTestingPinia({
    initialState: {
      auth: { user: { isStaff: true } },
      admin: { libraries: oldRow ? [oldRow] : [], groups: [] },
    },
  });
  const store = useAdminStore(pinia);
  store.fetchFolders.mockResolvedValue({
    rootFolder: "/comics",
    parentFolder: "/",
    folders: [],
  });
  const props = oldRow ? { oldRow } : {};
  return mount(LibraryCreateUpdateInputs, {
    props,
    global: { plugins: [vuetify, pinia] },
  });
}

describe("the library Add/Edit inputs", () => {
  test("editing shows the fixed folder and why", async () => {
    const wrapper = mountInputs(OLD_ROW);
    await flushPromises();
    const text = wrapper.text();
    expect(text).toContain("Library Folder");
    expect(text).toContain(OLD_ROW.path);
    // Always shown, styled like the checkboxes' persistent hints.
    const hints = wrapper.findAll(".v-messages__message").map((m) => m.text());
    expect(hints).toContain(HINT);
    expect(wrapper.findComponent(AdminServerFolderTree).exists()).toBe(false);
  });

  test("adding shows the folder picker and no hint", async () => {
    const wrapper = mountInputs();
    await flushPromises();
    expect(wrapper.findComponent(AdminServerFolderTree).exists()).toBe(true);
    expect(wrapper.text()).not.toContain(HINT);
  });
});
