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

function doubleTap(wrapper, at) {
  const { element } = wrapper.find("img");
  for (let tap = 0; tap < 2; tap++) {
    touch(element, "touchstart", [at]);
    touch(element, "touchend", [], [at]);
  }
}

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

function mountBooksWindow() {
  const pinia = makePinia(1.5);
  const store = useReaderStore();
  vi.spyOn(store, "loadBooks").mockResolvedValue();
  vi.spyOn(store, "setBookChangeFlag").mockReturnValue();
  return track(
    shallowMount(BooksWindow, { global: { plugins: [pinia, vuetify] } }),
  );
}

function mountScaler({ scale = 1, slot } = {}) {
  const booksWindow = document.createElement("div");
  booksWindow.id = "booksWindow";
  document.body.append(booksWindow);
  return track(
    mount(ScaleForScroll, {
      attachTo: booksWindow,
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

const toTouch = ({ x, y }, identifier) => ({
  identifier,
  clientX: x,
  clientY: y,
});

// Two fingers one above the other, `apart` around a point.
const fingers = ({ x, y }, apart) => [
  { x, y: y - apart / 2 },
  { x, y: y + apart / 2 },
];

function pinch(target, ...steps) {
  const [[start, apart], ...moves] = steps;
  touch(target, "touchstart", fingers(start, apart));
  for (const [at, distance] of moves) {
    touch(target, "touchmove", fingers(at, distance));
  }
}

// `touches` is every finger on the screen after the event.
function touch(target, type, touches, changed = touches) {
  const event = new Event(type, { bubbles: true, cancelable: true });
  Object.assign(event, {
    touches: touches.map((at, index) => toTouch(at, index)),
    changedTouches: changed.map((at, index) => toTouch(at, index)),
  });
  target.dispatchEvent(event);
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
  document.querySelector("#booksWindow")?.remove();
  vi.unstubAllGlobals();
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

  test("nothing is drawn over the zoomed page", () => {
    expect(mountScaler({ scale: 2 }).element.children).toHaveLength(1);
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

describe("ScaleForScroll pinch", () => {
  // 90% across the page and 80% down it.
  const START = Object.freeze({ x: 940, y: 720 });
  let setScale;

  const mountPinched = (options) => {
    const wrapper = mountScaler(options);
    setScale = vi.spyOn(useReaderStore(), "setScale");
    return { wrapper, el: layOut(wrapper), stage: wrapper.find(".page") };
  };
  const lift = (target) => touch(target, "touchend", [], fingers(START, 100));

  test("draws the page while the fingers move and zooms once they lift", async () => {
    const { wrapper, el, stage } = mountPinched();
    const end = { x: 900, y: 700 };

    // On the books window, as one on a page-turn zone is.
    const { parentElement: booksWindow } = wrapper.element;
    pinch(booksWindow, [START, 100], [START, 150], [end, 200]);
    await vi.waitFor(() =>
      expect(stage.element.style.transform).toContain("scale(2)"),
    );
    expect(setScale).not.toHaveBeenCalled();
    expect(wrapper.element.style.getPropertyValue(SCALE_PROPERTY)).toBe("1");
    expect(wrapper.emitted("zoomStart")).toHaveLength(1);

    touch(booksWindow, "touchend", fingers(end, 200).slice(0, 1));
    touch(booksWindow, "touchend", []);
    expect(stage.element.style.transform).toBe("");
    await flushPromises();

    expect(setScale).toHaveBeenCalledExactlyOnceWith(2);
    const rect = el.getBoundingClientRect();
    expect(rect.width).toBe(1200);
    expect(rect.left + rect.width * 0.9).toBeCloseTo(end.x);
    expect(rect.top + rect.height * 0.8).toBeCloseTo(end.y);
  });

  test("that ends where it began changes nothing", async () => {
    const { wrapper, stage } = mountPinched({ scale: 2 });
    wrapper.element.scrollLeft = 300;

    pinch(stage.element, [START, 100], [START, 180], [START, 100]);
    lift(stage.element);
    await flushPromises();

    expect(setScale).not.toHaveBeenCalled();
    expect(wrapper.element.scrollLeft).toBe(300);
    expect(stage.element.style.transform).toBe("");
    expect(wrapper.emitted("zoomEnd")).toHaveLength(1);
  });

  test("by two fingers that move together scrolls the page with them", async () => {
    const { wrapper, stage } = mountPinched({ scale: 2 });
    wrapper.element.scrollLeft = 300;

    pinch(stage.element, [START, 100], [{ x: 900, y: 650 }, 100]);
    lift(stage.element);
    await flushPromises();

    expect(setScale).not.toHaveBeenCalled();
    expect(wrapper.element.scrollLeft).toBe(340);
    expect(document.scrollingElement.scrollTop).toBe(70);
  });

  test("is taken by the page on screen, not one the pager keeps ready", () => {
    const { wrapper, stage } = mountPinched();
    const { element } = wrapper;
    element.parentElement.classList.add("v-window-item");

    pinch(stage.element, [START, 100], [START, 200]);
    lift(stage.element);
    expect(setScale).not.toHaveBeenCalled();

    element.parentElement.classList.add("v-window-item--active");
    pinch(stage.element, [START, 100], [START, 200]);
    lift(stage.element);
    expect(setScale).toHaveBeenCalledOnce();
  });
});

describe("ScaleForScroll double-tap", () => {
  test.each([
    ["zooms from 100% to 200%", 1, 2],
    ["returns to 100% from 200%", 2, 1],
    ["returns to 100% from any other zoom", 1.37, 1],
  ])("%s, once", async (_name, scale, expected) => {
    const wrapper = mountScaler({ scale });
    layOut(wrapper);
    const setScale = vi.spyOn(useReaderStore(), "setScale");

    doubleTap(wrapper, { x: 700, y: 400 });
    // Some browsers also call it a double-click.
    await wrapper.trigger("dblclick");

    expect(setScale).toHaveBeenCalledExactlyOnceWith(expected);
  });

  test("is the browser's while its own view is zoomed", async () => {
    const viewport = Object.assign(new EventTarget(), { scale: 2 });
    vi.stubGlobal("visualViewport", viewport);
    const wrapper = mountScaler();
    layOut(wrapper);
    const setScale = vi.spyOn(useReaderStore(), "setScale");

    doubleTap(wrapper, { x: 700, y: 400 });
    await wrapper.trigger("dblclick");
    expect(setScale).not.toHaveBeenCalled();

    viewport.scale = 1;
    viewport.dispatchEvent(new Event("resize"));
    doubleTap(wrapper, { x: 700, y: 400 });
    expect(setScale).toHaveBeenCalledExactlyOnceWith(2);
  });

  test("keeps the tapped point under the finger", async () => {
    const wrapper = mountScaler();
    const el = layOut(wrapper);

    doubleTap(wrapper, { x: 940, y: 720 });
    await flushPromises();

    const rect = el.getBoundingClientRect();
    expect(rect.left + rect.width * 0.9).toBeCloseTo(940);
    expect(rect.top + rect.height * 0.8).toBeCloseTo(720);
  });

  test("a mouse double-click after a touch still steps", async () => {
    const wrapper = mountScaler();
    touch(wrapper.element, "touchstart", [{ x: 1, y: 1 }]);
    touch(wrapper.element, "touchend", [], [{ x: 1, y: 1 }]);

    await wrapper.trigger("pointerdown", { pointerType: "mouse" });
    await wrapper.trigger("dblclick");

    expect(useReaderStore().clientSettings.scale).toBe(1.25);
  });
});

describe("ScaleForScroll in the vertical reader", () => {
  test("the virtual scroller learns the real place once the zoom is over", async () => {
    const wrapper = mountScaler({
      slot: `<div class='scroller'>
        <div style='padding-top: 100px'><div class='page'><img /></div></div>
      </div>`,
    });
    await wrapper.setProps({ verticalPage: 2 });
    layOut(wrapper);
    const scroller = wrapper.find(".scroller").element;
    const told = [];
    scroller.addEventListener("scroll", () => {
      told.push(scroller.scrollTop);
    });

    useReaderStore().setScale(2);
    await flushPromises();
    scroller.scrollTop = 750;
    scroller.dispatchEvent(new Event("scroll"));
    expect(new Set(told)).toEqual(new Set([101]));

    // Turning the page ends it, as scrolling does.
    await wrapper.setProps({ verticalPage: 3 });
    expect(told.at(-1)).toBe(750);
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

describe("BooksWindow", () => {
  test("lets the browser zoom its own view back, not in", async () => {
    // Opened with the view zoomed already, from another page.
    const viewport = Object.assign(new EventTarget(), { scale: 2 });
    vi.stubGlobal("visualViewport", viewport);
    const wrapper = mountBooksWindow();
    expect(wrapper.classes()).toContain("browserZoomed");

    viewport.scale = 1;
    viewport.dispatchEvent(new Event("resize"));
    await wrapper.vm.$nextTick();
    expect(wrapper.classes()).not.toContain("browserZoomed");
  });
});

describe("BooksWindow zoom keys", () => {
  let store;

  beforeEach(() => {
    mountBooksWindow();
    store = useReaderStore();
  });

  test.each([
    ["+", 1.75],
    ["=", 1.75],
    ["-", 1.25],
    ["_", 1.25],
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
    ["_", "ctrlKey"],
    ["0", "metaKey"],
  ])("%s with %s is left to the browser", (key, modifier) => {
    press(key, { [modifier]: true });
    expect(store.clientSettings.scale).toBe(1.5);
  });
});

export default {};
