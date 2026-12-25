/**
Document keyup listener for the reader's keyboard shortcuts that ignores keys
meant for a dialog or menu open over the reader.

Used by: reader-toolbar-top.vue, reader-toolbar-nav.vue,
reader-settings-scope.vue, bookmark-button.vue, books-window.vue
*/
import { useEventListener } from "@vueuse/core";

const OVERLAY_SELECTOR = ".v-overlay";
// Menus and dialogs take the keyboard while open. Tooltips and snackbars
// are overlays too, and do not.
const OPEN_SELECTOR = ".v-menu.v-overlay--active, .v-dialog.v-overlay--active";

export function isInOverlay(target) {
  return Boolean(target?.closest?.(OVERLAY_SELECTOR));
}

/**
Calls `listener` on document keyup unless the key went to a Vuetify overlay.

A key pressed while a menu or dialog is open is that overlay's wherever focus
is: a menu opened by clicking its button leaves focus on the button.

Vuetify closes an overlay on Escape keydown and focuses its activator, so by
keyup neither the target nor the overlay's state shows the key was the
overlay's. Decide on keydown instead; the capture phase still sees keydowns
the overlay stops.

`listener` also gets `{ isModified }`: whether Ctrl or Cmd was held when the key
went down. By keyup the user may have let go of it first.
*/
export function useReaderKeyUp(listener) {
  const overlayKeys = new Set();
  const modifiedKeys = new Set();
  useEventListener(
    document,
    "keydown",
    (event) => {
      // Holding a key repeats keydown wherever the first one moved focus.
      if (event.repeat) {
        return;
      }
      if (isInOverlay(event.target) || document.querySelector(OPEN_SELECTOR)) {
        overlayKeys.add(event.code);
      } else {
        overlayKeys.delete(event.code);
      }
      if (event.ctrlKey || event.metaKey) {
        modifiedKeys.add(event.code);
      } else {
        modifiedKeys.delete(event.code);
      }
    },
    { capture: true },
  );
  useEventListener(document, "keyup", (event) => {
    const isPressedInOverlay = overlayKeys.delete(event.code);
    const isModified =
      modifiedKeys.delete(event.code) || event.ctrlKey || event.metaKey;
    if (isPressedInOverlay || isInOverlay(event.target)) {
      return;
    }
    listener(event, { isModified });
  });
}
