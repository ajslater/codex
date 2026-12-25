/*
 * A two-finger pinch over the reader's pages.
 *
 * ``watchPinch`` follows the fingers and keeps the browser from zooming or
 * scrolling with them. ``previewPinch`` draws the pages where the fingers have
 * them, without a new layout. scale-for-scroll.vue makes the zoom real once
 * the fingers lift.
 */
import { ZOOM_STEPS } from "@/components/reader/pager/zoom-steps";

const MIN_SCALE = ZOOM_STEPS[0];
const MAX_SCALE = ZOOM_STEPS.at(-1);

const findTouch = (touches, id) =>
  [...touches].find(({ identifier }) => identifier === id);

/**
The same pinch with its fingers where `touches` has them now.
*/
export function movePinch(pinch, touches) {
  const at = measure(pinch.ids.map((id) => findTouch(touches, id)));
  const scale = (pinch.startScale * at.distance) / pinch.start.distance;
  return {
    ...pinch,
    at,
    scale: Math.min(Math.max(scale, MIN_SCALE), MAX_SCALE),
  };
}

/**
A pinch that starts with the first two of `touches`, at the zoom `scale`.
*/
export function startPinch(touches, scale) {
  const fingers = [...touches].slice(0, 2);
  const start = measure(fingers);
  return {
    ids: fingers.map(({ identifier }) => identifier),
    start,
    at: start,
    startScale: scale,
    scale,
  };
}

// The middle of two fingers in the window, and how far apart they are.
function measure([a, b]) {
  const distance = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY);
  return {
    x: (a.clientX + b.clientX) / 2,
    y: (a.clientY + b.clientY) / 2,
    // Never 0, which has no multiple to zoom by.
    distance: Math.max(distance, 1),
  };
}

/**
The zoom a pinch leaves behind, to the percent.
*/
export const releasedScale = ({ scale }) => Math.round(scale * 100) / 100;

/**
The transform, from the top left corner, that takes a box which was at `rect`
when the pinch started to where the fingers have it now.
*/
export function pinchTransform({ start, at, startScale, scale }, rect) {
  const growth = scale / startScale;
  const x = at.x - rect.left - growth * (start.x - rect.left);
  const y = at.y - rect.top - growth * (start.y - rect.top);
  return `translate(${x}px, ${y}px) scale(${growth})`;
}

/**
Draws `stage`, the only child of its scroller, as a pinch has it.

Call when the pinch starts. `show` draws at most once per frame, and `clear`
gives the stage its own place and size back.
*/
export function previewPinch(stage) {
  const scroller = stage.parentElement;
  const rect = stage.getBoundingClientRect();
  const { scrollWidth, scrollHeight } = scroller;
  let frame = 0;
  let pinch;

  const draw = () => {
    frame = 0;
    stage.style.transform = pinchTransform(pinch, rect);
  };
  return {
    show(moved) {
      if (!pinch) {
        // See the styles in scale-for-scroll.vue.
        scroller.dataset.pinched = "";
        scroller.style.setProperty("--codex-pinch-width", `${scrollWidth}px`);
        scroller.style.setProperty("--codex-pinch-height", `${scrollHeight}px`);
        stage.style.transformOrigin = "0 0";
        stage.style.willChange = "transform";
      }
      pinch = moved;
      frame ||= requestAnimationFrame(draw);
    },
    clear() {
      cancelAnimationFrame(frame);
      delete scroller.dataset.pinched;
      scroller.style.removeProperty("--codex-pinch-width");
      scroller.style.removeProperty("--codex-pinch-height");
      stage.style.transform = "";
      stage.style.transformOrigin = "";
      stage.style.willChange = "";
    },
  };
}

/**
Calls back for each pinch over `root`; returns a function that stops.

`onStart` gets the middle of the fingers and returns the zoom to start from, or
nothing to leave the pinch alone. `onMove` and `onEnd` get the pinch. While
`isBrowserZoomed` returns true every pinch is the browser's.
*/
export function watchPinch(root, { isBrowserZoomed, onStart, onMove, onEnd }) {
  let fingers = 0;
  let pinch;
  // These last until every finger is up.
  let isPinched = false;
  let isRefused = false;
  let isBrowsers = false;

  const onTouchStart = ({ touches }) => {
    // Not asked again until the next touch. The pinch that brings the browser
    // back to its full view is the browser's to the end.
    if (!fingers || touches.length === 1) isBrowsers = isBrowserZoomed();
    fingers = touches.length;
    if (fingers !== 2 || pinch || isRefused || isBrowsers) return;
    const scale = onStart(measure(touches));
    if (scale === undefined) return;
    pinch = startPinch(touches, scale);
    isPinched = true;
  };
  const onTouchMove = (event) => {
    if (!pinch) return;
    if (event.cancelable) {
      event.preventDefault();
    } else if (pinch.at === pinch.start) {
      // The browser already scrolls with the first finger and will not stop.
      pinch = undefined;
      isRefused = true;
      return;
    }
    pinch = movePinch(pinch, event.touches);
    onMove(pinch);
  };
  const onTouchEnd = (event) => {
    fingers = event.touches.length;
    if (pinch && pinch.ids.some((id) => !findTouch(event.touches, id))) {
      const ended = pinch;
      pinch = undefined;
      onEnd(ended);
    }
    // Lifting the fingers of a pinch is not a click.
    if (isPinched && event.cancelable) event.preventDefault();
    if (fingers) return;
    isPinched = false;
    isRefused = false;
  };
  // Safari's own pinch. One on a trackpad has no finger on the screen and
  // stays the browser's zoom.
  const onGesture = (event) => {
    if (fingers && !isBrowsers) event.preventDefault();
  };

  const listeners = {
    touchstart: onTouchStart,
    touchmove: onTouchMove,
    touchend: onTouchEnd,
    touchcancel: onTouchEnd,
    gesturestart: onGesture,
    gesturechange: onGesture,
  };
  // The pager stops a touchstart on its way up, so catch it on its way down.
  // The moves are listened to at all times: Safari lets a page cancel only
  // those of a touch that found the listener there.
  const options = { capture: true, passive: false };
  for (const [name, listener] of Object.entries(listeners)) {
    root.addEventListener(name, listener, options);
  }
  return () => {
    for (const [name, listener] of Object.entries(listeners)) {
      root.removeEventListener(name, listener, options);
    }
  };
}
