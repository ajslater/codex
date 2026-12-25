/*
 * Finds double-taps in the touches themselves, since browsers differ in
 * whether they also report one as a double-click.
 */
const TAP_MS = 300;
const TAP_PX = 10;
// From the end of one tap to the end of the next.
const DOUBLE_TAP_MS = 350;
const DOUBLE_TAP_PX = 40;

const isNear = (a, b, px) => Math.hypot(a.x - b.x, a.y - b.y) <= px;

/**
Takes every touchstart and touchend of an element. `end` returns the point of a
double-tap when that touch completes one.
*/
export function trackDoubleTaps() {
  let down;
  let lastTap;
  return {
    start({ touches, timeStamp: time }) {
      const [{ clientX: x, clientY: y }, second] = touches;
      down = second ? undefined : { x, y, time };
    },
    end({ changedTouches, timeStamp: time }) {
      const [{ clientX: x, clientY: y }] = changedTouches;
      const tap = { x, y, time };
      const isTap =
        down && time - down.time <= TAP_MS && isNear(tap, down, TAP_PX);
      const isDouble =
        isTap &&
        lastTap &&
        time - lastTap.time <= DOUBLE_TAP_MS &&
        isNear(tap, lastTap, DOUBLE_TAP_PX);
      down = undefined;
      lastTap = isTap && !isDouble ? tap : undefined;
      return isDouble ? { x, y } : undefined;
    },
  };
}
