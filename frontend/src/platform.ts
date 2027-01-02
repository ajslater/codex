// Identify platforms for special behaviors

const _MOBILE_RE = /Android|iP(?:ad|hone|od)/u; // codespell:ignore od

const _IS_MOBILE_UA = _MOBILE_RE.test(navigator.userAgent);

export const IS_MOBILE = _IS_MOBILE_UA || globalThis.orientation !== undefined;

/*
 * pdf.js 6 draws PDF pages in the browser. It calls Promise.withResolvers
 * without a polyfill, and Safari has that from 17.4. When the floor in
 * .browserslistrc reaches 17.4, remove this and what reads it.
 */
export const CAN_RENDER_PDF = "withResolvers" in Promise;

/*
 *export const IS_TOUCH =
 *  "ontouchstart" in window ||
 *  navigator.maxTouchPoints > 0 ||
 *  navigator.msMaxTouchPoints > 0 ||
 *  window.matchMedia("(any-hover: none)").matches;
 */
