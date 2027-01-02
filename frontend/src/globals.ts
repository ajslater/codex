/*
 * Declares the globals that the page and the build give the app. Nothing
 * imports this file, so it is never bundled. It is not a .d.ts because
 * skipLibCheck hides the mistakes in those.
 */

import type { Schemas } from "@/api-schema";

declare global {
  /** Set by codex/templates/headers-script-globals.html before the app loads. */
  var CODEX: Readonly<{
    APP_PATH: string;
    LAST_ROUTE: Readonly<
      Omit<Schemas.RouteOutput, "collection"> & {
        // RouteSerializer sends the root as "publishers".
        collection: Schemas.BrowseCollectionEnum;
      }
    >;
    STATIC: string;
    TITLE: string;
  }>;

  /** Defined by vite.config.ts. */
  const CODEX_PACKAGE_VERSION: string;
}
