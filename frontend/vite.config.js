import { Unhead } from "@unhead/vue/vite";
import vue from "@vitejs/plugin-vue";
import fs from "node:fs";
import { hostname } from "node:os";
import path from "node:path";
import { visualizer } from "rollup-plugin-visualizer";
import toml from "toml";
import { defineConfig } from "vite";
import { checker } from "vite-plugin-checker";
import { dynamicBase } from "vite-plugin-dynamic-base";
import { run } from "vite-plugin-run";
import vuetify from "vite-plugin-vuetify";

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
const normalizeUrlPathPrefix = (prefix) => {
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

const defineObj = {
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
   * Match the host django-vite renders into <script src=...>.
   * FQDNs (e.g. box.example.com) get mangled down to the mDNS form
   * (box.local) because the FQDN resolves via WAN DNS and most
   * consumer routers don't NAT-loopback that back to the LAN. The
   * raw hostname is kept too in case it's already a single label or
   * ends in .local. Loopback names included so curl / tooling that
   * hits 127.0.0.1 or localhost:9810 don't get blocked.
   */
  const rawHost = hostname().toLowerCase();
  const mDNSHost =
    rawHost.includes(".") && !rawHost.endsWith(".local")
      ? `${rawHost.split(".", 1)[0]}.local`
      : rawHost;
  /*
   * Mirror Django's ``_vite_dev_server_host``: explicit
   * ``VITE_HOST`` override, otherwise the mDNS-mangled hostname.
   * This is the name baked into the @vite/client's ``serverHost``
   * and ``directSocketHost`` strings, so it must be resolvable
   * from *every* browser that loads the page — not just the host.
   * Without setting ``server.hmr.host`` Vite falls back to
   * ``localhost`` whenever ``server.host`` is ``true``, which makes
   * LAN browsers connect to their own loopback and get
   * ERR_CONNECTION_REFUSED for HMR + module fetches.
   */
  const HMR_HOST = process.env.VITE_HOST?.toLowerCase() || mDNSHost;
  /*
   * Mirror Django's ``VITE_PORT``, the port django-vite renders into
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
          "127.0.0.1",
          "[::1]",
          HMR_HOST,
          "localhost",
          mDNSHost,
          rawHost,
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
   * Mirror ``allowedHosts`` into a CORS regex that accepts any
   * port so browser-side fetches from Django (or anything else on
   * the same hostname) work.
   */
  const reEscape = (s) =>
    s.replaceAll(/[$\(\)*+.?\[\\\]^\{\|\}]/gv, String.raw`\$&`);
  const CORS_ORIGIN = IS_DEV
    ? // eslint-disable-next-line security/detect-non-literal-regexp
      new RegExp(
        String.raw`^https?://(${ALLOWED_HOSTS.map((host) => reEscape(host)).join("|")})(?::\d+)?$`,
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
        input: path.resolve("./src/main.js"),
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
          run: ["../bin/build-choices.sh"],
          pattern: [
            "../codex/choices.py",
            "../codex/choices_to_json.py",
            "../bin/build-choices.sh",
          ],
        },
      ]),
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
      hmr: { host: HMR_HOST },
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
