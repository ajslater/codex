/*
 * ``pinch-zoom.js``: the zoom two fingers ask for, where the pages are drawn
 * while they move, and which touches the browser is kept from.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  movePinch,
  pinchTransform,
  previewPinch,
  releasedScale,
  startPinch,
  watchPinch,
} from "@/components/reader/pager/pinch-zoom";

// Two fingers side by side, `apart` from each other around a point.
const fingers = (apart, { x = 200, y = 400 } = {}) => [
  { identifier: 3, clientX: x - apart / 2, clientY: y },
  { identifier: 8, clientX: x + apart / 2, clientY: y },
];

describe("a pinch's zoom", () => {
  it.each([
    ["grows with the fingers", 1, [100, 237], 2.37],
    ["shrinks with them", 3, [200, 100], 1.5],
    ["starts from the zoom there is", 2, [100, 150], 3],
    ["stops at 400%", 2, [100, 900], 4],
    ["stops at 100%", 2, [300, 30], 1],
    ["is to the percent", 1, [300, 400], 1.33],
  ])("%s", (_name, scale, [from, to], expected) => {
    const pinch = movePinch(startPinch(fingers(from), scale), fingers(to));

    expect(releasedScale(pinch)).toBe(expected);
  });

  it("follows its own two fingers when a third one lands", () => {
    const [first, second] = fingers(200);
    const third = { identifier: 1, clientX: 0, clientY: 0 };
    const pinch = startPinch(fingers(100), 1);

    expect(movePinch(pinch, [third, second, first]).scale).toBe(2);
  });

  it("does not divide by fingers in one place", () => {
    const pinch = movePinch(startPinch(fingers(0), 1), fingers(0));

    expect(pinch.scale).toBe(1);
  });
});

describe("pinchTransform", () => {
  it("keeps what was between the fingers between them", () => {
    const rect = { left: -150, top: 40 };
    const start = { x: 230, y: 480 };
    const at = { x: 160, y: 380 };
    const pinch = movePinch(
      startPinch(fingers(100, start), 1.5),
      fingers(170, at),
    );

    const [x, y, growth] = pinchTransform(pinch, rect)
      .match(/-?[\d.]+/gv)
      .map(Number);

    expect(growth).toBeCloseTo(1.7);
    // Where the point that was at `start` is drawn now.
    expect(rect.left + x + growth * (start.x - rect.left)).toBeCloseTo(at.x);
    expect(rect.top + y + growth * (start.y - rect.top)).toBeCloseTo(at.y);
  });
});

describe("previewPinch", () => {
  let scroller, stage;

  beforeEach(() => {
    vi.useFakeTimers({
      toFake: ["cancelAnimationFrame", "requestAnimationFrame"],
    });
    scroller = document.createElement("div");
    stage = document.createElement("div");
    stage.style.paddingTop = "10px";
    scroller.append(stage);
    Object.defineProperties(scroller, {
      scrollWidth: { value: 750 },
      scrollHeight: { value: 1600 },
    });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("draws the last move of a frame, and leaves nothing behind", () => {
    const start = startPinch(fingers(100), 1);
    const preview = previewPinch(stage);
    const before = scroller.outerHTML;

    preview.show(movePinch(start, fingers(150)));
    preview.show(movePinch(start, fingers(200)));
    expect(stage.style.transform).toBe("");
    vi.advanceTimersToNextFrame();

    expect(stage.style.transform).toBe("translate(-200px, -400px) scale(2)");
    // The scroll keeps its length while the pages are drawn smaller.
    expect(scroller.style.getPropertyValue("--codex-pinch-width")).toBe(
      "750px",
    );

    preview.show(movePinch(start, fingers(300)));
    preview.clear();
    vi.advanceTimersToNextFrame();
    scroller.removeAttribute("style");
    expect(scroller.outerHTML).toBe(before);
  });
});

describe("watchPinch", () => {
  const root = document.createElement("div");
  const page = document.createElement("img");
  root.append(page);
  let handlers, stop;

  // `touches` is every finger on the screen after the event.
  const touch = (type, touches, { cancelable = true } = {}) => {
    const event = new Event(type, { bubbles: true, cancelable });
    Object.assign(event, { touches });
    page.dispatchEvent(event);
    return event.defaultPrevented;
  };

  beforeEach(() => {
    handlers = {
      isBrowserZoomed: vi.fn(() => false),
      onStart: vi.fn(() => 1),
      onMove: vi.fn(),
      onEnd: vi.fn(),
    };
    stop = watchPinch(root, handlers);
  });

  afterEach(() => {
    stop();
  });

  it("cancels the moves of two fingers, not those of one", () => {
    const [first] = fingers(100);

    touch("touchstart", [first]);
    expect(touch("touchmove", [first])).toBe(false);
    expect(handlers.onStart).not.toHaveBeenCalled();

    touch("touchstart", fingers(100));
    expect(touch("touchmove", fingers(150))).toBe(true);
    expect(handlers.onStart).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ x: 200, y: 400 }),
    );
    expect(handlers.onMove.mock.lastCall[0].scale).toBe(1.5);
  });

  it.each(["touchend", "touchcancel"])(
    "ends once on %s, without a click",
    (type) => {
      const [first] = fingers(150);
      touch("touchstart", fingers(100));
      touch("touchmove", fingers(150));

      expect(touch(type, [first])).toBe(true);
      expect(touch(type, [])).toBe(true);

      expect(handlers.onEnd).toHaveBeenCalledOnce();
      expect(handlers.onEnd.mock.lastCall[0].scale).toBe(1.5);

      // The next tap is a tap again.
      touch("touchstart", [first]);
      expect(touch(type, [])).toBe(false);
    },
  );

  it("starts again when a finger is put back", () => {
    const [first] = fingers(150);
    touch("touchstart", fingers(100));
    touch("touchmove", fingers(150));
    touch("touchend", [first]);

    touch("touchstart", fingers(150));

    expect(handlers.onStart).toHaveBeenCalledTimes(2);
  });

  it("gives up on a scroll that is under way until every finger lifts", () => {
    const [first] = fingers(100);
    touch("touchstart", fingers(100));
    touch("touchmove", fingers(150), { cancelable: false });
    touch("touchmove", fingers(200));
    touch("touchend", [first]);
    touch("touchstart", fingers(100));
    touch("touchmove", fingers(150));

    expect(handlers.onMove).not.toHaveBeenCalled();
    touch("touchend", []);
    expect(handlers.onEnd).not.toHaveBeenCalled();

    touch("touchstart", fingers(100));
    touch("touchmove", fingers(150));
    expect(handlers.onMove).toHaveBeenCalledOnce();
  });

  it("leaves a pinch alone when there is nothing to zoom", () => {
    handlers.onStart.mockReturnValue();

    touch("touchstart", fingers(100));

    expect(touch("touchmove", fingers(150))).toBe(false);
    expect(touch("touchend", [])).toBe(false);
  });

  it("starts though the pager stops the touch on its way up", () => {
    page.addEventListener("touchstart", (event) => event.stopPropagation(), {
      once: true,
      passive: true,
    });

    touch("touchstart", fingers(100));

    expect(handlers.onStart).toHaveBeenCalledOnce();
  });

  it("cancels Safari's own pinch by finger, not by trackpad", () => {
    expect(touch("gesturestart", [])).toBe(false);

    touch("touchstart", fingers(100));
    expect(touch("gesturestart", [])).toBe(true);
    expect(touch("gesturechange", [])).toBe(true);

    touch("touchend", []);
    expect(touch("gesturechange", [])).toBe(false);
  });

  it("leaves everything to a browser whose own view is zoomed", () => {
    const [first] = fingers(100);
    handlers.isBrowserZoomed.mockReturnValue(true);

    touch("touchstart", [first]);
    touch("touchstart", fingers(100));
    expect(touch("gesturestart", [])).toBe(false);
    expect(touch("touchmove", fingers(80))).toBe(false);

    // The view is back at its own size, the fingers still down.
    handlers.isBrowserZoomed.mockReturnValue(false);
    expect(touch("touchmove", fingers(60))).toBe(false);
    expect(touch("gesturechange", [])).toBe(false);
    expect(touch("touchend", [first])).toBe(false);
    touch("touchstart", fingers(60));
    expect(touch("touchmove", fingers(50))).toBe(false);
    expect(touch("touchend", [])).toBe(false);
    expect(handlers.onStart).not.toHaveBeenCalled();

    // The next pinch zooms the pages again.
    touch("touchstart", fingers(100));
    expect(touch("touchmove", fingers(150))).toBe(true);
    expect(handlers.onMove).toHaveBeenCalledOnce();
  });

  it("stops", () => {
    stop();

    touch("touchstart", fingers(100));

    expect(handlers.onStart).not.toHaveBeenCalled();
  });
});
