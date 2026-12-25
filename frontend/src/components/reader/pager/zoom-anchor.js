/*
 * Keeps a point of a page still on screen while a zoom resizes the page.
 *
 * ``findAnchor`` notes which part of which page is at a point before the
 * zoom; ``holdAnchors`` scrolls that part back to the point after it.
 */
import { steadyVirtualScroll } from "@/components/reader/pager/virtual-scroll";

const PAGE_CONTENT = ".page > :first-child";
// Vuetify's virtual scroll and the PDF renderer resize over several frames.
const SETTLED_FRAMES = 3;
const TIMEOUT_MS = 3000;
const USER_SCROLL_EVENTS = Object.freeze([
  "pointerdown",
  "touchstart",
  "wheel",
]);
const AXES = Object.freeze({
  x: Object.freeze({ start: "left", size: "width", scroll: "scrollLeft" }),
  y: Object.freeze({ start: "top", size: "height", scroll: "scrollTop" }),
});

const distance = (rect, { x, y }) =>
  Math.max(rect.left - x, 0, x - rect.right) +
  Math.max(rect.top - y, 0, y - rect.bottom);

/**
Where `at`, a window coordinate on `axis`, falls on `el`, as a fraction.
*/
export function findAnchor(el, axis, at) {
  const { start, size } = AXES[axis];
  const rect = el.getBoundingClientRect();
  return { el, axis, at, fraction: (at - rect[start]) / rect[size] };
}

/**
The page content nearest a point, or undefined when `root` shows no page.
*/
export function findContent(root, point) {
  const contents = shownContents(root).map(({ el, rect }) => ({
    el,
    distance: distance(rect, point),
  }));
  contents.sort((a, b) => a.distance - b.distance);
  return contents[0]?.el;
}

/**
Scrolls every anchor back to its place, now and on each frame until the pages
under `root` have their new size and hold still, the user scrolls or the page
is turned.

Call before the pages change size. Returns a function that starts the hold and
one that ends it early; `onEnd` runs once either way.
*/
export function holdAnchors(root, scroller, anchors, onEnd) {
  const oldWidths = new Map(
    shownContents(root).map(({ el, rect }) => [el, rect.width]),
  );
  let frame = 0;
  let settled = 0;
  let deadline = 0;
  let isEnded = false;
  let isPicked = false;
  let virtual;

  const end = () => {
    if (isEnded) return;
    isEnded = true;
    cancelAnimationFrame(frame);
    virtual?.end();
    for (const name of USER_SCROLL_EVENTS) {
      removeEventListener(name, end, { capture: true });
    }
    onEnd?.();
  };
  const isResized = () =>
    [...oldWidths].every(
      ([el, width]) =>
        !el.isConnected || el.getBoundingClientRect().width !== width,
    );
  const hold = () => {
    if (isEnded) return;
    if (anchors.some(({ el }) => el.getClientRects().length === 0)) {
      end();
      return;
    }
    virtual?.free();
    let isMoved = false;
    for (const anchor of anchors) {
      isMoved = scrollToAnchor(anchor, scroller[anchor.axis]) || isMoved;
    }
    settled = !isMoved && isResized() ? settled + 1 : 0;
    const isSettled = settled > SETTLED_FRAMES;
    if (performance.now() > deadline || (isSettled && (isPicked || !virtual))) {
      end();
    } else if (isSettled) {
      // The zoomed pages may leave room for more. Drawn above the anchor, those
      // move it, so they are held for too.
      isPicked = true;
      settled = 0;
      virtual.pick();
      frame = requestAnimationFrame(hold);
    } else {
      // Asked for first, to run before what the virtual scroll asks for.
      frame = requestAnimationFrame(hold);
      virtual?.steady();
    }
  };
  const start = () => {
    if (isEnded) return;
    deadline = performance.now() + TIMEOUT_MS;
    // Only the vertical reader scrolls both ways in one element.
    if (scroller.x === scroller.y) virtual = steadyVirtualScroll(scroller.y);
    for (const name of USER_SCROLL_EVENTS) {
      addEventListener(name, end, { capture: true, passive: true });
    }
    hold();
  };
  return { start, end };
}

/**
Scrolls the anchor back to its place. Returns whether that moved the scroller.
*/
export function scrollToAnchor({ el, axis, at, fraction }, scroller) {
  const { start, size, scroll } = AXES[axis];
  const rect = el.getBoundingClientRect();
  if (rect[size] === 0) return false;
  const delta = rect[start] + fraction * rect[size] - at;
  if (Math.abs(delta) < 1) return false;
  const before = scroller[scroll];
  scroller[scroll] += delta;
  return scroller[scroll] !== before;
}

function shownContents(root) {
  return [...root.querySelectorAll(PAGE_CONTENT)]
    .map((el) => ({ el, rect: el.getBoundingClientRect() }))
    .filter(({ rect }) => rect.width > 0 && rect.height > 0);
}
