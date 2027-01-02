import eslintPluginVitest from "@vitest/eslint-plugin";
import { createNodeResolver } from "eslint-plugin-import-x";
import { defineConfig } from "eslint/config";
import path from "node:path";
import { fileURLToPath } from "node:url";

import baseConfig, { SHARED_RULES } from "./cfg/eslint.config.base.js";
import vueConfig, { VUE_FILES } from "./cfg/eslint.config.vue.js";
import webConfig, { browserFloor } from "./cfg/eslint.config.web.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

export default defineConfig([
  {
    name: "codexIgnores",
    ignores: [
      "codex/static_build/",
      "codex/static/",
      "codex/templates/*.html", // Handled by djlint
      "codex/templates/**/*.html", // Handled by djlint
      "codex/templates/pwa/serviceworker-register.js", // removes eslint-disable that it then complains about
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
    files: ["frontend/**/*.{js,vue}"],
    languageOptions: {
      globals: {
        // Injected by vite `define` in frontend/vite.config.js.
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
          extensions: [".js", ".json", ".vue"],
        }),
      ],
    },
  },
  {
    // Preset rules that clash with how this codebase is built.
    files: ["**/*.{js,vue}"],
    name: "codex/style",
    rules: {
      // `const { show: _show, ...query } = settings` strips keys on purpose.
      "no-unused-vars": ["error", { ignoreRestSiblings: true }],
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
    // Rules vueConfig added to .vue files that existing components break. They
    // are off for now: a follow-up fixes or waives them one rule at a time.
    files: VUE_FILES,
    name: "codex/vue-pending",
    rules: {
      "de-morgan/no-negated-conjunction": "off",
      "no-undef": "off",
      "no-useless-assignment": "off",
      "perfectionist/sort-array-includes": "off",
      "perfectionist/sort-imports": "off",
      "perfectionist/sort-modules": "off",
      "perfectionist/sort-named-imports": "off",
      "perfectionist/sort-sets": "off",
      "perfectionist/sort-switch-case": "off",
      "promise/always-return": "off",
      "promise/catch-or-return": "off",
      "promise/no-callback-in-promise": "off",
      "regexp/no-super-linear-backtracking": "off",
      "regexp/no-super-linear-move": "off",
      "regexp/prefer-named-capture-group": "off",
      "regexp/require-unicode-regexp": "off",
      "regexp/sort-character-class-elements": "off",
      "regexp/use-ignore-case": "off",
      "sonarjs/cognitive-complexity": "off",
      "sonarjs/no-inverted-boolean-check": "off",
      "sonarjs/no-nested-conditional": "off",
      "sonarjs/no-vue-mixins": "off",
      "sonarjs/super-linear-regex": "off",
      "sonarjs/void-use": "off",
      "unicorn/consistent-boolean-name": "off",
      "unicorn/consistent-existence-index-check": "off",
      "unicorn/consistent-function-scoping": "off",
      "unicorn/consistent-optional-chaining": "off",
      "unicorn/explicit-length-check": "off",
      "unicorn/no-array-callback-reference": "off",
      "unicorn/no-computed-property-existence-check": "off",
      "unicorn/no-confusing-array-splice": "off",
      "unicorn/no-declarations-before-early-exit": "off",
      "unicorn/no-for-loop": "off",
      "unicorn/no-immediate-mutation": "off",
      "unicorn/no-negated-array-predicate": "off",
      "unicorn/no-negated-condition": "off",
      "unicorn/no-new-array": "off",
      "unicorn/no-unnecessary-global-this": "off",
      "unicorn/no-unnecessary-parameters": "off",
      "unicorn/no-unreadable-for-of-expression": "off",
      "unicorn/no-useless-collection-argument": "off",
      "unicorn/no-useless-else": "off",
      "unicorn/no-useless-fallback-in-spread": "off",
      "unicorn/no-useless-spread": "off",
      "unicorn/no-useless-template-literals": "off",
      "unicorn/no-useless-undefined": "off",
      "unicorn/numeric-separators-style": "off",
      "unicorn/operator-assignment": "off",
      "unicorn/prefer-array-from-map": "off",
      "unicorn/prefer-at": "off",
      "unicorn/prefer-await": "off",
      "unicorn/prefer-combined-guards": "off",
      "unicorn/prefer-continue": "off",
      "unicorn/prefer-early-return": "off",
      "unicorn/prefer-global-number-constants": "off",
      "unicorn/prefer-includes-over-repeated-comparisons": "off",
      "unicorn/prefer-logical-operator-over-ternary": "off",
      "unicorn/prefer-number-coercion": "off",
      "unicorn/prefer-number-is-safe-integer": "off",
      "unicorn/prefer-number-properties": "off",
      "unicorn/prefer-object-iterable-methods": "off",
      "unicorn/prefer-query-selector": "off",
      "unicorn/prefer-simple-condition-first": "off",
      "unicorn/prefer-split-limit": "off",
      "unicorn/prefer-string-replace-all": "off",
      "unicorn/prefer-structured-clone": "off",
      "unicorn/prefer-switch": "off",
      "unicorn/prefer-ternary": "off",
      "unicorn/require-array-sort-compare": "off",
      "unicorn/require-css-escape": "off",
      "unicorn/switch-case-braces": "off",
    },
  },
  /*
   * Holds browser code to the oldest browsers in .browserslistrc. The rule that
   * matters most bans the RegExp `v` flag while the floor lacks it: the bundler
   * turns each `v` literal into a RegExp() call that throws on older Safari,
   * several of them at startup, so the app never loads. Use `u`.
   */
  ...browserFloor(["codex/templates/**/*.js", "frontend/src/**/*.{js,vue}"]),
  {
    files: ["frontend/tests/**/*.js"],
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
