/*
 * ``pagination-slider.vue``'s ``marks``: the reader's bookmarked pages.
 *
 * Marks sit in the slider's own container, where the thumb is placed, at
 * the thumb's position for their value, mirrored when the slider runs in
 * reverse. A value between two ticks (an odd page in two-page mode) still
 * gets a mark. The browser's slider passes no marks and draws none.
 */
import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, test } from "vitest";

import PaginationSlider from "@/components/pagination-slider.vue";
import vuetify from "@/plugins/vuetify";

const wrappers = [];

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
    const wrapper = mountSlider({ marks: [2, 5] });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual(["20%", "50%"]);
    expect(wrapper.find(".paginationSliderMarked").exists()).toBe(true);
  });

  test("a value between ticks still gets one", async () => {
    const wrapper = mountSlider({ marks: [3], step: 2 });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual(["30%"]);
  });

  test("marks mirror when the slider runs in reverse", async () => {
    const wrapper = mountSlider({ marks: [2, 10], reverse: true });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual(["80%", "0%"]);
  });

  test("marks follow the list as it changes", async () => {
    const wrapper = mountSlider({ marks: [] });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual([]);
    await wrapper.setProps({ marks: [1] });
    expect(markPositions(wrapper)).toEqual(["10%"]);
  });

  test("a value outside the slider is not drawn", async () => {
    const wrapper = mountSlider({ marks: [11, -1, 4] });
    await wrapper.vm.$nextTick();
    expect(markPositions(wrapper)).toEqual(["40%"]);
  });
});
