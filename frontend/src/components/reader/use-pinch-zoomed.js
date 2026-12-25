/**
Whether the page is pinch-zoomed, as a ref.

Used by: books-window.vue, page-change-link.vue, book-change-activator.vue,
pager-horizontal.vue, scale-for-scroll.vue

A pinch magnifies the visual viewport and leaves the layout alone, so the
page-turn zones grow with it, and a one-finger pan looks like a swipe.
*/
import { useEventListener } from "@vueuse/core";
import { ref } from "vue";

// Browsers can report a hair over 1 for a page that is not zoomed.
const PINCHED_SCALE = 1.01;

export function usePinchZoomed() {
  const { visualViewport: viewport } = globalThis;
  const isPinchZoomed = ref(false);
  if (viewport) {
    const update = () => {
      isPinchZoomed.value = viewport.scale > PINCHED_SCALE;
    };
    update();
    useEventListener(viewport, "resize", update);
  }
  return isPinchZoomed;
}
