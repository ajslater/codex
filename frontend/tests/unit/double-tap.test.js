/*
 * ``double-tap.js``: two quick taps in one place are a double-tap. A scroll, a
 * long press or a second finger is not a tap.
 */
import { beforeEach, describe, expect, it } from "vitest";

import { trackDoubleTaps } from "@/components/reader/pager/double-tap";

const HERE = Object.freeze({ x: 100, y: 200 });

const toTouch = ({ x, y }) => ({ clientX: x, clientY: y });

describe("trackDoubleTaps", () => {
  let taps;

  // One finger down at `time`, up `held` later, `to` where it was let go.
  const tap = (time, { at = HERE, to = at, held = 40 } = {}) => {
    taps.start({ touches: [toTouch(at)], timeStamp: time });
    return taps.end({ changedTouches: [toTouch(to)], timeStamp: time + held });
  };

  beforeEach(() => {
    taps = trackDoubleTaps();
  });

  it("finds the second of two taps, and starts over", () => {
    expect(tap(0)).toBeUndefined();
    expect(tap(150, { at: { x: 110, y: 205 } })).toStrictEqual({
      x: 110,
      y: 205,
    });
    expect(tap(300)).toBeUndefined();
    expect(tap(450)).toStrictEqual(HERE);
  });

  it.each([
    ["late", 600, {}],
    ["elsewhere", 150, { at: { x: 180, y: 200 } }],
    ["a scroll", 150, { to: { x: 100, y: 230 } }],
    ["a long press", 150, { held: 340 }],
  ])("a second touch that is %s is not one", (_name, time, options) => {
    tap(0);

    expect(tap(time, options)).toBeUndefined();
  });

  it("two fingers are not one", () => {
    tap(0);
    const touches = [toTouch(HERE), toTouch(HERE)];
    taps.start({ touches, timeStamp: 100 });
    expect(
      taps.end({ changedTouches: [toTouch(HERE)], timeStamp: 120 }),
    ).toBeUndefined();

    expect(tap(150)).toBeUndefined();
  });
});
