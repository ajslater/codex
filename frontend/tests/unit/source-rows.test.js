/*
 * Tests for the Tag Online dialog's source rows.
 *
 * Each row is off (an unchecked box), on and searched (a checked box with
 * its switch on Search) or on and tagged by id (the switch on By ID, with
 * the id's field). A token that names another source moves to that
 * source's row, which turns on By ID; one that can't go there, or that is
 * nobody's, stays and says why.
 */
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import {
  BY_ID,
  detectSource,
  SEARCH,
  tokenSource,
} from "@/components/online-tag/issue-ids";
import OnlineTagSourceRows from "@/components/online-tag/source-rows.vue";
import vuetify from "@/plugins/vuetify";

const ALL = Object.freeze(["metron", "comicvine", "versedb"]);
const METRON_URL = "https://metron.cloud/issue/12345/";
const LABELS = Object.freeze({
  metron: "Metron Cloud",
  comicvine: "Comic Vine",
  versedb: "VerseDB",
});

// Each model handed back as a parent's v-model would.
function mountRows(props = {}) {
  let wrapper = null;
  const handBack = (key) => (value) => wrapper?.setProps({ [key]: value });
  wrapper = mount(OnlineTagSourceRows, {
    props: {
      rows: [...ALL],
      selected: [],
      modes: {},
      ids: {},
      "onUpdate:selected": handBack("selected"),
      "onUpdate:modes": handBack("modes"),
      "onUpdate:ids": handBack("ids"),
      "onUpdate:invalid": handBack("invalid"),
      ...props,
    },
    attachTo: document.body,
    global: { plugins: [vuetify] },
  });
  // What the rows said while mounting, before there was a wrapper.
  const invalid = wrapper.emitted("update:invalid")?.at(-1)?.[0];
  if (invalid !== undefined) wrapper.setProps({ invalid });
  return wrapper;
}

const row = (wrapper, source) =>
  wrapper.findAll(".sourceRow")[ALL.indexOf(source)];
const checkbox = (wrapper, source) =>
  wrapper.find(`input[type="checkbox"][value="${source}"]`);
const modeSwitch = (wrapper, source) =>
  row(wrapper, source).find(".sourceMode");
const field = (wrapper, source) =>
  wrapper.find(`input[aria-label="${LABELS[source]} issue ID or URL"]`);

async function leave(wrapper, source) {
  await field(wrapper, source).trigger("change");
}

async function paste(wrapper, source, text) {
  const input = field(wrapper, source);
  await input.trigger("paste");
  input.element.value = text;
  await input.trigger("input");
}

async function switchTo(wrapper, source, label) {
  const button = modeSwitch(wrapper, source)
    .findAll("button")
    .find((b) => b.text() === label);
  await button.trigger("click");
  await wrapper.vm.$nextTick();
}

// Keystrokes only: VTU's setValue also fires change, as leaving does.
async function type(wrapper, source, text) {
  const input = field(wrapper, source);
  input.element.value = text;
  await input.trigger("input");
}

// One comic, every row checked and on By ID.
const allById = () => ({
  selected: [...ALL],
  modes: Object.fromEntries(ALL.map((source) => [source, BY_ID])),
});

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

describe("OnlineTagSourceRows", () => {
  test("each of the three states has its own look", () => {
    const wrapper = mountRows({
      selected: ["metron", "comicvine"],
      modes: { metron: BY_ID, comicvine: SEARCH },
      ids: { metron: "12345" },
    });

    // Off: the box alone.
    expect(checkbox(wrapper, "versedb").element.checked).toBe(false);
    expect(modeSwitch(wrapper, "versedb").exists()).toBe(false);
    expect(field(wrapper, "versedb").exists()).toBe(false);
    // On, searched: the switch, no field.
    expect(checkbox(wrapper, "comicvine").element.checked).toBe(true);
    expect(modeSwitch(wrapper, "comicvine").exists()).toBe(true);
    expect(field(wrapper, "comicvine").exists()).toBe(false);
    // On, by id: the switch and the field.
    expect(modeSwitch(wrapper, "metron").exists()).toBe(true);
    expect(field(wrapper, "metron").element.value).toBe("12345");
  });

  test("the switch is named for its source", () => {
    const wrapper = mountRows({ selected: ["comicvine"] });

    expect(modeSwitch(wrapper, "comicvine").attributes("aria-label")).toBe(
      "Comic Vine search or by ID",
    );
  });

  test("without modes the rows are their checkboxes alone", () => {
    const wrapper = mountRows({ ...allById(), showModes: false });

    expect(wrapper.findAll('input[type="checkbox"]')).toHaveLength(ALL.length);
    expect(wrapper.find(".sourceMode").exists()).toBe(false);
    expect(field(wrapper, "metron").exists()).toBe(false);
    expect(wrapper.props("invalid")).toBe(false);
  });

  test("a disabled source can't be checked and has no switch", () => {
    const wrapper = mountRows({
      selected: ["comicvine"],
      disabledSources: { comicvine: "Comic Vine has no API key." },
    });

    expect(checkbox(wrapper, "comicvine").element.disabled).toBe(true);
    expect(modeSwitch(wrapper, "comicvine").exists()).toBe(false);
  });

  test("checking a box turns its row on, searched", async () => {
    const wrapper = mountRows();

    await checkbox(wrapper, "comicvine").setValue(true);

    expect(wrapper.props("selected")).toEqual(["comicvine"]);
    expect(modeSwitch(wrapper, "comicvine").exists()).toBe(true);
    expect(field(wrapper, "comicvine").exists()).toBe(false);
  });

  test("By ID shows the field and focuses it", async () => {
    const wrapper = mountRows({ selected: ["comicvine"] });

    await switchTo(wrapper, "comicvine", "By ID");

    expect(wrapper.props("modes")).toEqual({ comicvine: BY_ID });
    expect(document.activeElement).toBe(field(wrapper, "comicvine").element);
    wrapper.unmount();
  });

  test("Search and unchecking keep the text for when the row comes back", async () => {
    const wrapper = mountRows({
      selected: ["metron"],
      modes: { metron: BY_ID },
      ids: { metron: "12345" },
    });

    await switchTo(wrapper, "metron", "Search");
    expect(field(wrapper, "metron").exists()).toBe(false);
    expect(wrapper.props("ids")).toEqual({ metron: "12345" });

    await checkbox(wrapper, "metron").setValue(false);
    await checkbox(wrapper, "metron").setValue(true);
    await switchTo(wrapper, "metron", "By ID");

    expect(field(wrapper, "metron").element.value).toBe("12345");
  });

  test("an empty By ID row is invalid until it has an id", async () => {
    const wrapper = mountRows({ selected: ["metron"] });

    await switchTo(wrapper, "metron", "By ID");
    expect(wrapper.props("invalid")).toBe(true);

    // Searched, it needs no id.
    await switchTo(wrapper, "metron", "Search");
    expect(wrapper.props("invalid")).toBe(false);

    await switchTo(wrapper, "metron", "By ID");
    await type(wrapper, "metron", "12345");
    expect(wrapper.props("invalid")).toBe(false);
  });

  test("a number stays in its row", async () => {
    const wrapper = mountRows(allById());

    await type(wrapper, "comicvine", "12345");
    await leave(wrapper, "comicvine");

    expect(wrapper.props("ids")).toEqual({ comicvine: "12345" });
  });

  test("a pasted url for another source moves there and turns it on By ID", async () => {
    const wrapper = mountRows({
      selected: ["comicvine"],
      modes: { comicvine: BY_ID },
    });

    await paste(wrapper, "comicvine", METRON_URL);

    expect(wrapper.props("ids")).toEqual({ metron: METRON_URL });
    expect(wrapper.props("selected")).toEqual(["comicvine", "metron"]);
    // The row it left goes back to Search.
    expect(wrapper.props("modes")).toEqual({
      comicvine: SEARCH,
      metron: BY_ID,
    });
    expect(field(wrapper, "metron").element.value).toBe(METRON_URL);
    expect(field(wrapper, "comicvine").exists()).toBe(false);
    expect(wrapper.props("invalid")).toBe(false);
  });

  test("a typed prefix moves only once the field is left", async () => {
    const wrapper = mountRows(allById());

    // Half-typed: it already names Comic Vine, but stays put.
    await type(wrapper, "metron", "comicvine");
    expect(wrapper.props("ids")).toEqual({ metron: "comicvine" });
    expect(wrapper.props("invalid")).toBe(true);

    await type(wrapper, "metron", "comicvine:4000-456");
    await leave(wrapper, "metron");

    expect(wrapper.props("ids")).toEqual({ comicvine: "comicvine:4000-456" });
  });

  test("a token for a disabled source stays and says why", async () => {
    const reason = "Comic Vine has no API key.";
    const wrapper = mountRows({
      selected: ["metron"],
      modes: { metron: BY_ID },
      disabledSources: { comicvine: reason },
    });

    await paste(wrapper, "metron", "4000-456");

    expect(wrapper.props("ids")).toEqual({ metron: "4000-456" });
    expect(wrapper.text()).toContain(`That is a Comic Vine ID. ${reason}`);
    expect(wrapper.props("invalid")).toBe(true);
  });

  test("a token for a source with no row stays and says so", async () => {
    const wrapper = mountRows({
      rows: ["metron"],
      selected: ["metron"],
      modes: { metron: BY_ID },
    });

    await paste(wrapper, "metron", "4000-456");

    expect(wrapper.props("ids")).toEqual({ metron: "4000-456" });
    expect(wrapper.text()).toContain(
      "That is a Comic Vine ID, which can't be used here.",
    );
  });

  test("a token that is nobody's shows a field error", async () => {
    const wrapper = mountRows({
      selected: ["metron"],
      modes: { metron: BY_ID },
    });

    await type(wrapper, "metron", "not-an-id");
    await leave(wrapper, "metron");

    expect(wrapper.text()).toContain("Not a Metron Cloud issue ID or URL.");
    expect(wrapper.props("invalid")).toBe(true);

    // Fixing it clears the error.
    await type(wrapper, "metron", "12");
    expect(wrapper.text()).not.toContain("Not a Metron Cloud issue ID");
    expect(wrapper.props("invalid")).toBe(false);
  });

  test("emptying the ids clears what the fields complained about", async () => {
    const wrapper = mountRows(allById());
    await type(wrapper, "metron", "nope");
    await leave(wrapper, "metron");
    expect(wrapper.text()).toContain("Not a Metron Cloud issue ID");

    await wrapper.setProps({ ids: {} });

    expect(wrapper.text()).not.toContain("Not a Metron Cloud issue ID");
  });

  test("Enter submits a usable entry", async () => {
    const wrapper = mountRows({
      selected: ["metron"],
      modes: { metron: BY_ID },
    });

    await type(wrapper, "metron", "12345");
    await field(wrapper, "metron").trigger("keydown", { key: "Enter" });

    expect(wrapper.emitted("submit")).toHaveLength(1);
  });

  test("Enter moves a misplaced token first, then submits", async () => {
    const wrapper = mountRows({
      selected: ["comicvine"],
      modes: { comicvine: BY_ID },
    });

    await type(wrapper, "comicvine", METRON_URL);
    await field(wrapper, "comicvine").trigger("keydown", { key: "Enter" });

    expect(wrapper.props("ids")).toEqual({ metron: METRON_URL });
    expect(wrapper.emitted("update:invalid").at(-1)).toEqual([false]);
    expect(wrapper.emitted("submit")).toHaveLength(1);
  });

  test("Enter does not submit what no row can take", async () => {
    const wrapper = mountRows(allById());

    await type(wrapper, "metron", "nope");
    await field(wrapper, "metron").trigger("keydown", { key: "Enter" });

    expect(wrapper.emitted("submit")).toBeUndefined();
  });
});

export default {};
