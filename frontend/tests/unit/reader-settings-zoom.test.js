/*
 * ``reader-settings-zoom.vue``: the Zoom slider in the reader sidebar. Image
 * pages follow the thumb. A PDF page may be a vector page, drawn anew for
 * each size, so there the zoom waits until the thumb is let go. The slider's
 * own keys must not also turn the page.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, test, vi } from "vitest";

import ReaderSettingsZoom from "@/components/reader/drawer/reader-settings-zoom.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";

const wrappers = [];

function mountZoom({
  scale = 1,
  fileType = "CBZ",
  pdfRenderMode = "auto",
} = {}) {
  const wrapper = mount(ReaderSettingsZoom, {
    attachTo: document.body,
    global: {
      plugins: [
        createTestingPinia({
          stubActions: false,
          initialState: {
            reader: {
              books: { current: { pk: 7, fileType }, prev: false, next: false },
              clientSettings: { scale, pdfRenderMode },
            },
          },
        }),
        vuetify,
      ],
    },
  });
  wrappers.push(wrapper);
  const slider = wrapper.findComponent({ name: "VSlider" });
  return {
    wrapper,
    store: useReaderStore(),
    slider,
    // As VSlider reports a drag to each value in turn, then the release.
    drag: async (values, { release = true } = {}) => {
      slider.vm.$emit("start", slider.props("modelValue"));
      for (const value of values) {
        slider.vm.$emit("update:modelValue", value);
      }
      if (release) {
        slider.vm.$emit("end", values.at(-1));
      }
      await wrapper.vm.$nextTick();
    },
  };
}

afterEach(() => {
  for (const wrapper of wrappers) {
    wrapper.unmount();
  }
  wrappers.length = 0;
});

describe("ReaderSettingsZoom slider", () => {
  test("runs from 100% to 400% by 5% and shows the zoom", () => {
    const { wrapper, slider } = mountZoom({ scale: 1.75 });

    expect(slider.props()).toMatchObject({
      min: 100,
      max: 400,
      step: 5,
      modelValue: 175,
    });
    expect(wrapper.find(".v-slider-thumb__label").text()).toBe("175%");
  });

  test("shows a pinched zoom to the percent, between two steps", () => {
    const { wrapper } = mountZoom({ scale: 2.37 });

    expect(wrapper.find(".v-slider-thumb__label").text()).toBe("237%");
  });

  test.each([
    ["an image page", {}],
    ["a PDF shown as images", { fileType: "PDF", pdfRenderMode: "image" }],
  ])("%s follows the thumb", async (_name, options) => {
    const { store, drag } = mountZoom(options);
    const setScale = vi.spyOn(store, "setScale");

    await drag([105, 150, 235], { release: false });

    expect(setScale.mock.calls).toStrictEqual([[1.05], [1.5], [2.35]]);
  });

  test.each(["auto", "pdf"])(
    "a PDF in %s mode is zoomed once the thumb is let go",
    async (pdfRenderMode) => {
      const { store, drag, slider, wrapper } = mountZoom({
        fileType: "PDF",
        pdfRenderMode,
      });

      await drag([150, 200], { release: false });
      expect(store.clientSettings.scale).toBe(1);
      expect(slider.props("modelValue")).toBe(200);
      expect(wrapper.find(".v-slider-thumb__label").text()).toBe("200%");

      await drag([200]);
      expect(store.clientSettings.scale).toBe(2);
    },
  );

  test("a PDF is zoomed at once by the slider's keys", async () => {
    const { store, slider } = mountZoom({ fileType: "PDF" });

    slider.vm.$emit("update:modelValue", 150);

    expect(store.clientSettings.scale).toBe(1.5);
  });

  test.each([
    ["ArrowRight", 0],
    ["Home", 0],
    ["0", 1],
    ["Escape", 1],
  ])("%s reaches the reader's shortcuts %i times", (key, times) => {
    const { wrapper } = mountZoom();
    const listener = vi.fn();
    document.addEventListener("keyup", listener);

    wrapper
      .find(".v-slider-thumb")
      .element.dispatchEvent(
        new KeyboardEvent("keyup", { key, bubbles: true }),
      );
    document.removeEventListener("keyup", listener);

    expect(listener).toHaveBeenCalledTimes(times);
  });
});

describe("ReaderSettingsZoom reset", () => {
  test("sits to the left of the slider", () => {
    const { wrapper, slider } = mountZoom();
    const [first, second] = wrapper.find(".zoomRow").element.children;
    expect(first.classList.contains("zoomReset")).toBe(true);
    expect(second).toBe(slider.element);
  });

  test("returns the zoom to 100%, where it is disabled", async () => {
    const { wrapper, store } = mountZoom({ scale: 2.35 });
    const reset = wrapper.find(".zoomReset");
    expect(reset.attributes("disabled")).toBeUndefined();

    await reset.trigger("click");

    expect(store.clientSettings.scale).toBe(1);
    expect(reset.attributes("disabled")).toBeDefined();
  });
});

export default {};
