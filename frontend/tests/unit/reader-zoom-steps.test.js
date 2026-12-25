/*
 * The reader's zoom steps. The scale can be between two steps, since the
 * list is not the only thing that sets it, and a step goes to the nearest
 * one in its direction.
 */
import { describe, expect, it } from "vitest";

import {
  nextZoomStep,
  previousZoomStep,
  ZOOM_STEPS,
} from "@/components/reader/pager/zoom-steps";

describe("reader zoom steps", () => {
  it("runs from 100% to 400%", () => {
    expect(ZOOM_STEPS).toStrictEqual([1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4]);
  });

  it.each([
    [1, 1.25],
    [1.75, 2],
    [2, 2.5],
    [3, 4],
    [1.1, 1.25],
    [2.05, 2.5],
    [4, 4],
  ])("steps up from %s to %s", (scale, expected) => {
    expect(nextZoomStep(scale)).toBe(expected);
  });

  it.each([
    [4, 3],
    [2.5, 2],
    [1.25, 1],
    [3.35, 3],
    [1.1, 1],
    [1, 1],
  ])("steps down from %s to %s", (scale, expected) => {
    expect(previousZoomStep(scale)).toBe(expected);
  });
});
