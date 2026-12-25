/**
Whether the reader's pages are zoomed in on a touch screen, as a ref.

Used by: page-change-link.vue, book-change-activator.vue

The page-turn zones lie over the pages, so a drag that starts on one cannot
move a zoomed page sideways. A mouse has the scroll wheel and the keys for that.
*/
import { useMediaQuery } from "@vueuse/core";
import { computed } from "vue";

import { SCALE_DEFAULT, useReaderStore } from "@/stores/reader";

export function useTouchZoomed() {
  const isTouchscreen = useMediaQuery("(pointer: coarse)");
  const store = useReaderStore();
  return computed(
    () => isTouchscreen.value && store.clientSettings.scale > SCALE_DEFAULT,
  );
}
