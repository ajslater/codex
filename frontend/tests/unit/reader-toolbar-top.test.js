/*
 * ``reader-toolbar-top.vue`` owns the reader's one tags dialog. The
 * sidebar's Tags row asks for it through the reader store's one-shot
 * ``tagsDialogRequested``; the toolbar answers by opening the dialog and
 * clears the request either way. The ``m`` shortcut still opens it too.
 */
import { createTestingPinia } from "@pinia/testing";
import { shallowMount } from "@vue/test-utils";
import { afterEach, describe, expect, test, vi } from "vitest";
import { nextTick } from "vue";

import ReaderToolbarTop from "@/components/reader/toolbars/top/reader-toolbar-top.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";

const wrappers = [];

function mountToolbar(readerState = {}) {
  const openMetadata = vi
    .spyOn(ReaderToolbarTop.methods, "openMetadata")
    .mockImplementation(() => {});
  const pinia = createTestingPinia({
    initialState: {
      reader: { books: { current: { pk: 7 } }, ...readerState },
    },
  });
  const wrapper = shallowMount(ReaderToolbarTop, {
    global: { plugins: [pinia, vuetify] },
  });
  wrappers.push(wrapper);
  return { wrapper, openMetadata, reader: useReaderStore() };
}

afterEach(() => {
  for (const wrapper of wrappers) wrapper.unmount();
  wrappers.length = 0;
  vi.restoreAllMocks();
});

describe("ReaderToolbarTop tags dialog", () => {
  test("a request from the sidebar opens the dialog once", async () => {
    const { openMetadata, reader } = mountToolbar();
    reader.tagsDialogRequested = true;
    await nextTick();
    expect(openMetadata).toHaveBeenCalledOnce();
    expect(reader.tagsDialogRequested).toBe(false);

    // Clearing the request is not a second request.
    await nextTick();
    expect(openMetadata).toHaveBeenCalledOnce();
  });

  test("an empty reader clears the request without opening", async () => {
    const { openMetadata, reader } = mountToolbar({ empty: true });
    reader.tagsDialogRequested = true;
    await nextTick();
    expect(openMetadata).not.toHaveBeenCalled();
    expect(reader.tagsDialogRequested).toBe(false);
  });

  test("the m key still opens it", () => {
    const { openMetadata, wrapper } = mountToolbar();
    wrapper.vm._keyUpListener(
      { key: "m", stopPropagation() {} },
      { isModified: false },
    );
    expect(openMetadata).toHaveBeenCalledOnce();
  });
});

const TOOLBAR = Object.values(
  import.meta.glob("@/components/reader/toolbars/top/reader-toolbar-top.vue", {
    eager: true,
    import: "default",
    query: "?raw",
  }),
)[0];

// The text of the one scoped rule whose selector is given.
const rule = (selector) => {
  const start = TOOLBAR.indexOf(`\n${selector} {`);
  return start === -1 ? "" : TOOLBAR.slice(start, TOOLBAR.indexOf("}", start));
};

describe("ReaderToolbarTop review pill", () => {
  test("keeps its small look but takes taps across the 48px row", () => {
    expect(rule(".readerReviewButton")).toContain("overflow: visible;");
    const area = rule(".readerReviewButton::before");
    expect(area).toContain("height: 48px;");
    expect(area).toContain("position: absolute;");
    expect(area).toContain("inset-inline: 0;");
  });
});
