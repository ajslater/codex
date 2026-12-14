/*
 * Tests for the Online Tagging match-review popup.
 *
 * Comicbox scores candidates against reprint series names, so a comic filed
 * under a localized title matches a canonical series that looks nothing like
 * its filename. The popup shows those aliases so the match is explicable, and
 * a pick carries the candidate's volume id so the apply replay can narrow to
 * that volume.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import {
  afterEach,
  beforeAll,
  beforeEach,
  describe,
  expect,
  test,
  vi,
} from "vitest";

import OnlineTagPromptPopup from "@/components/online-tag/prompt-popup.vue";
import vuetify from "@/plugins/vuetify";
import { useAdminStore } from "@/stores/admin";
import { useOnlineTagStore } from "@/stores/online-tag";

// Render the dialog body inline instead of through v-dialog's overlay/teleport
// (which need browser APIs happy-dom lacks).
const VDialogStub = { name: "VDialog", template: "<div><slot /></div>" };
// Dismiss, Skip All, Pause.
const THREE_HEADER_BUTTONS = 3;
const MTIME = 1_726_999_999_000;

function candidate(overrides = {}) {
  return {
    source: "comicvine",
    issueId: 42,
    summary: {
      series: "Captain Science",
      issue: "1",
      year: 1950,
      publisher: "Youthful",
      coverUrl: "",
      altSeries: [],
      volume: null,
    },
    score: 0.91,
    metadataScore: 1,
    coverScore: 0.6,
    coverHashAttempted: true,
    url: "",
    volumeId: null,
    ...overrides,
  };
}

function mountPopup(candidates, promptFields = {}) {
  const pinia = createTestingPinia();
  const wrapper = mount(OnlineTagPromptPopup, {
    global: {
      plugins: [vuetify, pinia],
      stubs: { VDialog: VDialogStub },
    },
  });
  const store = useOnlineTagStore();
  store.pendingPrompts = [
    {
      fingerprint: "fp1",
      pk: 7,
      path: "/comics/kapitan.cbz",
      source: "comicvine",
      candidates,
      ...promptFields,
    },
  ];
  store.promptDialogOpen = true;
  return { wrapper, store };
}

const fileCover = (pk, status = "ready") => ({ pk, mtime: MTIME, status });
const titles = (wrapper) => wrapper.findAll(".v-expansion-panel-title");
const note = (wrapper) => wrapper.find(".promptTagged");

describe("OnlineTagPromptPopup", () => {
  describe("reprint series names", () => {
    test("shows the aliases that explain an off-filename match", async () => {
      const { wrapper } = mountPopup([
        candidate({
          summary: {
            ...candidate().summary,
            altSeries: ["Kapitän Wissenschaft", "Capitan Sciencia"],
          },
        }),
      ]);
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).toContain(
        "a.k.a. Kapitän Wissenschaft, Capitan Sciencia",
      );
    });

    test("omits the line when the source carries no aliases", async () => {
      const { wrapper } = mountPopup([candidate()]);
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).not.toContain("a.k.a.");
    });

    test("omits the line for a prompt cached before aliases existed", async () => {
      const summary = { ...candidate().summary };
      delete summary.altSeries;
      const { wrapper } = mountPopup([candidate({ summary })]);
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).not.toContain("a.k.a.");
    });
  });

  /*
   * One prompt stands for a whole series, so the dialog has to say what a
   * pick will actually write — a "Pick" that silently tags twelve comics is
   * not the same promise as one that tags the file it names.
   */
  describe("the comics a pick covers", () => {
    test("says how many more of the series the pick will write", async () => {
      const { wrapper, store } = mountPopup([candidate()]);
      store.pendingPrompts[0].comics = [
        { pk: 7, path: "/comics/kapitan 1.cbz" },
        { pk: 8, path: "/comics/kapitan 2.cbz" },
        { pk: 9, path: "/comics/kapitan 3.cbz" },
      ];
      await wrapper.vm.$nextTick();

      const text = wrapper.text();
      expect(text).toContain("+ 2 more of this series");
      expect(text).toContain("Applies to 3 comics");
      expect(text).toContain("kapitan 2.cbz");
    });

    test("says nothing extra for a prompt covering one comic", async () => {
      const { wrapper } = mountPopup([candidate()]);
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).not.toContain("more of this series");
      expect(wrapper.text()).not.toContain("Applies to");
    });

    test("names only the first few and counts the rest", () => {
      const { wrapper } = mountPopup([candidate()]);
      const prompt = {
        comics: [1, 2, 3, 4, 5].map((n) => ({ pk: n, path: `/c/${n}.cbz` })),
      };

      expect(wrapper.vm.coveredNames(prompt)).toBe(
        "1.cbz, 2.cbz, 3.cbz and 2 more",
      );
    });
  });

  /*
   * With several sources, a later one can tag a comic an earlier one left a
   * prompt for. It still needs review, so the prompt stays and says so.
   */
  describe("a comic another source already tagged", () => {
    test("names the source in the prompt's title", async () => {
      const { wrapper } = mountPopup([candidate()], {
        source: "metron",
        comics: [
          { pk: 7, path: "/comics/kapitan.cbz", taggedBy: ["comicvine"] },
        ],
      });
      await wrapper.vm.$nextTick();

      expect(note(wrapper).text()).toBe("Comic Vine already tagged this comic");
      expect(titles(wrapper)[0].text()).toContain("already tagged");
    });

    test("counts the tagged comics of a series prompt", async () => {
      const { wrapper } = mountPopup([candidate()], {
        source: "metron",
        comics: [
          { pk: 7, path: "/comics/kapitan 1.cbz", taggedBy: [] },
          { pk: 8, path: "/comics/kapitan 2.cbz", taggedBy: ["comicvine"] },
          { pk: 9, path: "/comics/kapitan 3.cbz", taggedBy: ["comicvine"] },
        ],
      });
      await wrapper.vm.$nextTick();

      expect(note(wrapper).text()).toBe(
        "Comic Vine already tagged 2 of these 3 comics",
      );
      const both = ["metron", "comicvine"];
      const allTagged = {
        comics: [7, 8].map((pk) => ({
          pk,
          path: `/c/${pk}.cbz`,
          taggedBy: both,
        })),
      };
      expect(wrapper.vm.taggedNote(allTagged)).toBe(
        "Metron Cloud and Comic Vine already tagged these 2 comics",
      );
    });

    test("says nothing when no other source tagged it", async () => {
      const { wrapper } = mountPopup([candidate()], {
        comics: [{ pk: 7, path: "/comics/kapitan.cbz", taggedBy: [] }],
      });
      await wrapper.vm.$nextTick();

      expect(note(wrapper).exists()).toBe(false);
    });

    test("says nothing for a prompt cached before the field existed", async () => {
      const { wrapper } = mountPopup([candidate()]);
      await wrapper.vm.$nextTick();

      expect(note(wrapper).exists()).toBe(false);
      expect(wrapper.text()).not.toContain("already tagged");
    });
  });

  describe("the empty queue", () => {
    test("says the queue is empty instead of spinning forever", async () => {
      const { wrapper, store } = mountPopup([candidate()]);
      store.pendingPrompts = [];
      await wrapper.vm.$nextTick();

      expect(wrapper.text()).toContain("No matches need review.");
      expect(wrapper.findAll(".v-progress-circular")).toHaveLength(0);
    });
  });

  /*
   * The file's own cover sits in each prompt's panel title, beside its
   * name, so the admin can compare the art with the candidates'. It is not
   * a candidate, so it must never shift a Pick index, and a click on it
   * opens the enlarge rather than toggling the panel.
   */
  describe("the file's own cover", () => {
    let fetchMock;

    beforeAll(() => {
      // Clicking the cover opens its VMenu, whose location strategy reads
      // the bare global; happy-dom has no visual viewport. Same shim as
      // candidate-row.test.js.
      globalThis.visualViewport ??= {
        width: 1024,
        height: 768,
        offsetLeft: 0,
        offsetTop: 0,
        scale: 1,
        addEventListener() {},
        removeEventListener() {},
      };
    });

    beforeEach(() => {
      fetchMock = vi.fn(() => Promise.resolve(new Response(null)));
      vi.stubGlobal("fetch", fetchMock);
    });

    afterEach(() => {
      vi.unstubAllGlobals();
    });

    test("sits in the panel title, before the filename", async () => {
      const { wrapper } = mountPopup([candidate(), candidate()], {
        fileCover: fileCover(7),
      });
      await wrapper.vm.$nextTick();

      const header = titles(wrapper)[0].find(".promptHeader");
      const img = header.find("img");
      expect(img.attributes("src")).toBe(`/api/v4/covers/comic/7?ts=${MTIME}`);
      expect(header.element.firstElementChild).toBe(img.element);
      expect(header.find(".promptPath").text()).toBe("kapitan.cbz");
      // No separate row in the panel body: the candidates come first.
      const body = wrapper.find(".v-expansion-panel-text");
      expect(body.find('img[src^="/api/v4/covers/comic/"]').exists()).toBe(
        false,
      );
    });

    test("is absent when the backend predates it", async () => {
      const { wrapper } = mountPopup([candidate()]);
      await wrapper.vm.$nextTick();

      expect(wrapper.find(".candidateRow").exists()).toBe(true);
      expect(
        wrapper.findComponent({ name: "OnlineTagFileCoverThumb" }).exists(),
      ).toBe(false);
    });

    test("shows a gone comic's placeholder rather than hiding", async () => {
      const { wrapper } = mountPopup([candidate()], { fileCover: null });
      await wrapper.vm.$nextTick();

      expect(
        titles(wrapper)[0].find(".fileCoverPlaceholder").attributes("title"),
      ).toBe("This file is no longer in the library");
    });

    test("the first Pick still picks candidate 0", async () => {
      const { wrapper, store } = mountPopup(
        [candidate({ volumeId: 11 }), candidate({ volumeId: 22 })],
        { fileCover: fileCover(7) },
      );
      await wrapper.vm.$nextTick();

      const picks = wrapper
        .findAll("button")
        .filter((button) => button.text() === "Pick");
      expect(picks).toHaveLength(2);
      await picks[0].trigger("click");

      expect(store.resolvePrompt).toHaveBeenCalledWith("fp1", "choose", 0, 11);
    });

    test("a click on the cover does not toggle its panel", async () => {
      const { wrapper } = mountPopup([candidate()], {
        fileCover: fileCover(7),
      });
      await wrapper.vm.$nextTick();
      expect(wrapper.vm.openPanel).toBe(0);

      const img = titles(wrapper)[0].find("img");
      // Open and close the enlarge, then click inside Vuetify's 50 ms
      // reopen lock: the one click its activator lets bubble.
      await img.trigger("click");
      await img.trigger("click");
      await img.trigger("click");
      expect(wrapper.vm.openPanel).toBe(0);

      // The rest of the title still toggles.
      await titles(wrapper)[0].find(".promptPath").trigger("click");
      expect(wrapper.vm.openPanel).not.toBe(0);
    });

    test("every prompt's title shows its cover, open or not", async () => {
      /*
       * Titles always render, so each pending cover probes when the
       * dialog opens, not when its panel does.
       */
      const { wrapper, store } = mountPopup([candidate()], {
        fileCover: fileCover(7, "pending"),
      });
      wrapper.vm.openPanel = null;
      store.pendingPrompts.push({
        fingerprint: "fp2",
        pk: 8,
        path: "/comics/other.cbz",
        source: "metron",
        candidates: [candidate()],
        fileCover: fileCover(8),
      });
      await flushPromises();

      expect(wrapper.find(".candidateRow").exists()).toBe(false);
      expect(titles(wrapper)[1].find("img").attributes("src")).toBe(
        `/api/v4/covers/comic/8?ts=${MTIME}`,
      );
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(fetchMock.mock.calls[0][0]).toBe(
        `/api/v4/covers/comic/7?ts=${MTIME}`,
      );
    });
  });

  describe("pick", () => {
    test("passes the chosen candidate's volume id", () => {
      const { wrapper, store } = mountPopup([
        candidate(),
        candidate({ volumeId: 9876 }),
      ]);

      wrapper.vm.pick(store.pendingPrompts[0], 1);

      expect(store.resolvePrompt).toHaveBeenCalledWith(
        "fp1",
        "choose",
        1,
        9876,
      );
    });

    test("keeps server order when the first candidate scores lower", async () => {
      /*
       * comicbox 5.6.2 puts a clear Metron cover match first under Ask,
       * out of score order. The popup must not re-sort, and Pick on the
       * first row must send index 0.
       */
      const { wrapper, store } = mountPopup(
        [
          candidate({ issueId: 1, score: 0.4, volumeId: 11 }),
          candidate({ issueId: 2, score: 0.9, volumeId: 22 }),
        ],
        { source: "metron" },
      );
      await wrapper.vm.$nextTick();

      const scores = wrapper
        .findAll(".candidateActions .v-chip")
        .map((chip) => chip.text());
      expect(scores).toEqual(["40%", "90%"]);

      const firstPick = wrapper
        .findAll("button")
        .find((button) => button.text() === "Pick");
      await firstPick.trigger("click");

      expect(store.resolvePrompt).toHaveBeenCalledWith("fp1", "choose", 0, 11);
    });

    test("passes null when the source exposes no volume id", () => {
      const { wrapper, store } = mountPopup([candidate()]);

      wrapper.vm.pick(store.pendingPrompts[0], 0);

      expect(store.resolvePrompt).toHaveBeenCalledWith(
        "fp1",
        "choose",
        0,
        null,
      );
    });
  });
});

/*
 * None of the candidates is right: the admin enters the issue's id or URL
 * for the source that asked. An id names one issue, so on a series prompt
 * it tags the comic shown and the rest is asked again. Its row sits with
 * the comic's title, apart from what speaks for the whole series.
 */
const SERIES = Object.freeze([
  { pk: 7, path: "/comics/kapitan.cbz" },
  { pk: 8, path: "/comics/kapitan 2.cbz" },
]);
const idField = (wrapper) =>
  wrapper
    .findAllComponents({ name: "VTextField" })
    .find((f) => f.classes("promptIdField"));
const idInput = (wrapper) => wrapper.find(".promptIdField input");
const tagButton = (wrapper) => wrapper.find(".promptIdRow button");
const buttonTexts = (wrapper, selector) =>
  wrapper.findAll(`${selector} button`).map((button) => button.text());
// Whether ``first`` comes before ``second`` in the document.
const isBefore = (first, second) =>
  Boolean(
    first.element.compareDocumentPosition(second.element) &
    Node.DOCUMENT_POSITION_FOLLOWING,
  );

async function mountWithKeys(configuredSources, promptFields = {}) {
  const mounted = mountPopup([candidate()], promptFields);
  useAdminStore().taggingDefaults = { configuredSources };
  await mounted.wrapper.vm.$nextTick();
  return mounted;
}

async function type(wrapper, text) {
  const input = idInput(wrapper);
  input.element.value = text;
  await input.trigger("input");
}

describe("OnlineTagPromptPopup tag by ID", () => {
  test("loads which sources have keys when the dialog opens", async () => {
    const { wrapper } = mountPopup([candidate()]);
    await wrapper.vm.$nextTick();

    expect(useAdminStore().loadTaggingDefaults).toHaveBeenCalled();
  });

  test("one field, named for the source that asked, beside its button", async () => {
    const { wrapper } = await mountWithKeys(["metron", "comicvine"]);

    expect(wrapper.findAll("input")).toHaveLength(1);
    expect(wrapper.findAll(".promptIdRow input")).toHaveLength(1);
    expect(idField(wrapper).props("label")).toBe("Comic Vine ID or URL");
    expect(buttonTexts(wrapper, ".promptIdRow")).toEqual(["Tag by ID"]);
    expect(buttonTexts(wrapper, ".promptActions")).toEqual(["Skip"]);
    // No title or hint over it.
    expect(wrapper.text()).not.toContain("None of these?");
    expect(wrapper.text()).not.toContain("beside its source");
  });

  test("has no field and no button when the asking source has no key", async () => {
    const { wrapper } = await mountWithKeys(["metron"]);

    expect(idInput(wrapper).exists()).toBe(false);
    expect(wrapper.find(".promptIdRow").exists()).toBe(false);
    expect(buttonTexts(wrapper, ".promptActions")).toEqual(["Skip"]);
  });

  test("the button waits for an id", async () => {
    const { wrapper } = await mountWithKeys(["comicvine"]);

    expect(tagButton(wrapper).attributes("disabled")).toBeDefined();

    await type(wrapper, "123");
    expect(tagButton(wrapper).attributes("disabled")).toBeUndefined();
  });

  test("a bare number is the asking source's", async () => {
    const { wrapper, store } = await mountWithKeys(["metron", "comicvine"]);

    await type(wrapper, "123");
    await tagButton(wrapper).trigger("click");

    expect(store.resolvePromptByIds).toHaveBeenCalledWith("fp1", {
      comicvine: "123",
    });
  });

  test("another source's url renames the field and is sent as that source's", async () => {
    const { wrapper, store } = await mountWithKeys(["metron", "comicvine"]);
    const url = "https://metron.cloud/issue/456/";

    await type(wrapper, url);

    expect(idField(wrapper).props("label")).toBe("Metron Cloud ID or URL");
    await tagButton(wrapper).trigger("click");
    expect(store.resolvePromptByIds).toHaveBeenCalledWith("fp1", {
      metron: url,
    });
  });

  test("Enter sends it too", async () => {
    const { wrapper, store } = await mountWithKeys(["comicvine"]);

    await type(wrapper, "123");
    await idInput(wrapper).trigger("keydown", { key: "Enter" });

    expect(store.resolvePromptByIds).toHaveBeenCalledWith("fp1", {
      comicvine: "123",
    });
  });

  test("an id that is nobody's keeps the button off and says why", async () => {
    const { wrapper, store } = await mountWithKeys(["comicvine"]);

    await type(wrapper, "not an id");
    expect(wrapper.text()).not.toContain("Not a Comic Vine issue ID");
    await idInput(wrapper).trigger("change");

    expect(wrapper.text()).toContain("Not a Comic Vine issue ID or URL.");
    expect(tagButton(wrapper).attributes("disabled")).toBeDefined();
    await idInput(wrapper).trigger("keydown", { key: "Enter" });
    expect(store.resolvePromptByIds).not.toHaveBeenCalled();
  });

  test("an id for a source with no key keeps the field's name and says so", async () => {
    const { wrapper } = await mountWithKeys(["comicvine"]);

    await type(wrapper, "https://versedb.com/issue/77");
    await idInput(wrapper).trigger("change");

    expect(idField(wrapper).props("label")).toBe("Comic Vine ID or URL");
    expect(wrapper.text()).toContain(
      "That is a VerseDB ID. VerseDB has no API key.",
    );
    expect(tagButton(wrapper).attributes("disabled")).toBeDefined();
  });

  test("a refusal shows under the field and keeps the prompt and the text", async () => {
    const { wrapper, store } = await mountWithKeys(["comicvine"]);
    const refused = Object.assign(new Error("Bad Request"), {
      envelopeError: { detail: "No comicvine credentials configured." },
    });
    store.resolvePromptByIds.mockRejectedValueOnce(refused);

    await type(wrapper, "123");
    await tagButton(wrapper).trigger("click");
    await flushPromises();

    expect(idField(wrapper).props("errorMessages")).toEqual(
      "No comicvine credentials configured.",
    );
    expect(wrapper.text()).toContain("No comicvine credentials configured.");
    expect(idInput(wrapper).element.value).toBe("123");
    expect(store.pendingPrompts).toHaveLength(1);

    // Editing the id clears the stale reason.
    await type(wrapper, "1234");
    expect(wrapper.text()).not.toContain("No comicvine credentials");
  });

  test("on a series prompt the button says it tags this comic", async () => {
    const { wrapper } = await mountWithKeys(["comicvine"], {
      comics: [...SERIES],
    });

    expect(tagButton(wrapper).text()).toBe("Tag this comic by ID");
    expect(wrapper.text()).not.toContain("asked again");
  });

  test("on a series prompt the id is the comic's, apart from the series' count", async () => {
    const { wrapper } = await mountWithKeys(["comicvine"], {
      comics: [...SERIES],
    });
    const idRow = wrapper.find(".promptIdRow");
    const matches = wrapper.find(".promptMatches");

    // The count of comics speaks for Pick and Skip, which sit with it.
    expect(matches.text()).toContain("Applies to 2 comics");
    expect(matches.find(".promptActions").text()).toBe("Skip");
    // The id row says nothing of them and comes first, under the title.
    expect(idRow.text()).not.toContain("comics");
    expect(matches.find("input").exists()).toBe(false);
    expect(isBefore(wrapper.find(".promptPath"), idRow)).toBe(true);
    expect(isBefore(idRow, matches)).toBe(true);
  });
});

export default {};

describe("OnlineTagPromptPopup header", () => {
  test("the title yields and the buttons never shrink", () => {
    // Vuetify's .v-card-title is nowrap + overflow:hidden, so as a flex
    // container it clipped the tail of its last child — the Pause
    // button, in the report (#854).
    const { wrapper } = mountPopup([candidate()]);

    const title = wrapper.find(".v-card-title span");
    expect(title.classes()).toContain("text-truncate");
    expect(title.classes()).toContain("flex-grow-1");
    const actions = wrapper.find(".v-card-title .flex-shrink-0");
    expect(actions.exists()).toBe(true);
    expect(actions.findAll("button")).toHaveLength(THREE_HEADER_BUTTONS);
  });
});
