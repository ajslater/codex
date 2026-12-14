/*
 * Tests for the unified Online Tagging dialog.
 *
 * One pane: a row per source, each with an issue id field, and the search
 * controls. A checked source with an id is fetched by that id; the rest are
 * searched, in one session — so the action button reads "Search", "Tag by
 * ID", or "Tag by ID & Search" depending on how many selected sources are
 * pinned. The id fields only appear when the selection is a single,
 * id-taggable comic.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test, vi } from "vitest";

import { HTTP } from "@/api/v4/base";
import TAGGING_ESTIMATE from "@/choices/tagging-estimate.json";
import OnlineTagLauncherDialog from "@/components/online-tag/launcher-dialog.vue";
import vuetify from "@/plugins/vuetify";
import { useAdminStore } from "@/stores/admin";
import { useOnlineTagStore } from "@/stores/online-tag";

// Render the dialog body inline instead of through v-dialog's overlay/teleport
// (which need browser APIs happy-dom lacks). The activator slot is dropped.
const VDialogStub = { name: "VDialog", template: "<div><slot /></div>" };

function mountDialog({
  book = { collection: "comics", pk: 7, ids: [7], childCount: 1 },
  taggingDefaults = {
    configuredSources: ["metron", "comicvine"],
  },
  identifiers = [],
} = {}) {
  const pinia = createTestingPinia();
  const wrapper = mount(OnlineTagLauncherDialog, {
    props: { book, identifiers },
    global: {
      plugins: [vuetify, pinia],
      stubs: { VDialog: VDialogStub, RouterLink: true },
    },
  });
  const adminStore = useAdminStore();
  adminStore.taggingDefaults = taggingDefaults;
  const onlineTagStore = useOnlineTagStore();
  return { wrapper, onlineTagStore };
}

function sourceInput(wrapper, source) {
  return wrapper
    .findComponent({ name: "VCheckboxGroup" })
    .find(`input[value="${source}"]`);
}

const LABELS = Object.freeze({
  metron: "Metron Cloud",
  comicvine: "Comic Vine",
  versedb: "VerseDB",
});
const METRON_URL = "https://metron.cloud/issue/12345/";

function idField(wrapper, source) {
  return wrapper.find(`input[aria-label="${LABELS[source]} issue ID or URL"]`);
}

async function pasteId(wrapper, source, text) {
  const input = idField(wrapper, source);
  await input.trigger("paste");
  input.element.value = text;
  await input.trigger("input");
  await wrapper.vm.$nextTick();
}

async function typeId(wrapper, source, text) {
  const input = idField(wrapper, source);
  input.element.value = text;
  await input.trigger("input");
}

describe("OnlineTagLauncherDialog", () => {
  describe("action button", () => {
    test("reads Search when nothing is pinned", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.actionLabel).toBe("Search");
    });

    test("reads Tag by ID when every selected source is pinned", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron"];
      wrapper.vm.ids = { metron: "12345" };
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.actionLabel).toBe("Tag by ID");
    });

    test("reads Tag by ID & Search when only some sources are pinned", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.ids = { metron: "12345" };
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.actionLabel).toBe("Tag by ID & Search");
    });

    test("search is disabled without a selected source", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = [];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.actionDisabled).toBe(true);
    });

    test("an unpinned source is still searchable, so submit stays enabled", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.actionDisabled).toBe(false);
    });

    test("an id for an unconfigured source blocks submit and says why", async () => {
      const { wrapper } = mountDialog({
        taggingDefaults: {
          configuredSources: ["metron"],
        },
      });
      wrapper.vm.sources = ["metron"];
      await wrapper.vm.$nextTick();

      await pasteId(wrapper, "metron", "comicvine:4000-456");

      expect(wrapper.vm.pinnedIds).toEqual({ metron: "comicvine:4000-456" });
      expect(wrapper.text()).toContain(
        "That is a Comic Vine ID. Comic Vine has no API key.",
      );
      expect(wrapper.vm.actionDisabled).toBe(true);
    });

    test("disables the action when no source credentials are configured", () => {
      const { wrapper } = mountDialog({
        taggingDefaults: {
          configuredSources: [],
        },
      });

      expect(wrapper.vm.allSourcesDisabled).toBe(true);
      expect(wrapper.vm.actionDisabled).toBe(true);
    });
  });

  describe("source rows", () => {
    test("an unconfigured source is disabled and the group says why", async () => {
      const { wrapper } = mountDialog({
        taggingDefaults: {
          configuredSources: ["metron"],
        },
      });
      wrapper.vm.sources = ["metron"];
      await wrapper.vm.$nextTick();

      expect(wrapper.findComponent({ name: "VCheckboxGroup" }).exists()).toBe(
        true,
      );
      expect(sourceInput(wrapper, "metron").element.disabled).toBe(false);
      expect(sourceInput(wrapper, "comicvine").element.disabled).toBe(true);
      expect(sourceInput(wrapper, "versedb").element.disabled).toBe(true);
      expect(wrapper.text()).toContain(
        "Comic Vine and VerseDB have no API key. Add one in Admin → Tagging.",
      );
      // Its id field is disabled too, and says so.
      expect(idField(wrapper, "comicvine").element.disabled).toBe(true);
      expect(wrapper.text()).toContain("Comic Vine has no API key.");
    });

    test("an empty selection explains the disabled action", async () => {
      const { wrapper } = mountDialog();
      wrapper.vm.sources = [];
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).toContain("Pick at least one source");
      expect(wrapper.vm.actionDisabled).toBe(true);
    });

    test("checking a source adds it to the selection", async () => {
      const { wrapper } = mountDialog();
      wrapper.vm.sources = ["metron"];
      await wrapper.vm.$nextTick();

      await sourceInput(wrapper, "comicvine").setValue(true);

      expect(wrapper.vm.sources).toEqual(["metron", "comicvine"]);
      expect(wrapper.text()).not.toContain("Pick at least one source");
    });

    test("entering an id checks its row", async () => {
      const { wrapper } = mountDialog();
      wrapper.vm.sources = ["comicvine"];
      await wrapper.vm.$nextTick();
      expect(sourceInput(wrapper, "metron").element.checked).toBe(false);

      await typeId(wrapper, "metron", "12345");
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.sources).toContain("metron");
      expect(sourceInput(wrapper, "metron").element.checked).toBe(true);
    });

    test("unchecking keeps the text and sends nothing for it", async () => {
      const { wrapper, onlineTagStore } = mountDialog();
      wrapper.vm.sources = ["comicvine"];
      await wrapper.vm.$nextTick();
      await typeId(wrapper, "metron", "12345");
      await wrapper.vm.$nextTick();

      await sourceInput(wrapper, "metron").setValue(false);
      // Typing in another row does not check it again.
      await typeId(wrapper, "comicvine", "4000-456");
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.sources).toEqual(["comicvine"]);
      expect(idField(wrapper, "metron").element.value).toBe("12345");
      expect(wrapper.vm.pinnedIds).toEqual({ comicvine: "4000-456" });

      await wrapper.vm.submit();
      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({
          sources: ["comicvine"],
          ids: { comicvine: "4000-456" },
        }),
      );
    });

    test("a bare number in the Comic Vine row pins Comic Vine", async () => {
      const { wrapper } = mountDialog();
      wrapper.vm.sources = ["metron", "comicvine"];
      await wrapper.vm.$nextTick();

      await typeId(wrapper, "comicvine", "12345");
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.pinnedIds).toEqual({ comicvine: "12345" });
      expect(wrapper.vm.actionLabel).toBe("Tag by ID & Search");
    });

    test("a Metron url pasted in the Comic Vine row moves to Metron's", async () => {
      const { wrapper } = mountDialog();
      wrapper.vm.sources = ["comicvine"];
      await wrapper.vm.$nextTick();

      await pasteId(wrapper, "comicvine", METRON_URL);

      expect(idField(wrapper, "metron").element.value).toBe(METRON_URL);
      expect(idField(wrapper, "comicvine").element.value).toBe("");
      expect(wrapper.vm.sources).toEqual(["comicvine", "metron"]);
      expect(wrapper.vm.pinnedIds).toEqual({ metron: METRON_URL });
    });

    test("an id no field can read blocks submit and says why", async () => {
      const { wrapper } = mountDialog();
      wrapper.vm.sources = ["metron"];
      await wrapper.vm.$nextTick();

      await typeId(wrapper, "metron", "issue twelve");
      await idField(wrapper, "metron").trigger("change");
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).toContain("Not a Metron Cloud issue ID or URL.");
      expect(wrapper.vm.actionDisabled).toBe(true);
    });

    test("Enter in an id field submits", async () => {
      const { wrapper, onlineTagStore } = mountDialog();
      wrapper.vm.sources = ["metron"];
      await wrapper.vm.$nextTick();

      await typeId(wrapper, "metron", "12345");
      await idField(wrapper, "metron").trigger("keydown", { key: "Enter" });

      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({ ids: { metron: "12345" } }),
      );
    });
  });

  describe("idTaggable (whether the id fields exist)", () => {
    test("true for a single comic", async () => {
      const { wrapper } = mountDialog();
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.idTaggable).toBe(true);
      expect(idField(wrapper, "metron").exists()).toBe(true);
    });

    test("false for a group", () => {
      const { wrapper } = mountDialog({
        book: { collection: "series", pk: 3, ids: [3] },
      });
      expect(wrapper.vm.idTaggable).toBe(false);
    });

    test("several comics get the checkboxes alone", async () => {
      const { wrapper } = mountDialog({
        book: { collection: "comics", ids: [7, 8] },
      });
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.idTaggable).toBe(false);
      expect(idField(wrapper, "metron").exists()).toBe(false);
      expect(sourceInput(wrapper, "metron").exists()).toBe(true);
    });
  });

  describe("submit", () => {
    test("an unpinned session starts a plain search", async () => {
      const { wrapper, onlineTagStore } = mountDialog();

      wrapper.vm.sources = ["metron"];
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({
          collection: "comics",
          pks: [7],
          sources: ["metron"],
          mode: "auto",
          promptsMode: "ask",
          ids: {},
        }),
      );
    });

    test("submits sources in the admin-configured priority order", async () => {
      const { wrapper, onlineTagStore } = mountDialog();
      const adminStore = useAdminStore();
      adminStore.taggingDefaults = {
        configuredSources: ["metron", "comicvine"],
        defaultSources: ["comicvine", "metron"],
      };

      // Checkbox v-model recorded the clicks metron-first...
      wrapper.vm.sources = ["metron", "comicvine"];
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      // ...but the session is started in the admin's priority order.
      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({ sources: ["comicvine", "metron"] }),
      );
    });

    test("a mixed session sends the pinned id and both sources", async () => {
      const { wrapper, onlineTagStore } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.ids = { metron: "metron:12345" };
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({
          ids: { metron: "metron:12345" },
          sources: ["metron", "comicvine"],
        }),
      );
      expect(wrapper.emitted("started")).toBeTruthy();
    });

    test("a fully pinned session still goes through startSession", async () => {
      const { wrapper, onlineTagStore } = mountDialog();

      wrapper.vm.sources = ["metron"];
      wrapper.vm.ids = { metron: "12345" };
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({ ids: { metron: "12345" } }),
      );
      expect(wrapper.emitted("started")).toBeTruthy();
    });

    test("both sources pinned sends both ids", async () => {
      const { wrapper, onlineTagStore } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.ids = { metron: "12345", comicvine: "4000-456" };
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({
          ids: { metron: "12345", comicvine: "4000-456" },
        }),
      );
    });

    test("a stale id can't leak from a selection with no id fields", async () => {
      const { wrapper, onlineTagStore } = mountDialog({
        book: { collection: "comics", ids: [7, 8], childCount: 2 },
      });

      wrapper.vm.sources = ["metron"];
      wrapper.vm.ids = { metron: "12345" };
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(wrapper.vm.idTaggable).toBe(false);
      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({ ids: {} }),
      );
    });
  });

  describe("this comic's ids", () => {
    test("offers the comic's Metron / Comic Vine ids as chips", async () => {
      const { wrapper } = mountDialog({
        identifiers: [
          {
            source: "metron",
            type: "comic",
            code: "12345",
            displayName: "Metron",
          },
          {
            source: "comicvine",
            type: "comic",
            code: "4000-67890",
            displayName: "Comic Vine",
          },
          { source: "gcd", type: "comic", code: "999", displayName: "GCD" },
        ],
      });
      await wrapper.vm.$nextTick();

      // GCD isn't a taggable source, so it's excluded.
      expect(wrapper.vm.existingOptions.map((o) => o.value)).toEqual([
        "metron:12345",
        "comicvine:4000-67890",
      ]);
      expect(wrapper.text()).toContain("This comic's IDs:");
    });

    test("excludes non-issue identifiers", () => {
      const { wrapper } = mountDialog({
        identifiers: [
          {
            source: "comicvine",
            type: "publisher",
            code: "4010-1",
            displayName: "Comic Vine",
          },
        ],
      });

      expect(wrapper.vm.existingOptions).toEqual([]);
      expect(wrapper.text()).not.toContain("This comic's IDs:");
    });

    test("a chip fills its source's field and checks its row", async () => {
      const { wrapper } = mountDialog({
        identifiers: [
          {
            source: "metron",
            type: "comic",
            code: "12345",
            displayName: "Metron",
          },
          {
            source: "comicvine",
            type: "comic",
            code: "4000-67890",
            displayName: "Comic Vine",
          },
        ],
      });
      wrapper.vm.sources = ["comicvine"];
      await wrapper.vm.$nextTick();

      const chips = wrapper.findAll(".existingIdChip");
      await chips[0].trigger("click");
      await chips[1].trigger("click");
      await wrapper.vm.$nextTick();

      expect(idField(wrapper, "metron").element.value).toBe("12345");
      expect(idField(wrapper, "comicvine").element.value).toBe("4000-67890");
      expect(wrapper.vm.sources).toContain("metron");
      expect(wrapper.vm.pinnedIds).toEqual({
        metron: "12345",
        comicvine: "4000-67890",
      });
    });

    test("a code its field can't read alone keeps its prefix", () => {
      const { wrapper } = mountDialog({
        identifiers: [
          {
            source: "metron",
            type: "comic",
            code: "abc-12",
            displayName: "Metron",
          },
        ],
      });

      expect(wrapper.vm.existingOptions[0].fill).toBe("metron:abc-12");
    });
  });

  describe("search controls with every source pinned", () => {
    test("match mode and prompts are disabled and explain why", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron"];
      wrapper.vm.ids = { metron: "12345" };
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.searchControlsDisabled).toBe(true);
      expect(wrapper.vm.matchModeHint).toBe(
        "Not used when all sources are tagged by ID.",
      );
      expect(wrapper.vm.promptsModeHint).toBe(
        "Not used when all sources are tagged by ID.",
      );
    });

    test("they come back for a mixed session", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.ids = { metron: "12345" };
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.searchControlsDisabled).toBe(false);
      expect(wrapper.vm.promptsModeHint).toContain("Pauses on ambiguous");
    });
  });

  describe("source lists", () => {
    test("the sources hint says what an id does, for one comic only", async () => {
      const one = mountDialog().wrapper;
      await one.vm.$nextTick();
      expect(one.text()).toContain(
        "A source with an ID is fetched by it; the rest are searched.",
      );

      const many = mountDialog({
        book: { collection: "comics", ids: [7, 8] },
      }).wrapper;
      await many.vm.$nextTick();
      expect(many.text()).toContain("Metron Cloud");
      expect(many.text()).not.toContain("A source with an ID");
    });

    test("merge is offered only with two or more configured sources", () => {
      expect(mountDialog().wrapper.vm.multipleConfigured).toBe(true);
      const one = mountDialog({
        taggingDefaults: { configuredSources: ["metron"] },
      }).wrapper;
      expect(one.vm.multipleConfigured).toBe(false);
      expect(one.text()).not.toContain("Merge all sources");
    });
  });

  describe("merge all sources", () => {
    test("defaults the search checkbox from the admin tagging default on open", async () => {
      const { wrapper } = mountDialog({
        taggingDefaults: {
          configuredSources: ["metron", "comicvine"],
          defaultSources: ["metron", "comicvine"],
          mergeAllSources: true,
        },
      });
      vi.spyOn(HTTP, "post").mockResolvedValue({ data: {} });

      // Data default is off; opening the dialog seeds it from the admin default.
      expect(wrapper.vm.mergeAllSources).toBe(false);
      await wrapper.vm.initFromDefaults();

      expect(wrapper.vm.mergeAllSources).toBe(true);
      expect(wrapper.vm.canMerge).toBe(true);
    });

    test("passes mergeAllSources through startSession", async () => {
      const { wrapper, onlineTagStore } = mountDialog();

      wrapper.vm.activeTab = "search";
      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.mergeAllSources = true;
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({ mergeAllSources: true }),
      );
    });

    test("its hint says the higher-priority source wins a merge", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.mergeAllSourcesHint).toContain(
        "their results are merged, the higher-priority source winning where they disagree",
      );
      expect(wrapper.text()).toContain(
        "the higher-priority source winning where they disagree",
      );
    });

    test("is enabled only with two or more sources selected", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.activeTab = "search";
      wrapper.vm.sources = ["metron", "comicvine"];
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.canMerge).toBe(true);

      wrapper.vm.sources = ["metron"];
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.canMerge).toBe(false);
    });

    test("sums per-source calls when merging two sources", async () => {
      const { wrapper } = mountDialog({
        book: { collection: "series", pk: 3, ids: [3], childCount: 10 },
      });

      wrapper.vm.activeTab = "search";
      wrapper.vm.sources = ["metron", "comicvine"];
      await wrapper.vm.$nextTick();
      // comicbox prices each source; the dialog only combines the prices.
      const { metron, comicvine } = TAGGING_ESTIMATE.requestsPerComic;
      const perComic = [metron.balanced, comicvine.balanced];
      // First-match-wins bills the costliest source, x 10 comics.
      expect(wrapper.vm.totalCalls).toBe(Math.max(...perComic) * 10);

      wrapper.vm.mergeAllSources = true;
      await wrapper.vm.$nextTick();
      // Merge sums per-source calls, x 10 comics.
      expect(wrapper.vm.totalCalls).toBe((perComic[0] + perComic[1]) * 10);
    });
  });

  describe("effort hint", () => {
    /*
     * The request count hangs off effort, not match mode: match mode
     * decides how a verdict is applied once the calls are spent.
     */
    test("appends the Comic Vine request count when Comic Vine is active", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.effort = "balanced";
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.effortHint).toContain("~7 Comic Vine requests/comic.");
    });

    test("more effort buys more requests", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["comicvine"];
      wrapper.vm.effort = "minimal";
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.effortHint).toContain("~5 Comic Vine requests/comic.");

      wrapper.vm.effort = "thorough";
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.effortHint).toContain("~8 Comic Vine requests/comic.");
    });

    test("omits the request-count tail on a Metron-only run", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron"];
      wrapper.vm.effort = "thorough";
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.effortHint).not.toContain("requests/comic");
    });

    test("match mode says nothing about request counts", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.matchMode = "careful";
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.matchModeHint).toContain("high-confidence");
      expect(wrapper.vm.matchModeHint).not.toContain("requests/comic");
    });

    test("careful and ask describe the Metron cover match", async () => {
      // comicbox 5.6.2 writes a clear Metron cover match under careful
      // and lists it first under ask.
      const { wrapper } = mountDialog();

      wrapper.vm.matchMode = "careful";
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.matchModeHint).toContain("clear Metron cover match");

      wrapper.vm.sources = ["metron"];
      wrapper.vm.promptsMode = "ask";
      wrapper.vm.matchMode = "ask";
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.matchModeHint).toContain("cover match first");
    });
  });
});

export default {};
