import { describe, expect, test } from "vitest";

import { compareText, isEmailLike, leadingInteger } from "@/util";

describe("isEmailLike", () => {
  test.each(["a@b.co", "first.last+tag@mail.example.com", "ü@bücher.example"])(
    "accepts %s",
    (value) => {
      expect(isEmailLike(value)).toBe(true);
    },
  );

  test.each(["", "a", "a@b", "@b.co", "a@.co", "a@b.", "a b@c.co", "a@b@c.co"])(
    "refuses '%s'",
    (value) => {
      expect(isEmailLike(value)).toBe(false);
    },
  );

  test("stays quick on a long text that almost matches", () => {
    const start = performance.now();
    expect(isEmailLike(`a@${"b.".repeat(50_000)}`)).toBe(false);
    expect(isEmailLike("@".repeat(50_000))).toBe(false);

    expect(performance.now() - start).toBeLessThan(1000);
  });
});

describe("leadingInteger", () => {
  test("reads the whole number a text starts with", () => {
    expect(leadingInteger("2019-2021")).toBe(2019);
    expect(leadingInteger("12.9")).toBe(12);
    expect(leadingInteger(7)).toBe(7);
  });

  test.each(["", "abc", null, undefined])("%s is no number", (value) => {
    expect(leadingInteger(value)).toBeNaN();
  });
});

test("compareText sorts by code unit, as sorting does with no comparator", () => {
  const names = ["b", "a", "B", "é", "10", "9", "a"];

  expect(names.toSorted(compareText)).toStrictEqual([
    "10",
    "9",
    "B",
    "a",
    "a",
    "b",
    "é",
  ]);
});
