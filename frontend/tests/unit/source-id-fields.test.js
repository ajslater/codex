/*
 * Tests for the per-source issue id fields shared by the Tag Online dialog
 * and the Match Review panel.
 *
 * Each source has its own field. A token that names another source moves
 * to that source's field; one that can't go there, or that is nobody's,
 * stays and says why.
 */
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import { detectSource, tokenSource } from "@/components/online-tag/issue-ids";
import OnlineTagSourceIdFields from "@/components/online-tag/source-id-fields.vue";
import vuetify from "@/plugins/vuetify";

const ALL = Object.freeze(["metron", "comicvine", "versedb"]);
const METRON_URL = "https://metron.cloud/issue/12345/";

function mountFields({ props = {}, slots = {} } = {}) {
  const wrapper = mount(OnlineTagSourceIdFields, {
    props: {
      sources: [...ALL],
      modelValue: {},
      "onUpdate:modelValue": (modelValue) => wrapper.setProps({ modelValue }),
      "onUpdate:invalid": (invalid) => wrapper.setProps({ invalid }),
      ...props,
    },
    slots,
    global: { plugins: [vuetify] },
  });
  return wrapper;
}

const field = (wrapper, source) =>
  wrapper.find(`input[aria-label="${labelOf(source)} issue ID or URL"]`);
const labelOf = (source) =>
  ({ metron: "Metron Cloud", comicvine: "Comic Vine", versedb: "VerseDB" })[
    source
  ];

async function leave(wrapper, source) {
  await field(wrapper, source).trigger("change");
}

async function paste(wrapper, source, text) {
  const input = field(wrapper, source);
  await input.trigger("paste");
  input.element.value = text;
  await input.trigger("input");
}

// Keystrokes only: VTU's setValue also fires change, as leaving does.
async function type(wrapper, source, text) {
  const input = field(wrapper, source);
  input.element.value = text;
  await input.trigger("input");
}

describe("issue-ids", () => {
  test("urls, prefixes and Comic Vine's 4000- code name their source", () => {
    expect(detectSource(METRON_URL)).toBe("metron");
    expect(detectSource("Comicvine:4000-1")).toBe("comicvine");
    expect(detectSource("https://comicvine.gamespot.com/x/4000-67890/")).toBe(
      "comicvine",
    );
    expect(detectSource("4000-67890")).toBe("comicvine");
    expect(detectSource("versedb:123")).toBe("versedb");
    expect(detectSource("https://versedb.com/issue/1215061/slug")).toBe(
      "versedb",
    );
    expect(detectSource("12345")).toBeNull();
  });

  test("a bare number belongs to the field it was typed in", () => {
    expect(tokenSource("12345", "metron")).toEqual({
      source: "metron",
      empty: false,
    });
    expect(tokenSource(METRON_URL, "comicvine").source).toBe("metron");
    expect(tokenSource("not an id", "metron").source).toBeNull();
    expect(tokenSource("  ", "metron").empty).toBe(true);
  });
});

describe("OnlineTagSourceIdFields", () => {
  test("one row per source, each named", () => {
    const wrapper = mountFields();

    expect(wrapper.findAll(".sourceIdRow")).toHaveLength(ALL.length);
    expect(wrapper.text()).toContain("Metron Cloud");
    expect(wrapper.text()).toContain("Comic Vine");
    expect(wrapper.text()).toContain("VerseDB");
  });

  test("without fields the rows are their prepended controls alone", () => {
    const wrapper = mountFields({
      props: { showFields: false },
      slots: { "row-prepend": ({ source }) => `[${source}]` },
    });

    expect(wrapper.findAll("input")).toHaveLength(0);
    expect(wrapper.text()).toContain("[metron]");
  });

  test("the row-prepend slot replaces the name", () => {
    const wrapper = mountFields({
      slots: { "row-prepend": ({ source }) => `box-${source}` },
    });

    expect(wrapper.text()).toContain("box-comicvine");
    expect(wrapper.text()).not.toContain("Comic Vine");
  });

  test("a number stays in its field", async () => {
    const wrapper = mountFields();

    await type(wrapper, "comicvine", "12345");
    await leave(wrapper, "comicvine");

    expect(wrapper.props("modelValue")).toEqual({ comicvine: "12345" });
    expect(wrapper.props("invalid")).toBe(false);
  });

  test("a pasted url for another source moves to its field", async () => {
    const wrapper = mountFields();

    await paste(wrapper, "comicvine", METRON_URL);

    expect(wrapper.props("modelValue")).toEqual({ metron: METRON_URL });
    expect(field(wrapper, "metron").element.value).toBe(METRON_URL);
    expect(field(wrapper, "comicvine").element.value).toBe("");
    expect(wrapper.props("invalid")).toBe(false);
  });

  test("a typed prefix moves only once the field is left", async () => {
    const wrapper = mountFields();

    // Half-typed: it already names Comic Vine, but stays put.
    await type(wrapper, "metron", "comicvine");
    expect(wrapper.props("modelValue")).toEqual({ metron: "comicvine" });
    expect(wrapper.props("invalid")).toBe(true);

    await type(wrapper, "metron", "comicvine:4000-456");
    await leave(wrapper, "metron");

    expect(wrapper.props("modelValue")).toEqual({
      comicvine: "comicvine:4000-456",
    });
    expect(wrapper.props("invalid")).toBe(false);
  });

  test("a token for a disabled source stays and says why", async () => {
    const reason = "Comic Vine has no API key.";
    const wrapper = mountFields({
      props: { disabledSources: { comicvine: reason } },
    });

    await paste(wrapper, "metron", "4000-456");

    expect(wrapper.props("modelValue")).toEqual({ metron: "4000-456" });
    expect(wrapper.text()).toContain(`That is a Comic Vine ID. ${reason}`);
    expect(wrapper.props("invalid")).toBe(true);
    // The disabled field says why it is disabled, too.
    expect(field(wrapper, "comicvine").element.disabled).toBe(true);
    expect(wrapper.text()).toContain(reason);
  });

  test("a token for a source with no row stays and says so", async () => {
    const wrapper = mountFields({ props: { sources: ["metron"] } });

    await paste(wrapper, "metron", "4000-456");

    expect(wrapper.props("modelValue")).toEqual({ metron: "4000-456" });
    expect(wrapper.text()).toContain(
      "That is a Comic Vine ID, which can't be used here.",
    );
  });

  test("a token that is nobody's shows a field error", async () => {
    const wrapper = mountFields();

    await type(wrapper, "metron", "not-an-id");
    await leave(wrapper, "metron");

    expect(wrapper.text()).toContain("Not a Metron Cloud issue ID or URL.");
    expect(wrapper.props("invalid")).toBe(true);

    // Fixing it clears the error.
    await type(wrapper, "metron", "12");
    expect(wrapper.text()).not.toContain("Not a Metron Cloud issue ID");
    expect(wrapper.props("invalid")).toBe(false);
  });

  test("emptying the model clears what the fields complained about", async () => {
    const wrapper = mountFields();
    await type(wrapper, "metron", "nope");
    await leave(wrapper, "metron");
    expect(wrapper.text()).toContain("Not a Metron Cloud issue ID");

    await wrapper.setProps({ modelValue: {} });

    expect(wrapper.text()).not.toContain("Not a Metron Cloud issue ID");
  });

  test("Enter submits a usable entry", async () => {
    const wrapper = mountFields();

    await type(wrapper, "metron", "12345");
    await field(wrapper, "metron").trigger("keydown", { key: "Enter" });

    expect(wrapper.emitted("submit")).toHaveLength(1);
  });

  test("Enter moves a misplaced token first, then submits", async () => {
    const wrapper = mountFields();

    await type(wrapper, "comicvine", METRON_URL);
    await field(wrapper, "comicvine").trigger("keydown", { key: "Enter" });

    expect(wrapper.props("modelValue")).toEqual({ metron: METRON_URL });
    expect(wrapper.emitted("update:invalid").at(-1)).toEqual([false]);
    expect(wrapper.emitted("submit")).toHaveLength(1);
  });

  test("Enter does not submit what no field can take", async () => {
    const wrapper = mountFields();

    await type(wrapper, "metron", "nope");
    await field(wrapper, "metron").trigger("keydown", { key: "Enter" });

    expect(wrapper.emitted("submit")).toBeUndefined();
  });
});

export default {};
