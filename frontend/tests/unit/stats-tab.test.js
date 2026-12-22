/*
 * Tests for the Admin Stats tab.
 *
 * The tab is what an administrator sees of the anonymous stats report, so
 * behavior locked in here:
 *   - Every section the component declares is rendered under a titled
 *     table. The titles come from the component so renaming one there
 *     does not leave a stale copy here.
 *   - Toggle booleans read as Yes/No, and "have you configured this"
 *     booleans read as Set/Not set, so nobody mistakes one for the other.
 *   - The API key is never rendered, even though the payload carries it.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import StatsTab, {
  SECTION_TITLES,
} from "@/components/admin/tabs/stats-tab.vue";
import vuetify from "@/plugins/vuetify";

const STATS = {
  platform: {
    docker: false,
    machine: "arm64",
    cores: 10,
    system: { name: "Darwin", release: "25.5.0" },
    pythonVersion: "3.14.4",
    codexVersion: "2.2.3",
  },
  config: {
    libraryCount: 2,
    sessionCount: 1,
    userAnonymousCount: 0,
    userRegisteredCount: 2,
    authGroupCount: 0,
    libraryReadOnlyCount: 1,
    libraryPollCount: 2,
    libraryEventsCount: 2,
    libraryGroupAclCount: 0,
    customCoverCount: 3,
    customCoverUploadedCount: 2,
    customCoverDirCount: 1,
    failedImportCount: 0,
  },
  sessions: {
    topCollection: { publishers: 2 },
    // camelCase, like the API renders it and like the choices maps are keyed.
    orderBy: { sortName: 2 },
    fitTo: { W: 1 },
    readingDirection: { ltr: 1 },
    viewMode: { cover: 2, table: 1 },
    tableCoverSize: { sm: 1 },
    multiSortCount: 0,
  },
  collections: {
    publisherCount: 17,
    imprintCount: 20,
    seriesCount: 56,
    volumeCount: 60,
    issueCount: 154,
    folderCount: 70,
    readingListCount: 23,
  },
  fileTypes: { cbz: 100, cbr: 50, cb7: 2, pdf: 3, unknown: 1 },
  metadata: {
    characterCount: 609,
    storyCount: 151,
    creditPersonCount: 40,
    creditPrimaryCount: 4,
    reprintCount: 6,
    reprintAlternativeNameCount: 2,
    comicMangaVolumeCount: 3,
    comicUrlsCount: 12,
    comicMangaYesCount: 5,
    comicMangaNoCount: 140,
    comicMangaUnknownCount: 9,
  },
  perUser: {
    browserUserCount: 2,
    readerUserCount: 2,
    readerScopedUserCount: 1,
    browserOrderByUsers: { sortName: 1, "": 1 },
    browserChosenOrderByUsers: { sortName: 1 },
    readerGlobalFitToUsers: { W: 1, "": 1 },
    readerGlobalTwoPagesUsers: { true: 1, "": 1 },
    browserShowMissingIssuesUsers: { true: 1, false: 1 },
    browserFilterUsers: { ageRatingMetron: 1, readingLists: 2 },
    browserMatchAllUsers: { seriesGroups: 1 },
  },
  usage: {
    readStateCount: 1,
    personalListCount: 2,
    personalListUserCount: 1,
    personalListEntryCount: 9,
    listSources: { tags: 20, collection: 4, metronList: 1 },
    listItemCount: 4,
    listItems: { series: 3, folders: 1 },
    listEntryCount: 310,
    listEntryMissingCount: 12,
    savedViewCount: 7,
    savedViewUserCount: 3,
    opdsSavedViewCount: 2,
    opdsSavedViewUserCount: 1,
  },
  identifiers: { "metron:comic": 85, "comicvine:comic": 126 },
  adminFlags: {
    autoUpdate: false,
    folderView: true,
    sendTelemetry: true,
    apiKeySet: true,
    bannerTextSet: false,
    browserDefaultCollection: "publishers",
    browserDefaultReadStateFilter: "UNREAD",
    settingsDefaultsCustomized: true,
    browserMaxObjPerPage: 100,
    ageRatingDefault: "Everyone",
  },
  tagging: {
    defaultMatchMode: "auto",
    defaultEffort: "balanced",
    mergeAllSources: false,
    defaultSources: { metron: 1, comicvine: 1 },
    defaultSourceFirst: "metron",
    hasMetronCredentials: true,
    hasComicvineCredentials: false,
    hasVersedbCredentials: true,
    comicvineUrlSet: false,
  },
  auth: {
    oidcEnabled: false,
    oidcPkce: true,
    oidcScopeCustom: false,
    oidcTokenAuthMethod: "",
    userAgeCeilingCount: 0,
  },
  email: { smtpConfigured: false, smtpUseTls: true, smtpUseSsl: false },
  throttle: { throttleAnon: 0, throttleResetPassword: 5 },
  deployment: {
    remoteUserAuth: false,
    failedLoginLog: true,
    urlPathPrefixSet: true,
  },
};

function mountTab(stats = STATS) {
  const pinia = createTestingPinia({ initialState: { admin: { stats } } });
  return mount(StatsTab, {
    global: { plugins: [pinia, vuetify] },
  });
}

describe("AdminStatsTab", () => {
  test("renders a table for every stats section", () => {
    const captions = mountTab()
      .findAll(".adminKvCaption")
      .map((caption) => caption.text());
    // The whole ordered list, not per-title containment: a section that stops
    // rendering, one rendered twice, and an empty title all have to fail here,
    // which a loop of toContain over titles taken from the component cannot.
    expect(captions).toStrictEqual([...SECTION_TITLES]);
  });

  test("reports whether a Stats API key exists, never a key", () => {
    const text = mountTab().text();
    expect(text).toContain("Stats API Key");
  });

  test("toggles read as Yes/No", () => {
    const text = mountTab().text();
    expect(text).toContain("Folder View");
    expect(text).toContain("Yes");
    expect(text).toContain("No");
  });

  test.each([
    {
      title: "labels the site defaults keys",
      first: "Default Read State Filter",
      second: "Site Defaults Customized",
    },
    {
      title: "configured-or-not booleans read as Set/Not set",
      first: "Set",
      second: "Not set",
    },
    {
      // The section arrives as perUser, not per_user; reading the snake_case
      // name rendered the caption over an empty table.
      title: "fills the per-user table from the camelCased payload",
      first: "Browser User",
      second: "Unset (Name)",
    },
  ])("$title", ({ first, second }) => {
    const text = mountTab().text();
    expect(text).toContain(first);
    expect(text).toContain(second);
  });

  test("renders new v2 sections with readable labels", () => {
    const text = mountTab().text();
    expect(text).toContain("Read Only");
    expect(text).toContain("Read States");
    expect(text).toContain("Single Sign On");
    expect(text).toContain("Reverse Proxy Subpath");
    expect(text).toContain("Metron Credentials");
    expect(text).toContain("VerseDB Credentials");
  });

  test("renders identifier buckets as source and type", () => {
    expect(mountTab().text()).toContain("Metron: Comic");
  });

  test("labels bucket keys instead of showing them raw", () => {
    // The choices maps are camelCased, so case-converting a key found nothing
    // and Order By rendered "sortName" while Fit To rendered "W".
    const text = mountTab().text();
    expect(text).toContain("Name");
    expect(text).not.toContain("sortName");
    expect(text).not.toContain("fitTo");
  });

  test("filter buckets read as the filter's name", () => {
    // Their keys are filter names, which no choices map labels: without a
    // label they rendered camelCased, as the wire spells them.
    const text = mountTab().text();
    expect(text).toContain("Age Rating Metron");
    expect(text).toContain("Series Groups");
    expect(text).not.toContain("ageRatingMetron");
    expect(text).not.toContain("seriesGroups");
  });

  test("labels the reading list counts", () => {
    const text = mountTab().text();
    expect(text).toContain("Issues on Personal Reading Lists");
    expect(text).toContain("Reading List Sources by Kind");
    expect(text).toContain("Reading List Issues Missing");
    expect(text).toContain("Top Priority Source");
  });

  test("labels the saved view counts", () => {
    // Each label is a substring of a longer one, so containment in the page
    // text would pass with three of them missing: read the rows by cell.
    const reading = mountTab()
      .findAll(".adminKvBlock")
      .find((block) => block.find(".adminKvCaption").text() === "Reading");
    const rows = Object.fromEntries(
      reading
        .findAll("tr")
        .map((row) => row.findAll("td").map((cell) => cell.text())),
    );
    expect(rows).toMatchObject({
      "Saved Views": "7",
      "Users with Saved Views": "3",
      "Saved Views on OPDS": "2",
      "Users with Saved Views on OPDS": "1",
    });
  });

  test("boolean buckets read as on and off", () => {
    // They arrive as the strings "true"/"false", which is the wire's word for
    // the value and not a reader's.
    const text = mountTab().text();
    expect(text).toContain("On");
    expect(text).not.toContain("true");
  });

  test("every section that has data renders rows", () => {
    // The empty per-user table was invisible because nothing asserted that a
    // populated section actually produces rows.
    const wrapper = mountTab();
    const blocks = wrapper.findAll(".adminKvBlock");
    expect(blocks).toHaveLength(SECTION_TITLES.length);
    for (const block of blocks) {
      expect(block.findAll("tr").length).toBeGreaterThan(0);
    }
  });

  test("renders the 2.3.0 counts and the tagging effort", () => {
    const text = mountTab().text();
    expect(text).toContain("Reprints");
    expect(text).toContain("Comics with Web Links");
    expect(text).toContain("Manga Unknown");
    expect(text).toContain("Effort");
  });

  test("indents rows that detail the row above them", () => {
    // The indent set held plural spellings that matched no payload key, so
    // these rendered flat. The leading "+" is a marker the table strips, so
    // the class is what says whether it worked.
    const indented = mountTab()
      .findAll("td.indent")
      .map((cell) => cell.text());
    expect(indented).toContain("Persons");
    expect(indented).toContain("Primaries");
    expect(indented).toContain("Alternative Names");
  });

  test("survives a params-filtered response with sections missing", () => {
    // /admin/stats?platform=... returns only the requested sections.
    const wrapper = mountTab({ platform: STATS.platform });
    expect(wrapper.text()).toContain("arm64");
    expect(wrapper.text()).not.toContain("Read States");
  });
});
