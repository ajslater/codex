/*
 * ``pagination-slider.vue``'s ``marks``: the reader's bookmarked pages.
 *
 * Marks sit in the slider's own container, where the thumb is placed, at
 * the thumb's position for their value, mirrored when the slider runs in
 * reverse. A value between two ticks (an odd page in two-page mode) still
 * gets a mark. The browser's slider passes no marks and draws none. A mark
 * with a label shows it while the mouse is over the mark.
 *
 * happy-dom lays nothing out, so which mark the mouse finds where two are
 * close is pinned as a contract on the style block.
 */
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, beforeAll, describe, expect, test, vi } from "vitest";

import PaginationSlider from "@/components/pagination-slider.vue";
import source from "@/components/pagination-slider.vue?raw";
import vuetify from "@/plugins/vuetify";

const wrappers = [];

// What the style block's first rule with this selector says.
function declarations(selector) {
  return source.split(`  ${selector} {\n`)[1].split("}", 1)[0];
}

function layer(selector) {
  return Number(
    /z-index: (?<layer>\d+);/v.exec(declarations(selector))?.groups.layer ?? 0,
  );
}

function markPositions(wrapper) {
  return wrapper
    .findAll(".v-slider__container .sliderMark")
    .map((mark) => mark.element.style.insetInlineStart);
}

function mountSlider(props) {
  const wrapper = mount(PaginationSlider, {
    attachTo: document.body,
    global: { plugins: [vuetify] },
    props: { modelValue: 0, min: 0, max: 10, ...props },
  });
  wrappers.push(wrapper);
  return wrapper;
}

function openTooltips() {
  return [...document.querySelectorAll(".v-tooltip.v-overlay--active")].map(
    (tooltip) => tooltip.textContent.trim(),
  );
}

// happy-dom has no visualViewport, which an open tooltip is placed by.
beforeAll(() => {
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

describe("PaginationSlider marks", () => {
  test("no marks prop draws no marks", () => {
    const wrapper = mountSlider({});
    expect(wrapper.find(".sliderMark").exists()).toBe(false);
    expect(wrapper.find(".paginationSliderMarked").exists()).toBe(false);
  });

  test("each value gets a mark where the thumb would sit", async () => {
    const wrapper = mountSlider({ marks: [{ value: 2 }, { value: 5 }] });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual(["20%", "50%"]);
    expect(wrapper.find(".paginationSliderMarked").exists()).toBe(true);
  });

  test("a value between ticks still gets one", async () => {
    const wrapper = mountSlider({ marks: [{ value: 3 }], step: 2 });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual(["30%"]);
  });

  test("marks mirror when the slider runs in reverse", async () => {
    const wrapper = mountSlider({
      marks: [{ value: 2 }, { value: 10 }],
      reverse: true,
    });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual(["80%", "0%"]);
  });

  test("marks follow the list as it changes", async () => {
    const wrapper = mountSlider({ marks: [] });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual([]);
    await wrapper.setProps({ marks: [{ value: 1 }] });
    expect(markPositions(wrapper)).toEqual(["10%"]);
  });

  test("a value outside the slider is not drawn", async () => {
    const wrapper = mountSlider({
      marks: [{ value: 11 }, { value: -1 }, { value: 4 }],
    });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual(["40%"]);
  });

  test("a labelled mark shows its label under the mouse", async () => {
    const wrapper = mountSlider({
      marks: [
        { value: 2, label: "Splash" },
        { value: 5, label: "Page 5" },
      ],
    });
    // A tooltip takes its parent's mouse events a tick after it mounts.
    await flushPromises();
    expect(openTooltips()).toEqual([]);
    const [splash, five] = wrapper.findAll(".sliderMark");
    await splash.trigger("mouseenter");
    await vi.waitFor(() => expect(openTooltips()).toEqual(["Splash"]));
    await splash.trigger("mouseleave");
    await vi.waitFor(() => expect(openTooltips()).toEqual([]));
    await five.trigger("mouseenter");
    await vi.waitFor(() => expect(openTooltips()).toEqual(["Page 5"]));
  });

  test("only a labelled mark takes the mouse", async () => {
    const wrapper = mountSlider({
      marks: [{ value: 2 }, { value: 5, label: "Splash" }],
    });
    await wrapper.vm.$nextTick();
    const marks = wrapper.findAll(".sliderMark");
    expect(
      marks.map((mark) => mark.classes("sliderMarkLabelled")),
    ).toStrictEqual([false, true]);
    // One tooltip, the labelled mark's.
    expect(document.querySelectorAll(".v-tooltip")).toHaveLength(1);
  });
});

describe("PaginationSlider mark layers", () => {
  test("a mark is no layer of its own", () => {
    // Its hover area would then cover the bar of the mark before it.
    expect(declarations(".sliderMark")).toContain("position: absolute;");
    for (const selector of [".sliderMark", ".sliderMarkLabelled"]) {
      expect(declarations(selector)).not.toMatch(/transform|z-index/v);
    }
  });

  test("the bars are above the hover areas and below the thumb", () => {
    const bar = layer(".sliderMark::after");
    expect(bar).toBeGreaterThan(layer(".sliderMarkLabelled::before"));
    expect(
      layer(".paginationSliderMarked :deep(.v-slider-thumb)"),
    ).toBeGreaterThan(bar);
  });
});
