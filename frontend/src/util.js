// Utility functions

// A name, an "@" and a dotted domain. The server does the real validation.
const EMAIL_RE = /^[^\s@]+@[^\s.@][^\s@]*\.[^\s.@]+$/u;
export const isEmailLike = (value) => EMAIL_RE.test(value);

// The whole number a text starts with, or NaN: "2019-2021" reads as 2019,
// which ``Number()`` would refuse, and "" is no number, which it reads as 0.
export const leadingInteger = (value) =>
  // eslint-disable-next-line unicorn/prefer-number-coercion
  Number.parseInt(value, 10);

// For ``toSorted``: the order it has with no comparator, made explicit.
export const compareText = (a, b) => {
  if (a === b) return 0;
  return a < b ? -1 : 1;
};

export const range = (start, end = 0) => {
  start = Number.isSafeInteger(start) && start >= 0 ? start : 0;
  end = Number.isSafeInteger(end) && end >= 0 ? end : 0;
  const length = end > start ? Math.max(end - start, 0) : start;
  let result = Array.from({ length }, (_, index) => index);
  if (end > 0) {
    result = result.map((i) => i + start);
  }
  return result;
};

/*
 * An Enter that ends an IME composition picks the composed text; it is
 * not a submit. Safari reports it as keyCode 229 with isComposing false.
 */
export const isImeEnter = (event) =>
  Boolean(event?.isComposing) || event?.keyCode === 229;
