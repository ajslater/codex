import eslintPluginVitest from "@vitest/eslint-plugin";
import { createNodeResolver } from "eslint-plugin-import-x";
import { defineConfig } from "eslint/config";
import path from "node:path";
import { fileURLToPath } from "node:url";

import baseConfig, { SHARED_RULES } from "./cfg/eslint.config.base.js";
import vueConfig, { typescriptComponents } from "./cfg/eslint.config.vue.js";
import webConfig, { browserFloor } from "./cfg/eslint.config.web.js";
import { LEGACY_JS } from "./frontend/legacy-js.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// `const { show: _show, ...query } = settings` strips keys on purpose.
const UNUSED_VARS = ["error", { ignoreRestSiblings: true }];

export default defineConfig([
  {
    name: "codexIgnores",
    ignores: [
      "codex/static_build/",
      "codex/static/",
      "codex/templates/*.html", // Handled by djlint
      "codex/templates/**/*.html", // Handled by djlint
      "codex/templates/pwa/serviceworker-register.js", // removes eslint-disable that it then complains about
      "frontend/src/choices/*.d.json.ts", // Made by make build-choices
      "tasks",
      // Manual SSO test harness: authentik blueprints need flow-style
      // custom tags (!Find [...]) and compose needs healthcheck arrays,
      // both of which the yml plugin's block-style rules reject.
      "test-proxy/",
      // "frontend",
    ],
  },
  ...baseConfig,
  ...webConfig,
  ...vueConfig,
  {
    files: ["frontend/**/*.{js,ts,vue}"],
    languageOptions: {
      globals: {
        // Injected by vite `define` in frontend/vite.config.ts.
        CODEX_PACKAGE_VERSION: "readonly",
      },
    },
    rules: {
      ...SHARED_RULES,
      "no-console": [
        "warn",
        { allow: ["clear", "debug", "info", "warn", "error"] },
      ],
      "no-secrets/no-secrets": [
        "error",
        {
          ignoreContent: [
            "notify_groups_changed",
            "notify_failed_imports_changed",
            "ForceUpdateConfirmDialog",
          ],
        },
      ],
    },
    settings: {
      // import-x reads only `import-x/*` settings; the old `import/resolver`
      // block named an `alias` resolver that was never installed.
      "import-x/resolver-next": [
        createNodeResolver({
          alias: { "@": [path.resolve(__dirname, "frontend/src")] },
          extensions: [".js", ".json", ".ts", ".vue"],
        }),
      ],
    },
  },
  {
    // Preset rules that clash with how this codebase is built.
    files: ["**/*.{js,ts,vue}"],
    name: "codex/style",
    rules: {
      // Alphabetizing keys would scramble Pinia option stores
      // (state/getters/actions), route tables and the choices maps.
      "perfectionist/sort-objects": "off",
      // The existing style uses `params`, `str`, `e`, `rel` and friends.
      "unicorn/name-replacements": "off",
      // Nulls come from the JSON API and the database and are meaningful.
      "unicorn/no-null": "off",
      // A default applies only to undefined, so it is no substitute for
      // `items || []` or `applied ?? {}` where the value may be null.
      "unicorn/prefer-default-parameters": [
        "error",
        { checkFallbackExpressions: false },
      ],
      // Vue Options API mixins and Pinia option stores use `this`.
      "unicorn/no-this-outside-of-class": "off",
      // Application wiring: app.use(), axios interceptors, vi.mock().
      "unicorn/no-top-level-side-effects": "off",
      // Duplicates no-unused-vars without an ignoreRestSiblings option.
      "sonarjs/no-unused-vars": "off",
      // The code mixes one-line `/** x */` and starred three-line block
      // comments. Both modes of this rule's autofix mangle one of them
      // (dropping the ` * ` gutter or leaving `/* * X */`), the same reason
      // the base config turns off @stylistic/multiline-comment-style.
      "unicorn/single-line-block-comment-style": "off",
    },
  },
  {
    files: ["**/*.{js,vue}"],
    name: "codex/unused-vars",
    rules: { "no-unused-vars": UNUSED_VARS },
  },
  {
    files: ["**/*.ts"],
    name: "codex/typescript-unused-vars",
    rules: { "@typescript-eslint/no-unused-vars": UNUSED_VARS },
  },
  {
    // Preset rules that clash with Options API components.
    files: ["**/*.vue"],
    name: "codex/vue-style",
    rules: {
      // The components share code through mixins; there are no composables
      // to move to until they leave the Options API.
      "sonarjs/no-vue-mixins": "off",
      // A bare `void this.version` read makes a computed depend on a value.
      "sonarjs/void-use": "off",
    },
  },
  /*
   * The move to TypeScript: a file under frontend/src is TypeScript unless
   * LEGACY_JS lists it. After the style blocks, which turn a core rule on that
   * these components get from typescript-eslint.
   */
  {
    extends: typescriptComponents(),
    files: ["frontend/src/**/*.vue"],
    ignores: LEGACY_JS,
    name: "codex/typescript-components",
    rules: {
      "@typescript-eslint/no-unused-vars": UNUSED_VARS,
      "vue/block-lang": ["error", { script: { lang: "ts" } }],
    },
  },
  {
    files: ["frontend/src/**/*.{cjs,js,jsx,mjs}"],
    ignores: LEGACY_JS,
    name: "codex/no-new-javascript",
    rules: {
      "no-restricted-syntax": [
        "error",
        {
          message: "New files under frontend/src are TypeScript: use .ts.",
          selector: "Program",
        },
      ],
    },
  },
  /*
   * Holds browser code to the oldest browsers in .browserslistrc. The rule that
   * matters most bans the RegExp `v` flag while the floor lacks it: the bundler
   * turns each `v` literal into a RegExp() call that throws on older Safari,
   * several of them at startup, so the app never loads. Use `u`.
   */
  ...browserFloor(["codex/templates/**/*.js", "frontend/src/**/*.{js,ts,vue}"]),
  {
    files: ["frontend/tests/**/*.{js,ts}"],
    name: "codex/tests-style",
    rules: {
      // Tests stub globals (fetch, matchMedia, ...) on purpose.
      "unicorn/no-global-object-property-assignment": "off",
    },
  },
  {
    files: ["eslint.config.js"],
    rules: {
      "no-secrets/no-secrets": "off",
    },
  },
  {
    files: ["frontend/src/choices/browser-map.json"],
    rules: { "json/no-empty-keys": "off" },
  },
  { files: ["frontend/tests/**"], ...eslintPluginVitest.configs.recommended },
  {
    files: ["tests/files/comicbox.update.yaml"],
    rules: {
      "yml/no-empty-mapping-value": "off",
    },
  },
]);
