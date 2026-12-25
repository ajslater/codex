/*
 * Tests for ``virtual-scroll.js``: what Vuetify's virtual scroll is told of
 * where its view starts while a zoom is held.
 *
 * Told the real place, it would add what the drawn pages grew by to a scroll
 * that has made up for it already, and drop the page being held.
 */
import { afterEach, expect, it } from "vitest";

import { steadyVirtualScroll } from "@/components/reader/pager/virtual-scroll";

const FIRST_DRAWN_PAGE = 1624;
const HELD = 3045;
const HEIGHT = 7714;

function makeScroller() {
  const stage = document.createElement("div");
  stage.style.paddingTop = `${FIRST_DRAWN_PAGE}px`;
  const scroller = document.createElement("div");
  scroller.append(stage);
  const parent = document.createElement("div");
  parent.append(scroller);
  document.body.append(parent);
  Object.defineProperty(scroller, "scrollHeight", { value: HEIGHT });
  scroller.scrollTop = HELD;
  const told = [];
  scroller.addEventListener("scroll", () => {
    told.push(scroller.scrollTop);
  });
  return { scroller, stage, told, virtual: steadyVirtualScroll(scroller) };
}

afterEach(() => {
  document.body.replaceChildren();
});

it("while held it is told the first drawn page, and nothing moves", () => {
  const { scroller, told, virtual } = makeScroller();
  virtual.steady();

  expect(told).toEqual([FIRST_DRAWN_PAGE + 1]);
  expect(scroller.scrollTop).toBe(HELD);
});

it("while held it has room to move by all that the pages can grow", () => {
  const { stage, virtual } = makeScroller();
  virtual.steady();
  expect(stage.style.minHeight).toBe(`${HEIGHT * 4}px`);

  virtual.free();
  expect(stage.style.minHeight).toBe("");
});

it("the hold's own scrolling is kept from it until the end", () => {
  const { scroller, stage, told, virtual } = makeScroller();
  scroller.dispatchEvent(new Event("scroll"));
  expect(told).toEqual([]);

  virtual.steady();
  virtual.end();
  // Twice from one place, which it takes for no direction.
  expect(told).toEqual([FIRST_DRAWN_PAGE + 1, HELD, HELD]);
  expect(stage.style.minHeight).toBe("");

  scroller.dispatchEvent(new Event("scroll"));
  expect(told).toHaveLength(4);
});
