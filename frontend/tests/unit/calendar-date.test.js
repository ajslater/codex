/*
 * A comic's date must show the day it names, in every time zone.
 *
 * Behavior locked in here:
 *   - The date arrives as a bare "2005-05-01", which `new Date` reads as
 *     UTC midnight. Formatted in local time that is April 30 anywhere
 *     west of Greenwich, so the browser's date caption and date column
 *     showed every comic a day early.
 *   - The metadata header builds its date from year, month and day, and
 *     passed the 1-based month straight to `new Date`, whose months count
 *     from 0, so it showed the month after: May as June, December as the
 *     next January.
 *
 * CI runs in UTC, where the first bug cannot show, so this file pins a
 * zone west of it. The pin is hoisted above the imports because
 * `@/datetime` builds its formatters, which capture the zone, on import.
 * Vitest runs each test file in a worker of its own, so the pin stays here.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test, vi } from "vitest";

import OrderByCaption from "@/components/browser/card/order-by-caption.vue";
import BrowserTableCell from "@/components/browser/table/browser-table-cell.vue";
import MetadataHeader from "@/components/metadata/metadata-header.vue";
import { formatCalendarDate } from "@/datetime";
import vuetify from "@/plugins/vuetify";
import { useMetadataStore } from "@/stores/metadata";

vi.hoisted(() => {
  process.env.TZ = "America/Los_Angeles";
});

function captionText(orderValue) {
  const pinia = createTestingPinia({
    initialState: { browser: { settings: { orderBy: "date" } } },
  });
  return mount(OrderByCaption, {
    props: { item: { orderValue, collection: "comics" } },
    global: { plugins: [pinia, vuetify] },
  }).text();
}

function cellText(date) {
  const pinia = createTestingPinia({
    initialState: {
      auth: { user: null },
      browser: { settings: { twentyFourHourTime: false } },
      readingLists: { myLists: [], myListsLoaded: true },
    },
  });
  return mount(BrowserTableCell, {
    props: { column: "date", row: { date } },
    global: { plugins: [pinia, vuetify] },
  })
    .find(".tableTextCell")
    .text();
}

function headerDate(md) {
  const pinia = createTestingPinia({
    initialState: { browser: { settings: { search: "" } } },
  });
  const metadataStore = useMetadataStore();
  metadataStore.md = { loaded: true, collection: "comics", ids: [1], ...md };
  return mount(MetadataHeader, {
    global: {
      plugins: [pinia, vuetify],
      stubs: {
        MetadataControls: true,
        MetadataBookCover: true,
        MetadataTags: true,
        MetadataText: true,
      },
    },
    props: { collection: "comics", book: { collection: "comics", ids: [1] } },
  }).vm.date;
}

// What the header should say, spelled with `Date`'s 0-based month.
const longDate = (monthIndex, day) =>
  new Date(2005, monthIndex, day).toLocaleDateString("default", {
    year: "numeric",
    month: "long",
    day: "numeric",
  });

describe("calendar dates", () => {
  test("the pinned zone is west of UTC", () => {
    // Guards the tests below: without the pin they pass on a broken build.
    expect(new Date("2005-05-01").getDate()).toBe(30);
  });

  test.each(["2005-05-01", "2005-05-15", "2005-01-01", "1999-12-31"])(
    "formatCalendarDate keeps %s",
    (date) => {
      expect(formatCalendarDate(date)).toBe(date);
    },
  );

  test("formatCalendarDate shows nothing for no date", () => {
    expect(formatCalendarDate(null)).toBe("");
    expect(formatCalendarDate("")).toBe("");
  });

  test("formatCalendarDate passes through what is not a date", () => {
    expect(formatCalendarDate("someday")).toBe("someday");
  });

  test("the card caption shows the comic's own day", () => {
    expect(captionText("2005-05-01")).toBe("2005-05-01");
  });

  test("the table's date column shows the comic's own day", () => {
    expect(cellText("2005-05-01")).toBe("2005-05-01");
  });

  test("the metadata header shows the comic's own month", () => {
    expect(headerDate({ year: 2005, month: 5, day: 1 })).toBe(longDate(4, 1));
  });

  test("the metadata header keeps December in its own year", () => {
    expect(headerDate({ year: 2005, month: 12, day: 25 })).toBe(
      longDate(11, 25),
    );
  });
});
