/*
 * Keeps Vuetify's virtual scroll in step with a zoom that zoom-anchor.js holds.
 *
 * When pages change size, the virtual scroll moves by what the pages above the
 * top of its view grew, and picks the pages to draw from there. The hold has
 * then already made up for the drawn ones, so it would go too far and drop the
 * page being held. Told that its view starts at the first drawn page, it adds
 * only what the pages it does not draw grew by.
 */
import { ZOOM_STEPS } from "@/components/reader/pager/zoom-steps";

// The most that one zoom can make the pages grow.
const MAX_GROWTH = ZOOM_STEPS.at(-1) / ZOOM_STEPS[0];

export function steadyVirtualScroll(scroller) {
  const stage = scroller.firstElementChild;
  const parent = scroller.parentElement;
  let isTelling = false;

  // The hold's own scrolling is not the reader's.
  const hide = (event) => {
    if (!isTelling) event.stopPropagation();
  };
  const tell = () => {
    isTelling = true;
    scroller.dispatchEvent(new Event("scroll"));
    isTelling = false;
  };
  parent.addEventListener("scroll", hide, { capture: true });

  const pick = () => {
    stage.style.minHeight = "";
    tell();
    // It draws pages on the side it scrolls to. Not moving, it does on both.
    tell();
  };

  return {
    /** Before the hold scrolls: the pages end where they really do. */
    free() {
      stage.style.minHeight = "";
    },
    /** After it: the virtual scroll can move by any growth, but picks nothing. */
    steady() {
      const { scrollTop } = scroller;
      const { paddingTop } = getComputedStyle(stage);
      stage.style.minHeight = `${scroller.scrollHeight * MAX_GROWTH}px`;
      // The pages that are not drawn are padding.
      scroller.scrollTop = Number(paddingTop.replace("px", "")) + 1;
      tell();
      scroller.scrollTop = scrollTop;
    },
    /** Has it pick the pages to draw from the real place, in the next frame. */
    pick,
    end() {
      pick();
      parent.removeEventListener("scroll", hide, { capture: true });
    },
  };
}
