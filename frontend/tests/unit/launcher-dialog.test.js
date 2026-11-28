/*
 * Tests for the unified Online Tagging dialog.
 *
 * One pane: sources, optional per-source pinned ids, and the search controls.
 * A source with a pinned id is fetched by that id; the rest are searched, in
 * one session — so the action button reads "Search", "Tag by ID", or
 * "Tag by ID & Search" depending on how many selected sources are pinned. The
 * id inputs only appear when the selection is a single, id-taggable comic.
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
      wrapper.vm.idInputs = ["metron:12345"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.actionLabel).toBe("Tag by ID");
    });

    test("reads Tag by ID & Search when only some sources are pinned", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.idInputs = ["metron:12345"];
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

    test("an id for an unconfigured source blocks submit", async () => {
      const { wrapper } = mountDialog({
        taggingDefaults: {
          configuredSources: ["metron"],
        },
      });

      wrapper.vm.sources = ["metron"];
      wrapper.vm.idInputs = ["comicvine:4000-456"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.pinnedIds).toEqual({});
      expect(wrapper.vm.unconfiguredIdWarning).toContain("Comic Vine");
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

  describe("source checkboxes", () => {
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

    test("a pinned id checks its source's box", async () => {
      const { wrapper } = mountDialog();
      wrapper.vm.sources = ["comicvine"];
      await wrapper.vm.$nextTick();
      expect(sourceInput(wrapper, "metron").element.checked).toBe(false);

      wrapper.vm.idInputs = ["metron:12345"];
      await wrapper.vm.$nextTick();
      await wrapper.vm.$nextTick();

      expect(sourceInput(wrapper, "metron").element.checked).toBe(true);
    });
  });

  describe("idTaggable (whether the id inputs exist)", () => {
    test("true for a single comic", () => {
      const { wrapper } = mountDialog();
      expect(wrapper.vm.idTaggable).toBe(true);
    });

    test("false for a group", () => {
      const { wrapper } = mountDialog({
        book: { collection: "series", pk: 3, ids: [3] },
      });
      expect(wrapper.vm.idTaggable).toBe(false);
    });

    test("false for a multi-comic selection", () => {
      const { wrapper } = mountDialog({
        book: { collection: "comics", ids: [7, 8] },
      });
      expect(wrapper.vm.idTaggable).toBe(false);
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
      wrapper.vm.idInputs = ["metron:12345"];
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
      wrapper.vm.idInputs = ["metron:12345"];
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({ ids: { metron: "metron:12345" } }),
      );
      expect(wrapper.emitted("started")).toBeTruthy();
    });

    test("both sources pinned sends both ids", async () => {
      const { wrapper, onlineTagStore } = mountDialog();

      wrapper.vm.sources = ["metron", "comicvine"];
      wrapper.vm.idInputs = ["metron:12345", "comicvine:4000-456"];
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({
          ids: { metron: "metron:12345", comicvine: "comicvine:4000-456" },
        }),
      );
    });

    test("a stale id can't leak from a selection with no id inputs", async () => {
      const { wrapper, onlineTagStore } = mountDialog({
        book: { collection: "comics", ids: [7, 8], childCount: 2 },
      });

      wrapper.vm.sources = ["metron"];
      wrapper.vm.idInputs = ["metron:12345"];
      await wrapper.vm.$nextTick();
      await wrapper.vm.submit();

      expect(wrapper.vm.idTaggable).toBe(false);
      expect(onlineTagStore.startSession).toHaveBeenCalledWith(
        expect.objectContaining({ ids: {} }),
      );
    });
  });

  describe("pinned ids", () => {
    test("pinning a source that isn't selected selects it", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["comicvine"];
      await wrapper.vm.$nextTick();
      wrapper.vm.idInputs = ["metron:12345"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.sources).toContain("metron");
    });

    test("clicking an existing-id chip selects its source", async () => {
      const { wrapper } = mountDialog({
        identifiers: [
          {
            source: "metron",
            type: "comic",
            code: "12345",
            displayName: "Metron",
          },
        ],
      });

      wrapper.vm.sources = ["comicvine"];
      await wrapper.vm.$nextTick();
      wrapper.vm.addId(wrapper.vm.existingOptions[0].value);
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.sources).toContain("metron");
      expect(wrapper.vm.pinnedIds).toEqual({ metron: "metron:12345" });
    });

    test("a bare number pins once its source is picked", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.idInputs = ["12345"];
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.pinnedIds).toEqual({});

      wrapper.vm.sourceChoice = "metron";
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.pinnedIds).toEqual({ metron: "12345" });
    });

    test("only the first id per source is used", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.idInputs = ["metron:12345", "metron:99999"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.pinnedIds).toEqual({ metron: "metron:12345" });
      expect(wrapper.vm.duplicateIdWarning).toContain("Metron");
    });
  });

  describe("search controls with every source pinned", () => {
    test("match mode and prompts are disabled and explain why", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.sources = ["metron"];
      wrapper.vm.idInputs = ["metron:12345"];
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
      wrapper.vm.idInputs = ["metron:12345"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.searchControlsDisabled).toBe(false);
      expect(wrapper.vm.promptsModeHint).toContain("Pauses on ambiguous");
    });
  });

  describe("id inputs", () => {
    test("offers the comic's Metron / Comic Vine ids as options", () => {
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

      // GCD isn't a taggable source, so it's excluded.
      expect(wrapper.vm.existingOptions.map((o) => o.value)).toEqual([
        "metron:12345",
        "comicvine:4000-67890",
      ]);
    });

    test("excludes non-issue identifiers from the options", () => {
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
    });

    test("a bare integer with both sources requires a source pick", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.idInputs = ["12345"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.needsSourceSelect).toBe(true);
      expect(wrapper.vm.needsSourcePick).toBe(true);
      expect(wrapper.vm.actionDisabled).toBe(true);
    });

    test("a bare integer with one configured source needs no pick", async () => {
      const { wrapper } = mountDialog({
        taggingDefaults: {
          configuredSources: ["metron"],
        },
      });

      wrapper.vm.idInputs = ["12345"];
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.needsSourceSelect).toBe(false);
      expect(wrapper.vm.needsSourcePick).toBe(false);
      expect(wrapper.vm.pinnedIds).toEqual({ metron: "12345" });
      expect(wrapper.vm.actionDisabled).toBe(false);
    });

    test("only the bare-number chip triggers the source select", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.idInputs = ["https://metron.cloud/issue/12345/"];
      await wrapper.vm.$nextTick();
      // A URL self-identifies, so no manual source needed.
      expect(wrapper.vm.needsSourceSelect).toBe(false);

      wrapper.vm.idInputs = ["54321"];
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.needsSourceSelect).toBe(true);
    });

    test("a pasted pair splits into one chip per source", async () => {
      const { wrapper } = mountDialog();

      wrapper.vm.setIdInputs(["metron:12345 comicvine:4000-456"]);
      await wrapper.vm.$nextTick();

      expect(wrapper.vm.idInputs).toEqual([
        "metron:12345",
        "comicvine:4000-456",
      ]);
      expect(wrapper.vm.pinnedSources).toEqual(["metron", "comicvine"]);
    });
  });

  describe("source lists", () => {
    test("the source picker offers the configured sources by short name", () => {
      const both = mountDialog().wrapper;
      expect(both.vm.sourceChoices).toEqual([
        { title: "Auto-detect", value: "auto" },
        { title: "Metron", value: "metron" },
        { title: "Comic Vine", value: "comicvine" },
      ]);

      const one = mountDialog({
        taggingDefaults: { configuredSources: ["comicvine"] },
      }).wrapper;
      expect(one.vm.sourceChoices).toEqual([
        { title: "Auto-detect", value: "auto" },
        { title: "Comic Vine", value: "comicvine" },
      ]);
      expect(one.vm.soleConfiguredSource).toBe("comicvine");
    });

    test("the bare-id warning names the configured sources", async () => {
      const { wrapper } = mountDialog();
      wrapper.vm.idInputs = ["12345"];
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).toContain(
        "Bare ID — choose Metron or Comic Vine.",
      );
    });

    test("merge is offered only with two or more configured sources", () => {
      expect(mountDialog().wrapper.vm.multipleConfigured).toBe(true);
      const one = mountDialog({
        taggingDefaults: { configuredSources: ["metron"] },
      }).wrapper;
      expect(one.vm.multipleConfigured).toBe(false);
      expect(one.text()).not.toContain("Merge all sources");
    });

    test("the id field names each source's prefix", () => {
      const { wrapper } = mountDialog();
      expect(wrapper.vm.idInputsPlaceholder).toBe(
        "metron:ID, comicvine:ID, versedb:ID, or issue URL",
      );
      expect(wrapper.vm.idInputsHint).toBe(
        "Enter one or more issue URLs or ids (metron:ID, comicvine:ID, versedb:ID, 4000-ID). A source with an id is fetched directly; the rest are searched.",
      );
    });

    test("urls, prefixes and Comic Vine's 4000- code self-identify", () => {
      const { vm } = mountDialog().wrapper;
      expect(vm.detectSource("https://metron.cloud/issue/12345/")).toBe(
        "metron",
      );
      expect(vm.detectSource("Comicvine:4000-1")).toBe("comicvine");
      expect(
        vm.detectSource("https://comicvine.gamespot.com/x/4000-67890/"),
      ).toBe("comicvine");
      expect(vm.detectSource("4000-67890")).toBe("comicvine");
      expect(vm.detectSource("12345")).toBeNull();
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
