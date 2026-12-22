/*
 * Page bookmarks are for logged-in users only. A visitor who may read gets no
 * bookmark button, no marks on the page slider and no bookmark keys, and the
 * reader asks the server for no list. Logging in or out with the reader open
 * brings them or takes them away.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, shallowMount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { nextTick } from "vue";

vi.mock("@/api/v4/reader", async (importOriginal) => ({
  ...(await importOriginal()),
  getBookmarks: vi.fn(),
}));

import * as READER_API from "@/api/v4/reader";
import ReaderToolbarNav from "@/components/reader/toolbars/nav/reader-toolbar-nav.vue";
import ReaderToolbarTop from "@/components/reader/toolbars/top/reader-toolbar-top.vue";
import vuetify from "@/plugins/vuetify";
import MainReader from "@/reader.vue";
import { useAuthStore } from "@/stores/auth";
import { useReaderStore } from "@/stores/reader";
import { useReaderBookmarksStore } from "@/stores/reader-bookmarks";

const PK = 7;
const USER = Object.freeze({ id: 1, username: "reader" });
const BOOKMARKS = Object.freeze([
  { page: 2, name: "" },
  { page: 5, name: "Splash" },
]);
// A mark shows no page number of its own, so its label starts with the page.
const MARKS = Object.freeze([
  { value: 2, label: "Page 2" },
  { value: 5, label: "Page 5 · Splash" },
]);

const wrappers = [];

function hasButton(wrapper) {
  return wrapper.findComponent({ name: "BookmarkButton" }).exists();
}

function mountReaderPart(component, { user, stubActions, stubs } = {}) {
  const pinia = createTestingPinia({
    stubActions,
    initialState: {
      auth: { adminFlags: { nonUsers: true }, user },
      reader: {
        books: { current: { pk: PK, maxPage: 10, settings: {} } },
        page: 5,
        showToolbars: true,
      },
    },
  });
  const wrapper = shallowMount(component, {
    global: { plugins: [pinia, vuetify], renderStubDefaultSlot: true, stubs },
  });
  wrappers.push(wrapper);
  return wrapper;
}

function tap(key) {
  for (const type of ["keydown", "keyup"]) {
    document.body.dispatchEvent(
      new KeyboardEvent(type, { bubbles: true, code: key, key }),
    );
  }
}

beforeEach(() => {
  READER_API.getBookmarks.mockReset();
  READER_API.getBookmarks.mockResolvedValue({ data: BOOKMARKS });
});

afterEach(() => {
  for (const wrapper of wrappers) wrapper.unmount();
  wrappers.length = 0;
});

describe("the top toolbar", () => {
  test("has the bookmark button while someone is logged in", async () => {
    const wrapper = mountReaderPart(ReaderToolbarTop);
    expect(hasButton(wrapper)).toBe(false);
    const auth = useAuthStore();
    auth.user = USER;
    await nextTick();
    expect(hasButton(wrapper)).toBe(true);
    auth.user = undefined;
    await nextTick();
    expect(hasButton(wrapper)).toBe(false);
  });

  test("takes the bookmark keys while someone is logged in", async () => {
    mountReaderPart(ReaderToolbarTop, { stubs: { BookmarkButton: false } });
    const store = useReaderBookmarksStore();
    const pressAll = () => {
      for (const key of ["a", "[", "]"]) tap(key);
      return [store.add.mock.calls, store.goToAdjacent.mock.calls];
    };
    expect(pressAll()).toStrictEqual([[], []]);
    const auth = useAuthStore();
    auth.user = USER;
    await nextTick();
    const calls = [[[5]], [["prev"], ["next"]]];
    expect(pressAll()).toStrictEqual(calls);
    // Logged out again, nothing is added to them.
    auth.user = undefined;
    await nextTick();
    expect(pressAll()).toStrictEqual(calls);
  });
});

describe("the page slider", () => {
  test.each([
    ["a logged-in user", USER, MARKS],
    ["a visitor", undefined, []],
  ])("the marks of %s", async (_name, user, marks) => {
    const wrapper = mountReaderPart(ReaderToolbarNav, {
      stubActions: false,
      user,
    });
    await useReaderBookmarksStore().load(PK);
    await nextTick();
    const slider = wrapper.findComponent({ name: "PaginationSlider" });
    expect(slider.props("marks")).toStrictEqual([...marks]);
  });
});

describe("the open reader", () => {
  test("loads the list at login and empties it at logout", async () => {
    mountReaderPart(MainReader, {
      stubActions: ["loadGlobalSettings", "flushReadStateWrite"],
    });
    // The page resets the reader store as it is made.
    useReaderStore().$patch({ books: { current: { pk: PK } } });
    const store = useReaderBookmarksStore();
    expect(READER_API.getBookmarks).not.toHaveBeenCalled();

    const auth = useAuthStore();
    auth.user = USER;
    await flushPromises();
    expect(READER_API.getBookmarks).toHaveBeenCalledExactlyOnceWith(PK);
    expect(store.bookmarks).toStrictEqual([...BOOKMARKS]);

    auth.user = undefined;
    await flushPromises();
    expect(READER_API.getBookmarks).toHaveBeenCalledOnce();
    expect(store.bookmarks).toStrictEqual([]);
  });
});
