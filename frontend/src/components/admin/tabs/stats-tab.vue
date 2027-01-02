<template>
  <div v-if="stats" id="stats">
    <AdminKeyValueTable
      v-for="section of sections"
      :key="section.title"
      :title="section.title"
      :items="section.items"
    />
  </div>
</template>

<script>
import { mapActions, mapState } from "pinia";
import { capitalCase } from "text-case";

import {
  ORDER_BY,
  TOP_COLLECTION,
  VIEW_MODE,
} from "@/choices/browser-map.json";
import { FIT_TO, READING_DIRECTION } from "@/choices/reader-map.json";
import AdminKeyValueTable from "@/components/admin/tabs/key-value-table.vue";
import { useAdminStore } from "@/stores/admin";
import { useCommonStore } from "@/stores/common";

const TABLE_COVER_SIZE = Object.freeze({ sm: "Small" });
// Buckets keyed by a boolean arrive as the strings "true" and "false", which
// are the wire's words and not a reader's. Chronicle's dashboard says on/off
// for the same numbers, so this says the same thing.
const BOOLEAN_BUCKET = Object.freeze({ true: "On", false: "Off" });
// What "" means per setting, in the words chronicle's dashboard uses for the
// same key, so the two surfaces do not describe one number differently.
const UNSET_LABELS = Object.freeze({
  fitTo: "Unset (Fit to Width)",
  readingDirection: "Unset (Left to Right)",
  orderBy: "Unset (Name)",
  twoPages: "Unset (Off)",
  pageTransition: "Unset (On)",
  cacheBook: "Unset (Off)",
});
// Buckets keyed by a filter's own name, which no choices map labels.
const NAME_KEYED_BUCKETS = Object.freeze(new Set(["filter", "matchAll"]));
const LOOKUPS = Object.freeze({
  topCollection: TOP_COLLECTION,
  orderBy: ORDER_BY,
  fitTo: FIT_TO,
  readingDirection: READING_DIRECTION,
  viewMode: VIEW_MODE,
  tableCoverSize: TABLE_COVER_SIZE,
});
const CONFIG_LABELS = Object.freeze({
  authGroupCount: "Authorization Groups",
  libraryCount: "Libraries",
  libraryReadOnlyCount: "+Read Only",
  libraryPollCount: "+Polled",
  libraryEventsCount: "+Watched for Events",
  libraryGroupAclCount: "+Group Restricted",
  sessionCount: "Sessions",
  userAnonymousCount: "Anonymous Users",
  userRegisteredCount: "Registered Users",
  customCoverCount: "Custom Covers",
  customCoverUploadedCount: "+Uploaded",
  customCoverDirCount: "+From Covers Folder",
  failedImportCount: "Failed Imports",
});
// Metadata keys whose label isn't just the key plus an "s".
const METADATA_LABELS = Object.freeze({
  countryCount: "Countries",
  storyCount: "Stories",
  comicCommunityRatingCount: "Comics Rated",
  comicCommunityRatingVoteCount: "+With Vote Counts",
  comicAlternativeIssueNumberCount: "Comics with Alternate Issue Numbers",
  comicMetadataImportedCount: "Comics with Imported Tags",
  creditPrimaryCount: "Credit Primaries",
  reprintAlternativeNameCount: "Reprint Alternative Names",
  comicMangaVolumeCount: "Comics with a Manga Volume",
  comicUrlsCount: "Comics with Web Links",
  comicMangaYesCount: "Manga",
  comicMangaNoCount: "Not Manga",
  comicMangaUnknownCount: "Manga Unknown",
});
const USAGE_LABELS = Object.freeze({
  readStateCount: "Read States",
  personalListCount: "Personal Reading Lists",
  personalListUserCount: "Users with Reading Lists",
  personalListEntryCount: "Issues on Personal Reading Lists",
  listSources: "Reading List Sources by Kind",
  listItemCount: "Reading List Items",
  listItems: "Reading List Items by Collection",
  listEntryCount: "Reading List Issues",
  listEntryMissingCount: "Reading List Issues Missing",
  deviceKeyCount: "Device Keys",
  deviceKeyUserCount: "Users with Device Keys",
  deviceKeyUsedCount: "Device Keys Used",
  universalKeyUsedCount: "Universal Tokens Used",
  savedViewCount: "Saved Views",
  savedViewUserCount: "Users with Saved Views",
  opdsSavedViewCount: "Saved Views on OPDS",
  opdsSavedViewUserCount: "Users with Saved Views on OPDS",
  pageBookmarkCount: "Bookmarks",
  pageBookmarkUserCount: "Users with Bookmarks",
});
const ADMIN_FLAG_LABELS = Object.freeze({
  autoUpdate: "Auto Update",
  folderView: "Folder View",
  importMetadata: "Import Tags on Library Scan",
  koreaderSync: "KOReader Sync",
  lazyImportMetadata: "Import Tags on Demand",
  nonUsers: "Non Users",
  opds: "OPDS",
  registration: "Registration",
  registerVerification: "Verify New User Email",
  sendTelemetry: "Send Stats",
  statsApi: "Stats API Keys",
  apiKeySet: "Stats API Key",
  bannerTextSet: "Banner Text",
  browserDefaultCollection: "Default Top Collection",
  browserDefaultReadStateFilter: "Default Read State Filter",
  settingsDefaultsCustomized: "Site Defaults Customized",
  browserMaxObjPerPage: "Browser Page Size",
  customCoverMaxUploadMb: "Custom Cover Max Upload (MB)",
  ageRatingDefault: "Age Rating Default",
  anonymousUserAgeRating: "Anonymous User Age Rating",
});
const TAGGING_LABELS = Object.freeze({
  defaultMatchMode: "Match Mode",
  defaultPromptsMode: "Prompts",
  defaultEffort: "Effort",
  mergeAllSources: "Merge All Sources",
  deleteOriginal: "Delete Original",
  renameFiles: "Rename Files",
  defaultSources: "Enabled Sources",
  defaultSourceFirst: "Top Priority Source",
  defaultFormatCount: "Write Formats",
  hasMetronCredentials: "Metron Credentials",
  hasComicvineCredentials: "Comic Vine Credentials",
  hasVersedbCredentials: "VerseDB Credentials",
  comicvineUrlSet: "Custom Comic Vine URL",
});
const AUTH_LABELS = Object.freeze({
  oidcEnabled: "Single Sign On",
  oidcCreateUsers: "+Create Users",
  oidcLinkByEmail: "+Link by Email",
  oidcSyncGroups: "+Sync Groups",
  oidcPkce: "+PKCE",
  oidcFetchUserinfo: "+Fetch Userinfo",
  oidcRpInitiatedLogout: "+Logout at Provider",
  oidcAdminGroupSet: "+Admin Group",
  oidcScopeCustom: "+Custom Scope",
  oidcUsernameClaimCustom: "+Custom Username Claim",
  oidcGroupsClaimCustom: "+Custom Groups Claim",
  oidcTokenAuthMethod: "+Token Auth Method",
  userAgeCeilingCount: "Age Restricted Users",
  authGroupExcludeCount: "Excluded Groups",
});
const EMAIL_LABELS = Object.freeze({
  smtpConfigured: "SMTP Configured",
  smtpUseTls: "Use TLS",
  smtpUseSsl: "Use SSL",
});
const THROTTLE_LABELS = Object.freeze({
  throttleAnon: "Anonymous",
  throttleUser: "User",
  throttleOpds: "OPDS",
  throttleOpensearch: "OpenSearch",
  throttleResetPassword: "Reset Password",
});
const DEPLOYMENT_LABELS = Object.freeze({
  remoteUserAuth: "Remote User SSO",
  failedLoginLog: "Failed Login Log",
  failedLoginLogTrustForwardedFor: "+Trust Forwarded For",
  urlPathPrefixSet: "Reverse Proxy Subpath",
});
// Rows that read as a detail of the row above them. Singular, because that is
// what the payload keys are: the plural spellings that used to be here matched
// nothing, so these four rendered flat for as long as the set existed.
const INDENT_KEYS = Object.freeze(
  new Set([
    "creditPersonCount",
    "creditPrimaryCount",
    "creditRoleCount",
    "identifierSourceCount",
    "reprintAlternativeNameCount",
    "storyArcNumberCount",
  ]),
);
// Booleans that answer "have you configured this", not "is this turned on".
const SET_SUFFIXES = ["Set", "Custom", "Configured", "Credentials"];
const NONE = "None";

// Every stats table, in render order: the caption it wears and the computed
// that fills it. Exported so a test enumerates the sections from here instead
// of keeping a second copy of the titles that goes stale when one is renamed.
const SECTIONS = Object.freeze([
  ["Platform", "platformTable"],
  ["Config", "configTable"],
  ["File Types", "fileTypesTable"],
  // Two denominators, named apart. Sessions counts settings rows, one per user
  // and per anonymous session; per user counts people, one vote each. Titling
  // either of them "User Settings" invited reading one as the other.
  ["Settings by Session", "sessionSettingsTable"],
  ["Settings by User", "perUserSettingsTable"],
  ["Browser Collections", "browserCollectionsTable"],
  ["Tags", "metadataTable"],
  ["Reading", "usageTable"],
  ["Identifiers", "identifiersTable"],
  ["Admin Flags", "adminFlagsTable"],
  ["Online Tagging", "taggingTable"],
  ["Authentication", "authTable"],
  ["Email", "emailTable"],
  ["Rate Limits", "throttleTable"],
  ["Deployment", "deploymentTable"],
]);
export const SECTION_TITLES = Object.freeze(SECTIONS.map(([title]) => title));

export default {
  name: "AdminStatsTab",
  components: {
    AdminKeyValueTable,
  },
  data() {
    return {
      showTooltip: { show: false },
    };
  },
  computed: {
    sections() {
      return SECTIONS.map(([title, items]) => ({
        title,
        items: this[items],
      }));
    },
    ...mapState(useCommonStore, {}),
    ...mapState(useAdminStore, {
      stats: (state) => state.stats,
    }),
    platformTable() {
      const table = {};
      const platform = this.stats?.platform ?? {};
      for (const [key, value] of Object.entries(platform)) {
        const label = this.keyToLabel(key);
        const labelValue =
          key === "system" ? `${value.name} ${value.release}` : value;
        Reflect.set(table, label, labelValue);
      }
      return table;
    },
    configTable() {
      return this.labeledTable(this.stats?.config, CONFIG_LABELS);
    },
    sessionSettingsTable() {
      return this.settingsTable(this.stats?.sessions);
    },
    perUserSettingsTable() {
      // Bucket names carry their family as a prefix and "Users" as a suffix;
      // the vocabulary to label them by is the setting in between. Both are
      // camelCase here: the API renders the whole payload camelCased, so the
      // snake_case spellings this once used matched neither the section nor
      // the keys, and the table rendered empty under its caption.
      return this.settingsTable(this.stats?.perUser, (key) => {
        const setting = key
          .replace(/^(?:browser|reader)(?:Chosen|Global)?/u, "")
          .replace(/Users$/u, "");
        return setting.charAt(0).toLowerCase() + setting.slice(1);
      });
    },
    browserCollectionsTable() {
      const table = {};
      const collections = this.stats?.collections ?? {};
      for (const [key, value] of Object.entries(collections)) {
        let label = this.keyToLabel(key);
        if (label !== "Series") {
          label += "s";
        }
        Reflect.set(table, label, value);
      }
      return table;
    },
    fileTypesTable() {
      const table = {};
      const fileTypes = this.stats?.fileTypes ?? {};
      for (const [key, value] of Object.entries(fileTypes)) {
        const label =
          key === "unknown"
            ? capitalCase(key)
            : this.keyToLabel(key).toUpperCase();
        Reflect.set(table, label, value);
      }
      return table;
    },
    metadataTable() {
      const table = {};
      const metadata = this.stats?.metadata ?? {};
      for (const [key, value] of Object.entries(metadata)) {
        // Most metadata keys are "<tag>Count" and pluralize by adding an s.
        // The ones that don't are named outright.
        let label =
          Reflect.get(METADATA_LABELS, key) ?? this.keyToLabel(key) + "s";
        if (INDENT_KEYS.has(key)) {
          label = label.replace(/^\w+ /u, "+");
        }
        Reflect.set(table, label, value);
      }
      return table;
    },
    usageTable() {
      return this.labeledTable(this.stats?.usage, USAGE_LABELS);
    },
    identifiersTable() {
      const table = {};
      const identifiers = this.stats?.identifiers ?? {};
      for (const [key, value] of Object.entries(identifiers)) {
        const [source, idType] = key.split(":", 2);
        const label = `${capitalCase(source)}: ${capitalCase(idType)}`;
        Reflect.set(table, label, value);
      }
      return table;
    },
    adminFlagsTable() {
      return this.labeledTable(this.stats?.adminFlags, ADMIN_FLAG_LABELS);
    },
    taggingTable() {
      return this.labeledTable(this.stats?.tagging, TAGGING_LABELS);
    },
    authTable() {
      return this.labeledTable(this.stats?.auth, AUTH_LABELS);
    },
    emailTable() {
      return this.labeledTable(this.stats?.email, EMAIL_LABELS);
    },
    throttleTable() {
      return this.labeledTable(this.stats?.throttle, THROTTLE_LABELS);
    },
    deploymentTable() {
      return this.labeledTable(this.stats?.deployment, DEPLOYMENT_LABELS);
    },
  },
  created() {
    this.loadStats();
  },
  methods: {
    bucketLabel(lookupKey, typeKey) {
      // "" means nobody touched the setting, which no choices map has a name
      // for -- and before this fallback existed it resolved to undefined and
      // rendered as the literal string "undefined".
      if (typeKey === "") {
        return Reflect.get(UNSET_LABELS, lookupKey) ?? "Unset";
      }
      // No case conversion: choices_to_json emits these maps camelCased, the
      // same as the payload keys. Snake-casing them found nothing, so Order By
      // showed "sortName" and Fit To showed "W".
      if (NAME_KEYED_BUCKETS.has(lookupKey)) {
        return capitalCase(typeKey);
      }
      const lookup = Reflect.get(LOOKUPS, lookupKey) ?? BOOLEAN_BUCKET;
      const label = Reflect.get(lookup, typeKey);
      // Fall back to the key itself rather than undefined: an unmapped value
      // is a vocabulary that drifted, and its name is more use than a hole.
      return label ?? typeKey;
    },
    settingsTable(section, lookupFor = (key) => key) {
      const table = {};
      const entries = Object.entries(section ?? {});
      for (const [key, value] of entries) {
        const label = this.keyToLabel(key);
        if (typeof value !== "object") {
          Reflect.set(table, label, this.displayValue(key, value));
          continue;
        }
        const countTable = {};
        for (const [typeKey, count] of Object.entries(value)) {
          Reflect.set(
            countTable,
            this.bucketLabel(lookupFor(key), typeKey),
            count,
          );
        }
        Reflect.set(table, label, countTable);
      }
      return table;
    },
    ...mapActions(useAdminStore, ["loadStats"]),
    keyToLabel(key) {
      key = key.replace(/Count$/u, "");
      return capitalCase(key);
    },
    labeledTable(section, labels) {
      const table = {};
      const entries = Object.entries(section ?? {});
      for (const [key, value] of entries) {
        const label = Reflect.get(labels, key) ?? this.keyToLabel(key);
        Reflect.set(table, label, this.displayValue(key, value));
      }
      return table;
    },
    // A boolean means one of two different things depending on the setting,
    // and the difference is the point of this page: "Yes" is a toggle that is
    // on, "Set" is a value we deliberately do not report.
    displayValue(key, value) {
      if (typeof value === "boolean") {
        const isSetFlag = SET_SUFFIXES.some((suffix) => key.endsWith(suffix));
        if (isSetFlag) {
          return value ? "Set" : "Not set";
        }
        return value ? "Yes" : "No";
      }
      if (value === "" || value === null) {
        return NONE;
      }
      if (typeof value === "object" && Object.keys(value).length === 0) {
        return NONE;
      }
      return value;
    },
  },
};
</script>
