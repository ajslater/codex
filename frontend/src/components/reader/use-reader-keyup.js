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

Escape in full screen is the browser's: it leaves full screen. Some browsers
keep its keydown to themselves and send only the keyup, so a keyup with no
keydown before it is nobody's.

`listener` also gets `{ isModified }`: whether Ctrl or Cmd was held when the key
went down. By keyup the user may have let go of it first.
*/
export function useReaderKeyUp(listener) {
  // Keys that are down now, by code.
  const presses = new Map();
  useEventListener(
    document,
    "keydown",
    (event) => {
      // Holding a key repeats keydown wherever the first one moved focus.
      if (event.repeat) {
        return;
      }
      const isTaken =
        isInOverlay(event.target) ||
        Boolean(document.querySelector(OPEN_SELECTOR)) ||
        (event.key === "Escape" && isInFullscreen());
      const isModified = event.ctrlKey || event.metaKey;
      presses.set(event.code, { isModified, isTaken });
    },
    { capture: true },
  );
  useEventListener(document, "keyup", (event) => {
    const press = presses.get(event.code);
    presses.delete(event.code);
    if (!press || press.isTaken || isInOverlay(event.target)) {
      return;
    }
    const isModified = press.isModified || event.ctrlKey || event.metaKey;
    listener(event, { isModified });
  });
}

function isInFullscreen() {
  return Boolean(
    document.fullscreenElement ?? document.webkitFullscreenElement,
  );
}
