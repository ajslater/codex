/*
 * The reader's zoom steps. A scale multiplies the page as its Fit To
 * setting shows it, so 1 is the fitted page. Stepping from a scale between
 * two steps lands on the nearest one in that direction, and either end of
 * the list stays put.
 */
export const ZOOM_STEPS = Object.freeze([1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4]);

export const nextZoomStep = (scale) =>
  ZOOM_STEPS.find((step) => step > scale) ?? ZOOM_STEPS.at(-1);

export const previousZoomStep = (scale) =>
  ZOOM_STEPS.findLast((step) => step < scale) ?? ZOOM_STEPS[0];
