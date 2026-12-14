/*
 * VerseDB, the third online tagging source, across the UI.
 *
 * Behavior locked in here:
 *   - The Tagging tab shows a VerseDB card: its token link, its free-tier
 *     budget and terms. Saving its first key enables it last in priority,
 *     and three enabled sources can merge.
 *   - The launcher reads `versedb:ID` and versedb.com urls as VerseDB, asks
 *     which source a bare id is among all three, warns on VerseDB's hourly
 *     and daily caps, and says which sources ignore effort.
 *   - The review dialog credits VerseDB through each candidate's own
 *     "VerseDB" link to its versedb.com page; there is no separate line.
 *   - The status strip labels the source and shows its hourly budget.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import TaggingStatusTable from "@/components/admin/tabs/tagging-status-table.vue";
import TaggingTab from "@/components/admin/tabs/tagging-tab.vue";
import ConfirmDialog from "@/components/confirm-dialog.vue";
import { BY_ID } from "@/components/online-tag/issue-ids";
import OnlineTagLauncherDialog from "@/components/online-tag/launcher-dialog.vue";
import OnlineTagPromptPopup from "@/components/online-tag/prompt-popup.vue";
import { NUMBER_FORMAT } from "@/datetime";
import vuetify from "@/plugins/vuetify";
import { useAdminStore } from "@/stores/admin";
import { useOnlineTagStore } from "@/stores/online-tag";

const ALL = Object.freeze(["metron", "comicvine", "versedb"]);
const VDialogStub = { name: "VDialog", template: "<div><slot /></div>" };
const fmt = (n) => NUMBER_FORMAT.format(n);

function mountTab(overrides = {}) {
  const taggingDefaults = {
    defaultFormats: ["COMIC_INFO"],
    deleteOriginal: false,
    defaultMatchMode: "auto",
    defaultPromptsMode: "ask",
    defaultSources: [],
    configuredSources: [],
    comicvineUrl: "",
    ...overrides,
  };
  const pinia = createTestingPinia({
    initialState: { admin: { taggingDefaults } },
  });
  return mount(TaggingTab, {
    global: {
      plugins: [pinia, vuetify],
      stubs: {
        TagWriteErrorsPanel: true,
        TaggingStatusTable: true,
        ValidationChip: true,
        ConfirmDialog: true,
      },
    },
  });
}

const panelFor = (wrapper) =>
  wrapper
    .findAll(".sourcePanel")
    .find((panel) => panel.find(".adminCardTitle").text() === "VerseDB");

describe("Tagging tab — VerseDB card", () => {
  test("shows its token link, budget and terms", () => {
    const panel = panelFor(mountTab());
    expect(panel).toBeTruthy();
    const link = panel.find(".adminHint a");
    expect(link.attributes("href")).toBe(
      "https://versedb.com/my/apps/custom/create",
    );
    const notes = panel.find(".sourceNotes").text();
    expect(notes).toContain(
      `Free tier: ${fmt(300)} requests an hour and ${fmt(4000)} a day, about 3 per comic.`,
    );
    expect(notes).toContain("Non-commercial use only.");
    // The budget line already says "Free tier"; the terms do not repeat it.
    expect(notes.match(/Free/gv)).toHaveLength(1);
    // Who wins a merge is the priority order's to say, not VerseDB's card.
    expect(notes).not.toContain("Metron and Comic Vine win");
    expect(notes).not.toContain("fill gaps");
    // No mirror exists, so no custom url field.
    expect(panel.text()).not.toContain("Custom URL");
  });

  test("its first key enables it last in priority", async () => {
    const wrapper = mountTab({
      configuredSources: ["metron", "comicvine"],
      defaultSources: ["comicvine", "metron"],
    });
    const vm = wrapper.vm;
    const store = useAdminStore();
    store.updateTaggingDefaults.mockImplementation(() => {
      store.taggingDefaults = {
        ...store.taggingDefaults,
        configuredSources: ALL,
      };
      return true;
    });

    vm.keys.versedb = "token";
    await vm.saveCredentials("versedb");
    await vm.$nextTick();

    expect(store.updateTaggingDefaults).toHaveBeenCalledWith({
      versedbKey: "token",
    });
    expect(vm.draft.defaultSources).toEqual(["comicvine", "metron", "versedb"]);
    expect(vm.sourceRowStyle("versedb")).toEqual({ order: 2 });
    expect(vm.canMerge).toBe(true);
  });

  test("its clear dialog removes the key alone", async () => {
    const wrapper = mountTab({ configuredSources: ["versedb"] });
    const store = useAdminStore();
    wrapper.vm.clearCredentials("versedb");
    expect(store.updateTaggingDefaults).toHaveBeenCalledWith({
      versedbKey: "",
    });

    await panelFor(wrapper).find(".v-expansion-panel-title").trigger("click");
    await new Promise((resolve) => setTimeout(resolve, 0));
    const dialog = wrapper
      .findAllComponents(ConfirmDialog)
      .find((d) => d.props("titleText") === "Clear VerseDB API Key");
    expect(dialog.props("text")).toBe("Remove the saved VerseDB API key?");
  });

  test("the effort hint says Metron and VerseDB ignore it", () => {
    expect(mountTab().text()).toContain("Metron and VerseDB ignore this.");
  });
});

function mountLauncher({ configured = ALL, childCount = 1, collection } = {}) {
  const pinia = createTestingPinia();
  const book = collection
    ? { collection, pk: 3, ids: [3], childCount }
    : { collection: "comics", pk: 7, ids: [7], childCount };
  const wrapper = mount(OnlineTagLauncherDialog, {
    props: { book, identifiers: [] },
    global: {
      plugins: [vuetify, pinia],
      stubs: { VDialog: VDialogStub, RouterLink: true },
    },
  });
  useAdminStore().taggingDefaults = { configuredSources: [...configured] };
  return wrapper;
}

describe("Launcher — VerseDB", () => {
  test("VerseDB has its own row, and a bare number in it pins VerseDB", async () => {
    const wrapper = mountLauncher();
    wrapper.vm.sources = ["versedb"];
    wrapper.vm.modes = { versedb: BY_ID };
    await wrapper.vm.$nextTick();
    const field = wrapper.find('input[aria-label="VerseDB issue ID or URL"]');
    expect(field.exists()).toBe(true);

    field.element.value = "1215061";
    await field.trigger("input");

    expect(wrapper.vm.pinnedIds).toEqual({ versedb: "1215061" });
  });

  test("a VerseDB url pasted in another row moves to VerseDB's", async () => {
    const wrapper = mountLauncher();
    wrapper.vm.sources = ["metron"];
    wrapper.vm.modes = { metron: BY_ID };
    await wrapper.vm.$nextTick();
    const metron = wrapper.find(
      'input[aria-label="Metron Cloud issue ID or URL"]',
    );

    await metron.trigger("paste");
    metron.element.value = "https://versedb.com/issue/1215061/slug";
    await metron.trigger("input");

    expect(wrapper.vm.pinnedIds).toEqual({
      versedb: "https://versedb.com/issue/1215061/slug",
    });
    expect(wrapper.vm.sources).toEqual(["metron", "versedb"]);
  });

  test("one, two and three configured sources", () => {
    const one = mountLauncher({ configured: ["versedb"] }).vm;
    expect(one.configuredSources).toEqual(["versedb"]);
    expect(one.multipleConfigured).toBe(false);

    const two = mountLauncher({ configured: ["metron", "versedb"] }).vm;
    expect(two.multipleConfigured).toBe(true);
    expect(two.sourceItems.find((i) => i.value === "comicvine").disabled).toBe(
      true,
    );

    const three = mountLauncher().vm;
    expect(three.sourceItems.every((item) => !item.disabled)).toBe(true);
  });

  test("the rate warning uses VerseDB's hourly cap", async () => {
    const wrapper = mountLauncher({ collection: "series", childCount: 200 });
    wrapper.vm.sources = ["versedb"];
    await wrapper.vm.$nextTick();
    // 200 comics x 3 requests = 600, over 300 an hour, under 4000 a day.
    expect(wrapper.vm.rateLimitWarning).toBe(
      "Will be rate-limited by: VerseDB (300/hr limit)",
    );
  });

  test("the rate warning uses VerseDB's daily cap", async () => {
    const wrapper = mountLauncher({ collection: "series", childCount: 2000 });
    wrapper.vm.sources = ["versedb"];
    await wrapper.vm.$nextTick();
    expect(wrapper.vm.rateLimitWarning).toBe(
      "Will be rate-limited by: VerseDB (4000/day limit)",
    );
  });

  test("the effort hint names the active sources that ignore effort", async () => {
    const wrapper = mountLauncher();
    wrapper.vm.sources = [...ALL];
    await wrapper.vm.$nextTick();
    expect(wrapper.vm.effortHint).toContain("Comic Vine requests/comic.");
    expect(wrapper.vm.effortHint).toContain("Metron and VerseDB ignore it.");

    wrapper.vm.sources = ["versedb"];
    await wrapper.vm.$nextTick();
    expect(wrapper.vm.effortHint).toContain("VerseDB ignores it.");
    expect(wrapper.vm.effortHint).not.toContain("requests/comic");
  });
});

const VERSEDB_ISSUE_URL = "https://versedb.com/issue/1215061/s-1";

function mountPopup(source, url = "") {
  const pinia = createTestingPinia();
  const wrapper = mount(OnlineTagPromptPopup, {
    global: { plugins: [vuetify, pinia], stubs: { VDialog: VDialogStub } },
  });
  const store = useOnlineTagStore();
  store.pendingPrompts = [
    {
      fingerprint: "fp1",
      pk: 7,
      path: "/comics/a.cbz",
      source,
      candidates: [
        {
          source,
          issueId: 1_215_061,
          summary: { series: "S", issue: "1", year: 2020, coverUrl: "" },
          score: 0.9,
          url,
        },
      ],
    },
  ];
  store.promptDialogOpen = true;
  return wrapper;
}

describe("Review dialog — VerseDB credit", () => {
  test("a VerseDB candidate links to its VerseDB page", async () => {
    const wrapper = mountPopup("versedb", VERSEDB_ISSUE_URL);
    await wrapper.vm.$nextTick();
    await wrapper.find(".v-expansion-panel-title").trigger("click");
    await new Promise((resolve) => setTimeout(resolve, 0));
    const link = wrapper.find(".candidateSourceLink");
    expect(link.text()).toBe("VerseDB");
    expect(link.attributes("href")).toBe(VERSEDB_ISSUE_URL);
    // The row's link is the credit: no separate "Data from VerseDB" line.
    expect(wrapper.text()).not.toContain("Data from VerseDB");
  });
});

describe("Status strip — VerseDB", () => {
  test("labels the source and shows its hourly budget", () => {
    const pinia = createTestingPinia({
      initialState: {
        onlineTag: {
          snapshot: {
            sessionId: "sid",
            active: true,
            batch: {
              total: 1,
              completed: 0,
              matched: 0,
              needsReview: 0,
              noMatch: 0,
              error: 0,
              queued: 1,
              sources: ["versedb"],
              matchMode: "auto",
              mergeAllSources: false,
              etaEpoch: null,
            },
            sources: [
              {
                source: "versedb",
                ratePerMinute: 5,
                rateLimited: false,
                retryAtEpoch: null,
                budgetWindow: "hour",
                sustainedLimit: 300,
                sustainedRemaining: 287,
              },
            ],
            comics: [],
            comicCount: 1,
            shownCount: 0,
          },
          pendingPrompts: [],
          promptDialogOpen: false,
          locallyResolved: {},
        },
      },
    });
    const wrapper = mount(TaggingStatusTable, {
      global: {
        plugins: [pinia, vuetify],
        stubs: { ConfirmDialog: true },
      },
    });
    const text = wrapper.text();
    expect(text).toContain("VerseDB");
    expect(text).toContain(`${fmt(287)}/${fmt(300)} hour`);
  });
});
