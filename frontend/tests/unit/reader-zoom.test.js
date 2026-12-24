/*
 * Zooming the reader: which gesture sets which scale, that a zoomed page is
 * sized rather than transformed, and that the zoomed point stays put.
 *
 * happy-dom has no layout, so each page's box is given here and the scroll
 * that keeps a point still is worked out from it.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount, shallowMount } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";

import BooksWindow from "@/components/reader/books-window.vue";
import ImgPage from "@/components/reader/pager/page/page-img.vue";
import ScaleForScroll from "@/components/reader/pager/scale-for-scroll.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";

const PK = 7;
const PAGE = Object.freeze({ left: 400, top: 0, width: 600, height: 900 });
const SCALE_PROPERTY = "--codex-reader-scale";

const wrappers = [];

// Lays the page out as the browser would: its size follows the scale last
// drawn, and it moves against the scroll.
function layOut(wrapper) {
  const el = wrapper.find("img").element;
  const root = wrapper.element;
  el.getBoundingClientRect = () => {
    const scale = Number(root.style.getPropertyValue(SCALE_PROPERTY));
    const width = PAGE.width * scale;
    const height = PAGE.height * scale;
    const left = PAGE.left - root.scrollLeft;
    const top = PAGE.top - document.scrollingElement.scrollTop;
    return {
      left,
      top,
      width,
      height,
      right: left + width,
      bottom: top + height,
    };
  };
  el.getClientRects = () => [el.getBoundingClientRect()];
  return el;
}

function makePinia(scale) {
  return createTestingPinia({
    stubActions: false,
    initialState: {
      reader: {
        page: 2,
        clientSettings: { scale },
        // Seeded settings are returned as-is by getBookSettings.
        bookSettings: { [PK]: { fitToClass: { fitToScreen: true } } },
      },
    },
  });
}

function mountScaler({ scale = 1, slot } = {}) {
  return track(
    mount(ScaleForScroll, {
      attachTo: document.body,
      slots: { default: slot ?? "<div class='page'><img /></div>" },
      global: {
        plugins: [makePinia(scale), vuetify],
        directives: { dragScroller: {} },
      },
    }),
  );
}

function press(key, init = {}) {
  for (const type of ["keydown", "keyup"]) {
    document.dispatchEvent(
      new KeyboardEvent(type, { key, code: key, bubbles: true, ...init }),
    );
  }
}

function track(wrapper) {
  wrappers.push(wrapper);
  return wrapper;
}

afterEach(() => {
  for (const wrapper of wrappers) {
    wrapper.unmount();
  }
  wrappers.length = 0;
  document.scrollingElement.scrollTop = 0;
});

describe("ScaleForScroll double-click", () => {
  test.each([
    ["double-click zooms in one step", 1, false, 1.25],
    ["double-click stops at the last step", 4, false, 4],
    ["shift + double-click zooms out one step", 1.5, true, 1.25],
    ["shift + double-click stops at 100%", 1, true, 1],
    ["double-click steps on from between steps", 1.6, false, 1.75],
  ])("%s", async (_name, scale, shiftKey, expected) => {
    const wrapper = mountScaler({ scale });

    await wrapper.trigger("dblclick", { shiftKey });

    expect(useReaderStore().clientSettings.scale).toBe(expected);
    expect(wrapper.element.style.getPropertyValue(SCALE_PROPERTY)).toBe(
      String(expected),
    );
  });

  test("the reset icon returns to 100%", async () => {
    const wrapper = mountScaler({ scale: 2 });

    await wrapper.find(".resetIcon").trigger("click");

    expect(useReaderStore().clientSettings.scale).toBe(1);
    expect(wrapper.find(".resetIcon").exists()).toBe(false);
  });
});

describe("ScaleForScroll anchor", () => {
  test("the double-clicked point stays under the pointer", async () => {
    const wrapper = mountScaler();
    const el = layOut(wrapper);
    // 90% across the page and 80% down it.
    const at = { clientX: 940, clientY: 720 };

    await wrapper.trigger("dblclick", at);
    await flushPromises();

    const rect = el.getBoundingClientRect();
    expect(rect.width).toBe(750);
    expect(rect.left + rect.width * 0.9).toBeCloseTo(at.clientX);
    expect(rect.top + rect.height * 0.8).toBeCloseTo(at.clientY);
  });

  test("any other zoom keeps the centre of the window", async () => {
    const wrapper = mountScaler();
    const el = layOut(wrapper);
    const x = window.innerWidth / 2;
    const before = (x - PAGE.left) / PAGE.width;

    useReaderStore().setScale(2);
    await flushPromises();

    const rect = el.getBoundingClientRect();
    expect((x - rect.left) / rect.width).toBeCloseTo(before);
  });

  test("a dragged slider does not add up the rounding of each scroll", async () => {
    const wrapper = mountScaler();
    const el = layOut(wrapper);
    const root = wrapper.element;
    let scrollLeft = 0;
    // A browser scrolls by whole pixels.
    Object.defineProperty(root, "scrollLeft", {
      get: () => scrollLeft,
      set(value) {
        scrollLeft = Math.floor(value);
      },
    });
    const x = window.innerWidth / 2;
    const before = (x - PAGE.left) / PAGE.width;

    for (let percent = 105; percent <= 400; percent += 5) {
      useReaderStore().setScale(percent / 100);
      await flushPromises();
    }

    const rect = el.getBoundingClientRect();
    expect(Math.abs(rect.left + before * rect.width - x)).toBeLessThan(2);
  });

  test("a zoom with no page on screen does not scroll", async () => {
    const wrapper = mountScaler({ slot: "<div class='page'></div>" });

    useReaderStore().setScale(2);
    await flushPromises();

    expect(wrapper.element.scrollLeft).toBe(0);
    expect(wrapper.emitted("zoomStart")).toBeUndefined();
  });

  test("scrolling away ends the hold", async () => {
    const wrapper = mountScaler();
    layOut(wrapper);

    useReaderStore().setScale(2);
    await flushPromises();
    expect(wrapper.emitted("zoomEnd")).toBeUndefined();
    dispatchEvent(new Event("wheel"));

    expect(wrapper.emitted("zoomStart")).toHaveLength(1);
    expect(wrapper.emitted("zoomEnd")).toHaveLength(1);
  });
});

describe("ImgPage", () => {
  test("is sized from its fit and file width, not transformed", async () => {
    const wrapper = track(
      mount(ImgPage, {
        props: { book: { pk: PK }, src: "/page.jpg" },
        global: { plugins: [makePinia(2), vuetify] },
      }),
    );
    Object.defineProperty(wrapper.element, "naturalWidth", { value: 1988 });

    await wrapper.trigger("load");

    expect(wrapper.classes()).toContain("fitToScreen");
    expect(wrapper.element.style.transform).toBe("");
    expect(wrapper.element.style.getPropertyValue("--codex-page-width")).toBe(
      "1988px",
    );
    expect(wrapper.emitted("load")).toHaveLength(1);
  });
});

describe("BooksWindow zoom keys", () => {
  let store;

  beforeEach(() => {
    const pinia = makePinia(1.5);
    store = useReaderStore();
    vi.spyOn(store, "loadBooks").mockResolvedValue();
    vi.spyOn(store, "setBookChangeFlag").mockReturnValue();
    track(shallowMount(BooksWindow, { global: { plugins: [pinia, vuetify] } }));
  });

  test.each([
    ["+", 1.75],
    ["=", 1.75],
    ["-", 1.25],
    ["0", 1],
    ["9", 1.5],
  ])("%s sets the scale to %s", (key, expected) => {
    press(key);
    expect(store.clientSettings.scale).toBe(expected);
  });

  test.each([
    ["+", "ctrlKey"],
    ["=", "metaKey"],
    ["-", "ctrlKey"],
    ["0", "metaKey"],
  ])("%s with %s is left to the browser", (key, modifier) => {
    press(key, { [modifier]: true });
    expect(store.clientSettings.scale).toBe(1.5);
  });
});

export default {};
