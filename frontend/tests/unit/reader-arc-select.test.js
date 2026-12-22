/*
 * Tests for the reader's reading-order picker.
 *
 * Behavior locked in here:
 *   - An alternate-series arc ("reprints") renders with its own subtitle.
 *     Subtitles otherwise come from the browse TOP_COLLECTION labels, which
 *     have no "reprints" key — singularizing that undefined used to throw.
 *   - Browse-collection arcs keep their singularized subtitles.
 *   - The control says it is the Reading Order: in a tooltip that also names
 *     the current choice, on an element around the select because the select
 *     itself lets the pointer through, and in a heading in the open menu.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, test } from "vitest";

import ReaderArcSelect from "@/components/reader/toolbars/top/reader-arc-select.vue";
import ToolbarSelect from "@/components/toolbar-select.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";

const ARCS = Object.freeze({
  series: { 1: { name: "Saga" } },
  volumes: { 2: { name: "2012" }, 3: { name: null } },
  arcs: { 5: { name: "Image Firsts" } },
  reprints: { "2,3": { name: "Crossover" } },
});
const SERIES_ARC = Object.freeze({ collection: "series", ids: "1" });

const wrappers = [];

function mountArcSelect(arcs, arc = SERIES_ARC) {
  const pinia = createTestingPinia({
    initialState: { reader: { arcs, arc } },
  });
  const wrapper = mount(ReaderArcSelect, {
    attachTo: document.body,
    global: { plugins: [pinia, vuetify] },
  });
  wrappers.push(wrapper);
  return wrapper;
}

async function openMenu(wrapper) {
  await wrapper.find(".v-field").trigger("mousedown");
  await flushPromises();
  return document.querySelector(".v-select__content .v-list");
}

beforeAll(() => {
  // VOverlay reads the bare global, which happy-dom does not have.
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

afterEach(() => {
  for (const wrapper of wrappers) {
    wrapper.unmount();
  }
  wrappers.length = 0;
});

describe("reader arc select", () => {
  test("a reprint arc gets its own subtitle and icon", () => {
    const wrapper = mountArcSelect({
      series: { 1: { name: "Ser" } },
      reprints: { "2,3": { name: "Crossover" } },
    });
    const items = wrapper.vm.items;
    const reprint = items.find((item) => item.collection === "reprints");
    expect(reprint).toBeTruthy();
    expect(reprint.subtitle).toBe("Reprints");
    expect(reprint.title).toBe("Crossover");
    expect(reprint.prependIcon).toBeTruthy();
  });

  test("browse collections keep their singularized subtitles", () => {
    const wrapper = mountArcSelect({
      series: { 1: { name: "Ser" } },
      arcs: { 5: { name: "The Big One" } },
      reprints: { "2,3": { name: "Crossover" } },
    });
    const byCollection = Object.fromEntries(
      wrapper.vm.items.map((item) => [item.collection, item.subtitle]),
    );
    expect(byCollection.series).toBe("Series");
    expect(byCollection.arcs).toBe("Reading List");
    expect(byCollection.reprints).toBe("Reprints");
  });
});

describe("reader arc select tooltip", () => {
  test.each([
    ["a series", "series", [1], "Reading Order: Saga (Series)"],
    ["a volume", "volumes", [2], "Reading Order: 2012 (Volume)"],
    ["a volume with no number", "volumes", [3], "Reading Order: Volume"],
    [
      "a reading list",
      "arcs",
      [5],
      "Reading Order: Image Firsts (Reading List)",
    ],
    ["reprints", "reprints", [2, 3], "Reading Order: Crossover (Reprints)"],
  ])("names %s", (_name, collection, ids, tooltip) => {
    const wrapper = mountArcSelect(ARCS, { collection, ids });
    expect(wrapper.attributes("title")).toBe(tooltip);
  });

  test("is the name alone with nothing loaded", () => {
    const wrapper = mountArcSelect({}, { collection: "series", ids: [] });
    expect(wrapper.attributes("title")).toBe("Reading Order");
  });

  test("follows the choice", async () => {
    const wrapper = mountArcSelect(ARCS);
    useReaderStore().arc = { collection: "arcs", ids: [5] };
    await wrapper.vm.$nextTick();
    expect(wrapper.attributes("title")).toBe(
      "Reading Order: Image Firsts (Reading List)",
    );
  });

  test("is on an element around the select, enabled or disabled", () => {
    for (const [arcs, disabled] of [
      [ARCS, false],
      [{ series: ARCS.series }, true],
    ]) {
      const wrapper = mountArcSelect(arcs);
      const select = wrapper.find(".v-select");
      expect(select.classes("v-input--disabled")).toBe(disabled);
      expect(select.findAll("[title]")).toHaveLength(0);
      expect(select.element.parentElement.closest("[title]").title).toBe(
        "Reading Order: Saga (Series)",
      );
    }
  });

  test("the select's accessible name is the same", () => {
    const input = mountArcSelect(ARCS).find("input:not([type=hidden])");
    expect(input.attributes("aria-label")).toBe("Reading Order");
  });
});

describe("reader arc select menu", () => {
  test("starts with a heading that is no choice", async () => {
    const list = await openMenu(mountArcSelect(ARCS));
    const heading = list.firstElementChild;
    expect(heading.textContent).toBe("Reading Order");
    expect(heading.classList).toContain("v-list-subheader");
    expect(heading.matches("[tabindex], [role=option]")).toBe(false);
    expect(list.querySelectorAll("[role=option]")).toHaveLength(5);

    heading.click();
    await flushPromises();
    expect(useReaderStore().loadBooks).not.toHaveBeenCalled();
  });

  test("its list has the control's name", async () => {
    const list = await openMenu(mountArcSelect(ARCS));
    expect(list.getAttribute("aria-label")).toBe("Reading Order");
    expect(list.hasAttribute("aria-labelledby")).toBe(false);
  });
});

describe("toolbar select", () => {
  test("without its caption puts no title on the select", () => {
    const wrapper = mount(ToolbarSelect, {
      props: { selectLabel: "order", hideLabel: true },
      global: { plugins: [vuetify] },
    });
    wrappers.push(wrapper);
    expect(wrapper.html()).not.toContain("title=");
    expect(wrapper.find("input").attributes("aria-label")).toBe("order");
  });

  test("with its caption leaves the list named by it", async () => {
    const wrapper = mount(ToolbarSelect, {
      attachTo: document.body,
      props: { selectLabel: "order", items: ["a", "b"] },
      global: { plugins: [vuetify] },
    });
    wrappers.push(wrapper);
    const list = await openMenu(wrapper);
    const caption = document.querySelector(
      `#${list.getAttribute("aria-labelledby")}`,
    );
    expect(caption.textContent).toBe("order");
    expect(list.hasAttribute("aria-label")).toBe(false);
  });
});
