import { Unhead } from "@unhead/vue/vite";
import vue from "@vitejs/plugin-vue";
import fs from "node:fs";
import { hostname, networkInterfaces } from "node:os";
import path from "node:path";
import { visualizer } from "rollup-plugin-visualizer";
import toml from "toml";
import { defineConfig } from "vite";
import { checker } from "vite-plugin-checker";
import { dynamicBase } from "vite-plugin-dynamic-base";
import { run } from "vite-plugin-run";
import vuetify from "vite-plugin-vuetify";

import { BUILD_TARGET } from "../cfg/browser-floor.js";
import package_json from "./package.json" with { type: "json" };

/*
 * Mirror Django's URL path prefix normalization from
 * ``codex/settings/config.py``: a non-empty prefix gets exactly one
 * leading slash and no trailing slash ("codex", "/codex/",
 * "//codex//" -> "/codex"). Django normalizes the raw TOML value
 * before it reaches ``root_path`` and ``STATIC_URL``; this config
 * reads the same key straight out of the file, so without the same
 * treatment ``base`` comes out as "codex/static/" (Vite warns and
 * silently repairs it) or "/codex//static/" (Vite does *not* repair
 * that, and the doubled slash is the marker
 * vite-plugin-dynamic-base looks for when it rewrites asset URLs
 * into window.CODEX.APP_PATH).
 */
const normalizeUrlPathPrefix = (prefix: string) => {
  // Trim leading and trailing slashes without a backtracking regex.
  let start = 0;
  let end = prefix.length;
  while (start < end && prefix[start] === "/") start += 1;
  while (end > start && prefix[end - 1] === "/") end -= 1;
  const trimmed = prefix.slice(start, end);
  return trimmed ? `/${trimmed}` : "";
};

/*
 * Read the prefix the way Django does (``CONFIG_PATH`` in
 * ``codex/settings/__init__.py``, ``_ENV_OVERRIDES`` in
 * ``codex/settings/config.py``): ``GRANIAN_URL_PATH_PREFIX`` wins,
 * else ``[server] url_path_prefix`` in ``$CODEX_CONFIG_DIR/codex.toml``,
 * the config dir defaulting to ``config``. Django resolves a relative
 * config dir against its cwd, which ``bin/dev.sh`` sets to the repo
 * root, so this resolves it against the repo root too.
 */
const readUrlPathPrefix = () => {
  const envPrefix = process.env.GRANIAN_URL_PATH_PREFIX;
  if (envPrefix !== undefined) {
    return envPrefix;
  }
  const repoRoot = path.resolve(import.meta.dirname, "..");
  const configDir = path.resolve(
    repoRoot,
    process.env.CODEX_CONFIG_DIR ?? "config",
  );
  try {
    const codexConf = toml.parse(
      // eslint-disable-next-line security/detect-non-literal-fs-filename
      fs.readFileSync(path.join(configDir, "codex.toml"), "utf8"),
    );
    return codexConf?.server?.url_path_prefix || "";
  } catch {
    // Django copies the default config, which sets no prefix.
    return "";
  }
};
const rootPath = normalizeUrlPathPrefix(readUrlPathPrefix());
const STATIC_DIR_NAME = "static";
const BASE_PATH = `${rootPath}/${STATIC_DIR_NAME}/`;
const IS_TEST_ENV = process.env.NODE_ENV === "test";
// Vite's and django-vite's own default.
const DEFAULT_VITE_PORT = 5173;
// What the choices JSON is made from.
const CHOICES_DIR = path.resolve(import.meta.dirname, "../codex/choices");
const CHOICES_SCRIPT = path.resolve(
  import.meta.dirname,
  "../bin/build-choices.sh",
);

const defineObj: Record<string, unknown> = {
  CODEX_PACKAGE_VERSION: JSON.stringify(package_json.version),
};
if (IS_TEST_ENV) {
  defineObj.CODEX = {
    API_V3_PATH: JSON.stringify("dummy"),
  };
}
console.info(defineObj);

const config = defineConfig(({ mode }) => {
  const IS_PROD = mode === "production";
  const IS_DEV = mode === "development";
  /*
   * ``--mode analyze`` opts into a one-shot bundle-size report.
   * Run via ``bun run analyze``; opens ``frontend/bundle-stats.html``
   * with the treemap of every chunk and which modules contribute to
   * it. Used by tasks/frontend-perf/05-bundle-and-startup.md when
   * tuning the code-splitting groups.
   */
  const IS_ANALYZE = mode === "analyze";
  /*
   * https://github.com/vitejs/vite/issues/19242
   * Django's dev page loads its scripts from this server at the host
   * the browser used for the page (``vite_dev_server`` in
   * codex/views/frontend.py), so every name this machine answers to
   * has to pass the host check: localhost, the hostname, and the mDNS
   * form (box.local) of an FQDN hostname (box.example.com), which is
   * the one that stays on the LAN.
   */
  const rawHost = hostname().toLowerCase();
  const mDNSHost =
    rawHost.includes(".") && !rawHost.endsWith(".local")
      ? `${rawHost.split(".", 1)[0]}.local`
      : rawHost;
  /*
   * Mirror Django's ``VITE_HOST``: one host for every browser, in
   * place of the host each browser used for the page. Unset,
   * ``server.hmr.host`` stays unset as well, and the @vite/client
   * opens its websocket at the host its own script came from.
   */
  const VITE_HOST = process.env.VITE_HOST?.trim().toLowerCase();
  /*
   * This machine's addresses, as a URL writes them. A device that
   * can't look up the mDNS name opens the page by address. The host
   * check passes every IP address, so these are for CORS alone.
   */
  const OWN_ADDRESSES = Object.values(networkInterfaces())
    .flatMap((addresses) => addresses ?? [])
    .map(({ address, family }) =>
      family === "IPv6" ? `[${address}]` : address,
    );
  /*
   * Mirror Django's ``VITE_PORT``, the port its dev page names in
   * every <script src=...> and the CSP. ``bin/dev.sh`` exports the
   * value Django parsed. A second dev stack on another port gets its
   * own deps cache: worktrees share node_modules through a symlink,
   * and Vite re-optimizes the cache whenever its root differs, under
   * the Vite already serving from it.
   */
  const VITE_PORT = Number(process.env.VITE_PORT || DEFAULT_VITE_PORT);
  const CACHE_DIR =
    VITE_PORT === DEFAULT_VITE_PORT
      ? "node_modules/.vite"
      : `node_modules/.vite-${VITE_PORT}`;
  const ALLOWED_HOSTS = IS_DEV
    ? [
        ...new Set([
          "localhost",
          mDNSHost,
          rawHost,
          ...(VITE_HOST ? [VITE_HOST] : []),
        ]),
      ]
    : [];
  /*
   * Vite 6+ defaults ``server.cors.origin`` to a regex matching
   * only loopback / ``.localhost`` hosts. When the plain-HTTP Django
   * dev server is browsed at e.g. ``hooloovoo.local:9810``, the
   * browser sends that host and port as its ``Origin`` while fetching
   * scripts from ``hooloovoo.local:5173``.
   * That origin doesn't match Vite's default regex, so the dev
   * server replies with ``Vary: Origin`` but no
   * ``Access-Control-Allow-Origin`` and the script load is blocked.
   * Accept an origin at any port on one of this machine's names or
   * addresses, which is every origin Django's dev page can have.
   */
  const CORS_HOSTS = [...new Set([...ALLOWED_HOSTS, ...OWN_ADDRESSES])];
  const reEscape = (s: string) =>
    s.replaceAll(/[$\(\)*+.?\[\\\]^\{\|\}]/gv, String.raw`\$&`);
  const CORS_ORIGIN = IS_DEV
    ? // eslint-disable-next-line security/detect-non-literal-regexp
      new RegExp(
        String.raw`^https?://(${CORS_HOSTS.map((host) => reEscape(host)).join("|")})(?::\d+)?$`,
      )
    : undefined;
  /*
   * vite-plugin-dynamic-base 1.4.1 dropped the leading ``/`` that 1.4.0
   * prepended inside template-element replacements. Earlier configs
   * stripped APP_PATH's leading slash with ``.substring(1)`` to avoid a
   * double ``/`` in the rendered URL — with 1.4.1 that strip leaves the
   * modulepreload URL relative (``static/...`` instead of ``/static/...``)
   * which makes deep routes like ``/admin/libraries`` fetch chunks
   * from ``/admin/static/...`` → Django catch-all → HTML, breaking
   * lazy-loaded routes.
   */
  const PUBLIC_PATH = `window.CODEX.APP_PATH + "${STATIC_DIR_NAME}"`;

  return {
    base: BASE_PATH,
    cacheDir: CACHE_DIR,
    build: {
      emptyOutDir: true,
      manifest: "manifest.json",
      /*
       * ``analyze`` is a production-shape build but with the
       * visualizer plugin attached. Keep minify on so the chunk
       * sizes the visualizer reports match what users actually
       * download.
       */
      minify: IS_PROD || IS_ANALYZE,
      outDir: path.resolve("../codex/static_build"),
      rolldownOptions: {
        // No need for index.html
        input: path.resolve("./src/main.ts"),
        output: {
          codeSplitting: {
            groups: [
              {
                name(id) {
                  /*
                   * Pin Vue + Pinia + Vue Router into a stable
                   * ``vendor-vue`` chunk. Loaded eagerly regardless
                   * (it's in the main bundle pre-split), but rarely
                   * changes between codex releases — most updates
                   * touch app code. Cached visitors save the Vue
                   * runtime download on every release thereafter.
                   *
                   * Vuetify itself is intentionally left to Vite's
                   * automatic chunking. A blanket
                   * ``node_modules/vuetify`` rule would pull every
                   * Vuetify component used anywhere into the eager
                   * bundle — including admin-only ones a typical
                   * visitor never loads. The auto-split keeps
                   * multi-route Vuetify in a shared chunk while
                   * route-specific components stay in the route's
                   * lazy chunk.
                   *
                   * @mdi/js is left to Vite's auto-split for the
                   * same reason: pre-split it lands in its own ~17 KB
                   * chunk that's already stable across releases.
                   */
                  if (
                    id.includes("/node_modules/vue/") ||
                    id.includes("/node_modules/@vue/") ||
                    id.includes("/node_modules/pinia/") ||
                    id.includes("/node_modules/vue-router/")
                  ) {
                    return "vendor-vue";
                  }
                },
              },
            ],
          },
        },
      },
      sourcemap: IS_DEV,
      // The oldest browsers in ../.browserslistrc, which lint follows too.
      target: BUILD_TARGET,
    },
    define: defineObj,
    dev: {
      sourcemap: { css: IS_DEV },
    },
    plugins: [
      vue(),
      vuetify({ autoImport: { labs: true } }),
      // Lint runs ESLint over the frontend; vitest needn't run it again.
      !IS_TEST_ENV &&
        checker({
          eslint: {
            lintCommand: "eslint_d --cache .", // "./src/**/*.{js,vue}"',
            useFlatConfig: true,
          },
        }),
      dynamicBase({
        publicPath: PUBLIC_PATH,
      }),
      run([
        {
          name: "Choices to JSON",
          run: [CHOICES_SCRIPT],
          pattern: [`${CHOICES_DIR}/*.py`, CHOICES_SCRIPT],
        },
      ]),
      {
        // Vite watches only frontend/, so the rule above would see no change.
        name: "watch-choices",
        configureServer({ watcher }) {
          watcher.add([CHOICES_DIR, CHOICES_SCRIPT]);
        },
      },
      Unhead(),
      /*
       * Bundle-size visualizer. Treemap output goes next to the
       * vite config rather than into the published static_build
       * dir so it stays a dev-only artifact.
       */
      IS_ANALYZE &&
        visualizer({
          filename: path.resolve("./bundle-stats.html"),
          template: "treemap",
          gzipSize: true,
          brotliSize: true,
          open: true,
        }),
      //     ValidatePlugin(),
    ],
    publicDir: false,
    resolve: {
      alias: {
        "@": path.resolve(import.meta.dirname, "src"),
      },
    },
    server: {
      host: true,
      allowedHosts: ALLOWED_HOSTS,
      cors: { origin: CORS_ORIGIN },
      hmr: VITE_HOST ? { host: VITE_HOST } : {},
      port: VITE_PORT,
      // A taken port stays an error: the page looks for scripts on VITE_PORT.
      strictPort: true,
    },
    test: {
      environment: "happy-dom",
      // deps: { inline: ["vuetify"] },
      globals: true,
      server: { deps: { inline: ["vuetify"] } },
    },
  };
});

export default config;
