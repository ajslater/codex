/*
 * One match candidate's row in the online-tagging review dialog.
 *
 * Reported in #854: two candidates read "Fight Club 3 #1 (2019)" at 92%
 * and 84% with nothing else on screen, so the choice was blind. The row
 * now carries the cover, a link to the source's page, and what the
 * blended score is made of.
 *
 * The thumbnail contract matters as much as the display: the src is the
 * raw cover url, loaded straight from the CDN under codex's img-src
 * allowance. No proxy route, no encoding, and no crossorigin attribute —
 * that would switch the load to CORS mode, which neither CDN supports.
 *
 * The hover-to-enlarge affordance appears only when the source offers a
 * larger tier. Metron sets coverUrlFull equal to coverUrl on purpose, so
 * the gate is truthiness, not difference.
 */
import { mount } from "@vue/test-utils";
import { beforeAll, describe, expect, test } from "vitest";

import CandidateRow from "@/components/online-tag/candidate-row.vue";
import vuetify from "@/plugins/vuetify";

const COVER_URL =
  "https://comicvine.gamespot.com/a/uploads/scale_avatar/12/1234/5678-9.jpg";
const COVER_URL_FULL =
  "https://comicvine.gamespot.com/a/uploads/original/12/1234/5678-9.jpg";

beforeAll(() => {
  // VOverlay's location strategy reads the bare global; happy-dom has
  // no visual viewport. Same shim as filter-by-select.test.js.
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

function candidate(overrides = {}) {
  const { summary, ...rest } = overrides;
  return {
    source: "comicvine",
    issueId: 42,
    summary: {
      series: "Fight Club 3",
      issue: "1",
      year: 2019,
      publisher: "Dark Pony",
      coverUrl: COVER_URL,
      altSeries: [],
      volume: null,
      ...summary,
    },
    score: 0.92,
    metadataScore: 1,
    coverScore: 0.6,
    coverHashAttempted: true,
    url: "https://comicvine.gamespot.com/issue/4000-1/",
    volumeId: null,
    ...rest,
  };
}

function mountRow(overrides = {}) {
  return mount(CandidateRow, {
    attachTo: document.body,
    props: { candidate: candidate(overrides) },
    global: { plugins: [vuetify] },
  });
}

describe("CandidateRow cover", () => {
  test("loads the raw cover url straight from the CDN", () => {
    const img = mountRow().find("img");

    expect(img.exists()).toBe(true);
    expect(img.attributes("src")).toBe(COVER_URL);
    // No proxy route and no encoding: the policy is the enforcement.
    expect(img.attributes("src")).not.toContain("/api/");
    expect(img.attributes("src")).not.toContain("%3A");
  });

  test("sets the attributes the direct load needs", () => {
    const img = mountRow().find("img");

    expect(img.attributes("loading")).toBe("lazy");
    expect(img.attributes("referrerpolicy")).toBe("no-referrer");
    // crossorigin would switch to CORS mode and fail every thumbnail.
    expect(img.attributes("crossorigin")).toBeUndefined();
  });

  test("renders a placeholder instead when there is no cover", () => {
    const wrapper = mountRow({ summary: { coverUrl: "" } });

    expect(wrapper.find("img").exists()).toBe(false);
    expect(wrapper.find(".candidateCoverPlaceholder").exists()).toBe(true);
  });

  test("falls back to the placeholder when the image fails", async () => {
    const wrapper = mountRow();

    await wrapper.find("img").trigger("error");

    expect(wrapper.find("img").exists()).toBe(false);
    expect(wrapper.find(".candidateCoverPlaceholder").exists()).toBe(true);
  });

  test("the thumbnail is sized by props, not by a scoped class", () => {
    // CoverPopup's popup branch is a VMenu fragment, which a parent's
    // scoped class cannot reach.
    const img = mountRow({ summary: { coverUrlFull: COVER_URL_FULL } }).find(
      "img",
    );

    expect(img.attributes("style")).toContain("width: 48px");
    expect(img.attributes("style")).toContain("height: 72px");
  });
});

describe("CandidateRow hover affordance", () => {
  test("a larger tier makes the cover openable", () => {
    const wrapper = mountRow({ summary: { coverUrlFull: COVER_URL_FULL } });
    const img = wrapper.find("img");

    expect(img.attributes("role")).toBe("button");
    expect(img.attributes("tabindex")).toBe("0");
    expect(img.attributes("aria-label")).toBe("Show full-size cover");
    // The thumbnail is still the thumbnail; only the popup is larger.
    expect(img.attributes("src")).toBe(COVER_URL);
  });

  test("without a larger tier there is no affordance", () => {
    // A prompt cached before the field existed looks exactly like this.
    const wrapper = mountRow();

    expect(wrapper.find('[role="button"]').exists()).toBe(false);
    expect(wrapper.findComponent({ name: "VMenu" }).exists()).toBe(false);
  });

  test("the popup never falls back to the thumbnail url", async () => {
    const wrapper = mountRow({ summary: { coverUrlFull: COVER_URL_FULL } });

    await wrapper.find("img").trigger("click");

    const full = document.querySelector(".v-overlay__content img");
    expect(full.getAttribute("src")).toBe(COVER_URL_FULL);
    wrapper.unmount();
  });
});

describe("CandidateRow score detail", () => {
  test("names both components when the cover was compared", () => {
    const wrapper = mountRow();

    // The reporter's 92 vs 84: the cover comparison is the whole
    // difference, and the row now says so.
    expect(wrapper.find(".candidateScoreDetail").text()).toBe(
      "Match 100% · Cover 60%",
    );
    expect(wrapper.find(".candidateScoreDetail").attributes("title")).toContain(
      "80% metadata",
    );
  });

  test("names what a second look compared, in the row and its tooltip", () => {
    /*
     * comicbox 5.10 can score a cover on page 2, half a wraparound or a
     * variant cover. The row shows the first page and the main cover, so
     * it has to say the score came from elsewhere. Touch has no tooltip,
     * so the row text carries it too.
     */
    const wrapper = mountRow({ coverAlternate: "page 2 vs variant cover" });

    const detail = wrapper.find(".candidateScoreDetail");
    expect(detail.text()).toBe(
      "Match 100% · Cover 60% (page 2 vs variant cover)",
    );
    expect(detail.attributes("title")).toContain("80% metadata");
    expect(detail.attributes("title")).toContain(
      "second look (page 2 vs variant cover)",
    );
  });

  test.each([null, ""])(
    "a first-look cover score (coverAlternate %j) reads as before",
    (coverAlternate) => {
      const wrapper = mountRow({ coverAlternate });

      const detail = wrapper.find(".candidateScoreDetail");
      expect(detail.text()).toBe("Match 100% · Cover 60%");
      expect(detail.attributes("title")).not.toContain("second look");
    },
  );

  test("an alternate without a cover score adds nothing", () => {
    // comicbox sets them together; a stray label must not invent a score.
    const wrapper = mountRow({ coverScore: null, coverAlternate: "page 2" });

    const detail = wrapper.find(".candidateScoreDetail");
    expect(detail.text()).toBe("Score excludes cover");
    expect(detail.attributes("title")).not.toContain("second look");
  });

  test("says the score excludes the cover, without repeating the headline", () => {
    /*
     * A candidate Metron's cover search returned can still carry no cover
     * score, so the row says what the score is, not that no cover was
     * compared.
     */
    const wrapper = mountRow({ coverScore: null, coverHashAttempted: false });

    const detail = wrapper.find(".candidateScoreDetail");
    expect(detail.text()).toBe("Score excludes cover");
    expect(detail.attributes("title")).toContain("metadata only");
    expect(detail.attributes("title")).not.toContain("wasn't compared");
  });

  test("shows no detail line for a prompt cached before the fields existed", () => {
    const stale = candidate();
    delete stale.metadataScore;
    delete stale.coverScore;
    delete stale.coverHashAttempted;

    const wrapper = mount(CandidateRow, {
      props: { candidate: stale },
      global: { plugins: [vuetify] },
    });

    expect(wrapper.find(".candidateScoreDetail").exists()).toBe(false);
    // The headline percentage still renders.
    expect(wrapper.text()).toContain("92%");
  });
});

describe("CandidateRow details", () => {
  test("links to the source's own page, labelled by source", () => {
    const link = mountRow().find(".candidateSourceLink");

    expect(link.attributes("href")).toBe(
      "https://comicvine.gamespot.com/issue/4000-1/",
    );
    expect(link.attributes("target")).toBe("_blank");
    expect(link.attributes("rel")).toContain("noopener");
    expect(link.text()).toContain("Comic Vine");
  });

  test("omits the link when the candidate carries no url", () => {
    const wrapper = mountRow({ url: "" });

    expect(wrapper.find(".candidateSourceLink").exists()).toBe(false);
  });

  test("shows the volume ordinal when the source supplies one", () => {
    expect(mountRow({ summary: { volume: 2 } }).text()).toContain("Vol. 2");
    expect(mountRow().find(".candidateVolume").exists()).toBe(false);
  });

  /*
   * On phones the score and Pick wrap below the text as one unit, so the
   * text gets the row's width. happy-dom applies no media queries; this
   * pins the grouping the phone styles rely on.
   */
  test("groups the score and Pick apart from the text", () => {
    const wrapper = mountRow();
    const actions = wrapper.find(".candidateRow > .candidateActions");

    expect(actions.exists()).toBe(true);
    expect(actions.find(".v-chip").text()).toBe("92%");
    expect(actions.find("button").text()).toBe("Pick");
    expect(wrapper.find(".candidateInfo .candidateActions").exists()).toBe(
      false,
    );
  });

  test("emits pick", async () => {
    const wrapper = mountRow();

    await wrapper.find("button").trigger("click");

    expect(wrapper.emitted("pick")).toHaveLength(1);
  });
});

/*
 * Near-identical covers with identical titles are common: a reprint
 * volume, a foreign or a collected edition. Two subdued lines under the
 * title carry what tells them apart.
 */
describe("CandidateRow series and issue detail", () => {
  const DETAIL = {
    seriesPublisher: "DX Comics",
    seriesType: "Ongoing Series",
    seriesStartYear: 2016,
    seriesIssueCount: 85,
    issueTitle: "I Am Gravelton, Part One",
    issueSummary: "A new hero arrives.",
  };

  test("joins what the source knows about the series", () => {
    const line = mountRow({ summary: DETAIL }).find(".candidateSeriesDetail");

    expect(line.text()).toBe(
      "DX Comics · Ongoing Series · Series began 2016 · 85 issues",
    );
  });

  test("a one-issue series says issue, not issues", () => {
    const line = mountRow({ summary: { seriesIssueCount: 1 } }).find(
      ".candidateSeriesDetail",
    );

    expect(line.text()).toBe("Dark Pony · 1 issue");
  });

  test("the series publisher wins over the scored one", () => {
    const line = mountRow({ summary: { seriesPublisher: "Panini" } }).find(
      ".candidateSeriesDetail",
    );

    expect(line.text()).toBe("Panini");
  });

  test("the publisher has left the title line", () => {
    const wrapper = mountRow();

    expect(wrapper.find(".candidatePublisher").exists()).toBe(false);
    expect(wrapper.find(".candidateSeriesDetail").text()).toBe("Dark Pony");
  });

  test("quotes the issue title before its deck, the whole as a tooltip", () => {
    const line = mountRow({ summary: DETAIL }).find(".candidateIssueDetail");
    const text = "“I Am Gravelton, Part One” — A new hero arrives.";

    expect(line.text()).toBe(text);
    expect(line.attributes("title")).toBe(text);
  });

  test.each([
    [{ issueTitle: "Title" }, "“Title”"],
    [{ issueSummary: "Deck" }, "Deck"],
  ])("shows either half of the issue line alone", (summary, expected) => {
    const line = mountRow({ summary }).find(".candidateIssueDetail");

    expect(line.text()).toBe(expected);
  });

  test("a prompt cached before comicbox carried these shows neither line", () => {
    const wrapper = mountRow({ summary: { publisher: null } });

    expect(wrapper.find(".candidateSeriesDetail").exists()).toBe(false);
    expect(wrapper.find(".candidateIssueDetail").exists()).toBe(false);
  });
});
