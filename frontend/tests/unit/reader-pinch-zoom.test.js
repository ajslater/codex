/*
 * A pinch must never turn the reader's page. While the browser is pinch-zoomed
 * the turn zones are not shown and a swipe is a pan. A gesture that had two
 * fingers down at any point is not a swipe either, though Vuetify's touch
 * directive follows only one finger and calls it one.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount, RouterLinkStub } from "@vue/test-utils";
import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { nextTick } from "vue";

import BookChangeActivator from "@/components/reader/book-change-activator.vue";
import PageChangeLink from "@/components/reader/pager/page-change-link.vue";
import PagerHorizontal from "@/components/reader/pager/pager-horizontal.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";

const BOOK = Object.freeze({ pk: 7, maxPage: 9 });

const wrappers = [];
const viewport = Object.assign(new EventTarget(), { scale: 1 });

function mountReader(component, { page = 5, scale = 1, ...options } = {}) {
  const pinia = createTestingPinia({
    stubActions: false,
    initialState: {
      reader: {
        page,
        clientSettings: { scale },
        books: { current: BOOK, prev: { pk: 6 }, next: { pk: 8 } },
        // Seeded settings are returned as-is by getBookSettings.
        bookSettings: { [BOOK.pk]: { readingDirection: "ltr" } },
        routes: {
          prev: { pk: BOOK.pk, page: page - 1 },
          next: { pk: BOOK.pk, page: page + 1 },
          books: { prev: { pk: 6 }, next: { pk: 8 } },
        },
      },
    },
  });
  const wrapper = mount(component, {
    global: {
      plugins: [pinia, vuetify],
      mocks: { $route: { params: { pk: BOOK.pk }, query: { page } } },
      stubs: {
        BookChangeDrawer: true,
        HorizontalPages: true,
        RouterLink: RouterLinkStub,
      },
    },
    ...options,
  });
  wrappers.push(wrapper);
  return wrapper;
}

async function pinchTo(scale) {
  viewport.scale = scale;
  viewport.dispatchEvent(new Event("resize"));
  await nextTick();
}

beforeEach(() => {
  viewport.scale = 1;
  vi.stubGlobal("visualViewport", viewport);
});

afterEach(() => {
  for (const wrapper of wrappers) {
    wrapper.unmount();
  }
  wrappers.length = 0;
  vi.unstubAllGlobals();
});

describe.each([
  ["PageChangeLink", PageChangeLink, 5],
  ["BookChangeActivator", BookChangeActivator, BOOK.maxPage],
])("%s", (_name, component, page) => {
  const mountZone = (options) =>
    mountReader(component, { page, props: { direction: "next" }, ...options });

  test("its zone is hidden while the page is pinch-zoomed", async () => {
    const wrapper = mountZone();
    expect(wrapper.find(".changeColumn").exists()).toBe(true);

    await pinchTo(1.5);
    expect(wrapper.find(".changeColumn").exists()).toBe(false);

    await pinchTo(1.005);
    expect(wrapper.find(".changeColumn").exists()).toBe(true);
  });

  test("its zone is hidden when it opens already pinch-zoomed", () => {
    viewport.scale = 2;

    expect(mountZone().find(".changeColumn").exists()).toBe(false);
  });

  test.each([
    ["shown at 100% on a touch screen", "coarse", 1, true],
    ["hidden above it on a touch screen", "coarse", 1.05, false],
    ["shown above it with a mouse", "fine", 2, true],
  ])("its zone is %s", (_name, pointer, scale, isShown) => {
    vi.stubGlobal("matchMedia", (query) =>
      Object.assign(new EventTarget(), {
        matches: query === `(pointer: ${pointer})`,
      }),
    );

    const wrapper = mountZone({ scale });

    expect(wrapper.find(".changeColumn").exists()).toBe(isShown);
  });

  test("its zone comes back when the page is zoomed out", async () => {
    vi.stubGlobal("matchMedia", () =>
      Object.assign(new EventTarget(), { matches: true }),
    );
    const wrapper = mountZone({ scale: 2 });

    useReaderStore().setScale(1);
    await nextTick();

    expect(wrapper.find(".changeColumn").exists()).toBe(true);
  });

  test("its zone is shown where there is no visual viewport", () => {
    vi.stubGlobal("visualViewport");

    expect(mountZone().find(".changeColumn").exists()).toBe(true);
  });
});

test("the page zones are links that cannot be dragged", () => {
  const wrapper = mountReader(PageChangeLink, { props: { direction: "next" } });

  expect(wrapper.find(".changeColumn").attributes("draggable")).toBe("false");
});

describe("PagerHorizontal swipes", () => {
  const RIGHT = Object.freeze({ clientX: 300, clientY: 200 });
  const LEFT = Object.freeze({ clientX: 100, clientY: 205 });
  let routeToDirection, wrapper;

  // `down` is every finger on the screen after the event.
  const touch = (type, at, down) => {
    const event = new Event(type, { bubbles: true });
    Object.assign(event, { changedTouches: [at], touches: down });
    wrapper.find(".v-window__container").element.dispatchEvent(event);
  };

  beforeEach(() => {
    wrapper = mountReader(PagerHorizontal, { props: { book: BOOK } });
    routeToDirection = vi
      .spyOn(useReaderStore(), "routeToDirection")
      .mockReturnValue();
  });

  const swipe = (from, to) => {
    touch("touchstart", from, [from]);
    touch("touchmove", to, [to]);
    touch("touchend", to, []);
  };

  test.each([
    ["left", RIGHT, LEFT, "next"],
    ["right", LEFT, RIGHT, "prev"],
  ])("one finger to the %s turns the page", (_name, from, to, direction) => {
    swipe(from, to);

    expect(routeToDirection).toHaveBeenCalledExactlyOnceWith(direction);
  });

  test("two fingers never turn the page, whichever lifts first", () => {
    touch("touchstart", LEFT, [LEFT]);
    touch("touchstart", RIGHT, [LEFT, RIGHT]);
    touch("touchmove", RIGHT, [LEFT, RIGHT]);
    touch("touchend", LEFT, [RIGHT]);
    touch("touchend", LEFT, []);
    expect(routeToDirection).not.toHaveBeenCalled();

    // The next one-finger swipe is a swipe again.
    swipe(RIGHT, LEFT);
    expect(routeToDirection).toHaveBeenCalledOnce();
  });

  test("a second finger seen only while moving counts", () => {
    touch("touchstart", RIGHT, [RIGHT]);
    touch("touchmove", LEFT, [LEFT, RIGHT]);
    touch("touchend", LEFT, []);

    expect(routeToDirection).not.toHaveBeenCalled();
  });

  test("a pan of the pinch-zoomed page does not turn it", async () => {
    await pinchTo(2);
    swipe(RIGHT, LEFT);
    expect(routeToDirection).not.toHaveBeenCalled();

    await pinchTo(1);
    swipe(RIGHT, LEFT);
    expect(routeToDirection).toHaveBeenCalledOnce();
  });

  test("a touch does not reach the books window around it", () => {
    const outside = vi.fn();
    wrapper.element.parentElement.addEventListener("touchstart", outside);

    touch("touchstart", RIGHT, [RIGHT]);

    expect(outside).not.toHaveBeenCalled();
  });
});

export default {};
