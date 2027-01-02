import {
  createRouter,
  createWebHistory,
  type ParamValue,
  type ParamValueZeroOrMore,
  type ParamValueZeroOrOne,
  type RouteLocationRaw,
  type RouteRecordInfo,
  type RouteRecordName,
  type RouteRecordRaw,
} from "vue-router";

import type { Schemas } from "@/api-schema";

import { lastRoute } from "@/choices/browser-defaults.json";
import { normalizeParentIds } from "@/route";
const MainAdmin = () => import("@/admin.vue");
const MainBrowser = () => import("@/browser.vue");
const HttpError = () => import("@/http-error.vue");
const MainReader = () => import("@/reader.vue");
const AdminSettingsTab = () =>
  import("@/components/admin/tabs/settings-tab.vue");
const AdminDefaultsTab = () =>
  import("@/components/admin/tabs/defaults-tab.vue");
const AdminUsersTab = () => import("@/components/admin/tabs/user-tab.vue");
const AdminGroupsTab = () => import("@/components/admin/tabs/group-tab.vue");
const AdminLibrariesTab = () =>
  import("@/components/admin/tabs/library-tab.vue");
const AdminCustomCoversTab = () =>
  import("@/components/admin/tabs/custom-covers-tab.vue");
const AdminJobsTab = () => import("@/components/admin/tabs/job-tab.vue");
const AdminRestoreTab = () => import("@/components/admin/tabs/restore-tab.vue");
const AdminStatsTab = () => import("@/components/admin/tabs/stats-tab.vue");
const AdminDoctorTab = () => import("@/components/admin/tabs/doctor-tab.vue");
const AdminTaggingTab = () => import("@/components/admin/tabs/tagging-tab.vue");
const AdminReadingListsTab = () =>
  import("@/components/admin/tabs/reading-lists/reading-lists-tab.vue");
const AdminEmailTab = () => import("@/components/admin/tabs/email-tab.vue");
const AdminAuthTab = () => import("@/components/admin/tabs/auth-tab.vue");
const ResetPasswordConfirm = () =>
  import("@/components/auth/reset-password-confirm.vue");
const SsoError = () => import("@/components/auth/sso-error.vue");

type AdminTab =
  | "auth"
  | "custom-covers"
  | "defaults"
  | "doctor"
  | "email"
  | "groups"
  | "jobs"
  | "libraries"
  | "reading-lists"
  | "restore"
  | "settings"
  | "stats"
  | "tagging"
  | "users";
type AdminTabRoutes = {
  [Tab in AdminTab as `admin-${Tab}`]: RouteRecordInfo<
    `admin-${Tab}`,
    `/admin/${Tab}`,
    NoParams,
    NoParams
  >;
};
type Collection = Schemas.BrowseCollectionEnum;
type NoParams = Record<never, never>;

/*
 * The names and params of the routes below, which is how ``$route``,
 * ``$router`` and ``router-link`` know them. Each entry gives a route's name,
 * its path, the params it is pushed with and the params it is read with.
 * Keep it in step with the table.
 */
interface RouteNamedMap extends AdminTabRoutes {
  "404": RouteRecordInfo<
    "404",
    "/:pathMatch(.*)*",
    { pathMatch?: ParamValueZeroOrMore<true> },
    { pathMatch: ParamValue<false>[] }
  >;
  admin: RouteRecordInfo<
    "admin",
    "/admin",
    NoParams,
    NoParams,
    keyof AdminTabRoutes
  >;
  browser: RouteRecordInfo<
    "browser",
    "/:collection/:parentIds?",
    { collection: Collection; parentIds?: ParamValueZeroOrOne<true> },
    { collection: Collection; parentIds?: ParamValueZeroOrOne<false> }
  >;
  error: RouteRecordInfo<
    "error",
    "/error/:code",
    { code: ParamValue<true> },
    { code: ParamValue<false> }
  >;
  home: RouteRecordInfo<"home", "/", NoParams, NoParams>;
  reader: RouteRecordInfo<
    "reader",
    "/read/:pk",
    { pk: ParamValue<true> },
    { pk: ParamValue<false> }
  >;
  "reset-password": RouteRecordInfo<
    "reset-password",
    "/auth/reset-password",
    NoParams,
    NoParams
  >;
  "sso-error": RouteRecordInfo<
    "sso-error",
    "/auth/sso-error",
    NoParams,
    NoParams
  >;
}

declare module "vue-router" {
  interface TypesConfig {
    RouteNamedMap: RouteNamedMap;
  }
}

// A name that RouteNamedMap lacks is an error in the table.
type NamedRoute = RouteRecordRaw & {
  children?: NamedRoute[];
  name: RouteRecordName;
};

// Both CODEX.LAST_ROUTE (server-injected) and the browser-defaults fallback
// speak the v4 {collection, parentIds} route dialect now.
const _lr = globalThis.CODEX.LAST_ROUTE || lastRoute;
const _lrParentIds = normalizeParentIds(_lr.parentIds);
const LAST_ROUTE: RouteLocationRaw = {
  name: "browser",
  params:
    _lrParentIds.length > 0
      ? { collection: _lr.collection, parentIds: _lrParentIds.join(",") }
      : { collection: _lr.collection },
  query: _lr.page && Number(_lr.page) !== 1 ? { page: Number(_lr.page) } : {},
};

const routes: NamedRoute[] = [
  {
    name: "home",
    path: "/",
    redirect: LAST_ROUTE,
  },
  {
    name: "reader",
    path: "/read/:pk",
    component: MainReader,
  },
  {
    name: "browser",
    path: String.raw`/:collection(publishers|imprints|series|volumes|comics|folders|arcs)/:parentIds([\d,]+)?`,
    component: MainBrowser,
  },
  {
    name: "admin",
    path: "/admin",
    component: MainAdmin,
    redirect: "/admin/libraries",
    children: [
      {
        name: "admin-users",
        path: "users",
        component: AdminUsersTab,
      },
      { name: "admin-groups", path: "groups", component: AdminGroupsTab },
      {
        name: "admin-libraries",
        path: "libraries",
        component: AdminLibrariesTab,
      },
      {
        name: "admin-custom-covers",
        path: "custom-covers",
        component: AdminCustomCoversTab,
      },
      {
        name: "admin-settings",
        path: "settings",
        component: AdminSettingsTab,
      },
      {
        name: "admin-defaults",
        path: "defaults",
        component: AdminDefaultsTab,
      },
      { name: "admin-tagging", path: "tagging", component: AdminTaggingTab },
      {
        name: "admin-reading-lists",
        path: "reading-lists",
        component: AdminReadingListsTab,
      },
      { name: "admin-auth", path: "auth", component: AdminAuthTab },
      { name: "admin-email", path: "email", component: AdminEmailTab },
      { name: "admin-jobs", path: "jobs", component: AdminJobsTab },
      { name: "admin-stats", path: "stats", component: AdminStatsTab },
      { name: "admin-restore", path: "restore", component: AdminRestoreTab },
      { name: "admin-doctor", path: "doctor", component: AdminDoctorTab },
    ],
  },
  {
    name: "reset-password",
    path: "/auth/reset-password",
    component: ResetPasswordConfirm,
  },
  {
    name: "sso-error",
    path: "/auth/sso-error",
    component: SsoError,
  },
  { name: "error", path: "/error/:code", component: HttpError, props: true },
  { name: "404", path: "/:pathMatch(.*)*", redirect: "/error/404" },
];

const router = createRouter({
  history: createWebHistory(globalThis.CODEX.APP_PATH),
  routes,
});

router.afterEach((to) => {
  /*
   * Strip the ts cache-busting query param from the visible URL.
   * Vue Router's $route watcher already captured the value before this fires.
   */
  if (to.query?.ts === undefined) {
    return;
  }

  const { ts, ...query } = to.query;
  const cleanRoute = router.resolve({
    name: to.name,
    params: to.params,
    query,
    hash: to.hash,
  });
  history.replaceState(history.state, "", cleanRoute.href);
});

/*
 * Self-heal stale chunk references after a deploy: when a lazy-loaded route
 * component fails to fetch (because its hashed filename no longer exists on
 * the server), force a full page load so the browser pulls a fresh index.html.
 */
const CHUNK_ERROR_PATTERNS = [
  /failed to fetch dynamically imported module/iu,
  /error loading dynamically imported module/iu,
  /importing a module script failed/iu,
];
const CHUNK_RELOAD_KEY = "codex-chunk-reload-path";

const isChunkLoadError = (error: unknown) => {
  const message =
    (error as null | Partial<Error> | undefined)?.message ??
    String(error ?? "");
  return CHUNK_ERROR_PATTERNS.some((re) => re.test(message));
};

router.onError((error, to) => {
  if (!isChunkLoadError(error)) {
    return;
  }
  const path = to?.fullPath ?? location.pathname;
  // Guard against reload loops if the fresh fetch still fails.
  if (sessionStorage.getItem(CHUNK_RELOAD_KEY) === path) {
    return;
  }
  sessionStorage.setItem(CHUNK_RELOAD_KEY, path);
  location.assign(path);
});

router.afterEach(() => {
  sessionStorage.removeItem(CHUNK_RELOAD_KEY);
});

export default router;
