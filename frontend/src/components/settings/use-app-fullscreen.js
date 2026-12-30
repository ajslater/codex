/**
The app's own full screen: whether the browser can do it, whether it is on, and
a toggle.

Used by: settings-drawer.vue, reader-toolbar-top.vue,
keyboard-shortcuts-table.vue

The whole document goes full screen, not one element, so Vuetify's menus and
dialogs, which mount on the body, stay visible and a route change keeps it.
*/
import { mdiFullscreen, mdiFullscreenExit } from "@mdi/js";
import { useFullscreen } from "@vueuse/core";
import { computed } from "vue";

export function useAppFullscreen() {
  // iPhones have the methods but refuse the call; this flag says so.
  const isFullscreenSupported = Boolean(
    document.fullscreenEnabled ?? document.webkitFullscreenEnabled,
  );
  const { isFullscreen, toggle } = useFullscreen(document.documentElement);

  const toggleFullscreen = async () => {
    if (!isFullscreenSupported) {
      return;
    }
    try {
      await toggle();
    } catch (error) {
      console.debug("full screen refused:", error);
    }
  };

  return {
    fullscreenIcon: computed(() =>
      isFullscreen.value ? mdiFullscreenExit : mdiFullscreen,
    ),
    fullscreenTitle: computed(() =>
      isFullscreen.value ? "Exit Full Screen" : "Full Screen",
    ),
    isFullscreenSupported,
    toggleFullscreen,
  };
}
