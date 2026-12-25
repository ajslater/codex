/*
 * The drag-scroll directive follows one pointer. With a second finger down the
 * touch is a pinch, and scrolling then would move the pages under it.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import dragScroll from "@/plugins/drag-scroll";

describe("drag-scroll", () => {
  let el;

  const point = (type, x, init = {}) =>
    el.dispatchEvent(
      new PointerEvent(type, {
        clientX: x,
        clientY: 0,
        isPrimary: true,
        pointerId: 1,
        ...init,
      }),
    );

  beforeEach(() => {
    el = document.createElement("div");
    el.setPointerCapture = vi.fn();
    el.releasePointerCapture = vi.fn();
    dragScroll.mounted(el, { modifiers: { onlyX: true } });
  });

  afterEach(() => {
    dragScroll.unmounted(el);
  });

  it("scrolls against the drag", () => {
    point("pointerdown", 100);
    point("pointermove", 60);

    expect(el.scrollLeft).toBe(40);
  });

  it("stops for a second finger until the next touch", () => {
    const second = { isPrimary: false, pointerId: 2 };
    point("pointerdown", 100);
    point("pointermove", 60);
    point("pointerdown", 200, second);
    point("pointermove", 20);
    point("pointermove", 300, second);

    expect(el.scrollLeft).toBe(40);
    expect(el.releasePointerCapture).toHaveBeenCalledExactlyOnceWith(1);

    point("pointerup", 20);
    point("pointerdown", 100);
    point("pointermove", 90);
    expect(el.scrollLeft).toBe(50);
  });
});
