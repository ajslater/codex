// @ts-check
import eslintPluginVue from "eslint-plugin-vue";
import eslintPluginVueScopedCSS from "eslint-plugin-vue-scoped-css";
import eslintPluginVuetify from "eslint-plugin-vuetify";
import { defineConfig } from "eslint/config";

import {
  CONFIGS,
  FLAT_RECOMMENDED,
  JS_PRESETS,
  PRETTIER_LAST,
} from "./eslint.config.base.js";
import frontendConfig, {
  TS_PARSER,
  TS_RULES,
  TS_SYNTAX_ONLY,
} from "./eslint.config.frontend.js";
import { WEB_JS_PRESETS } from "./eslint.config.web.js";

/** @import { Config } from "eslint/config" */

/** @type {string[]} */
export const VUE_FILES = ["**/*.vue"];

// Preset rules that clash with how Vue code is written, whatever the project.
// Choices a project makes, such as file name case or `unicorn/no-null`, belong
// in its own eslint.config.js.
/** @type {Config} */
const VUE_IDIOMS = {
  name: "devenv/vue-idioms",
  rules: {
    // Alphabetizing keys scrambles component options, Pinia option stores
    // (state, getters, actions) and route tables.
    "perfectionist/sort-objects": "off",
    // Its fix renames `props`, Vue's own word, to `properties`.
    "unicorn/name-replacements": "off",
    // The Options API, mixins and Pinia option stores use `this`.
    "unicorn/no-this-outside-of-class": "off",
  },
};

// `<script setup>` is the body of the component's setup function. These rules
// read it as the top of a module.
/** @type {Config} */
const VUE_SCRIPT_SETUP = {
  files: VUE_FILES,
  name: "devenv/vue-script-setup",
  rules: {
    // State declared there belongs to one component, and its functions set it.
    "unicorn/no-top-level-assignment-in-function": "off",
    // An await there makes the component async, and an async component renders
    // nothing without a <Suspense> around it.
    "unicorn/prefer-top-level-await": "off",
  },
};

/** @type {Config} */
const VUETIFY_CLASSES = {
  name: "devenv/vuetify-classes",
  rules: {
    // It takes any class named `error`, `success` or `red` for one of Vuetify
    // 2's, and its fix renames a component's own class away from its styles.
    "vuetify/no-deprecated-colors": "off",
  },
};

// Presets for single-file components, for `extends` after JS_PRESETS and
// WEB_JS_PRESETS. TypeScript presets go between those and these: they set a
// parser for every file, and Vue's has to win on .vue files.
/** @type {readonly (Config | Config[])[]} */
export const VUE_PRESETS = Object.freeze([
  eslintPluginVue.configs[FLAT_RECOMMENDED],
  eslintPluginVueScopedCSS.configs.all,
  // Loading the plugin needs a vuetify in the root's node_modules. bun installs
  // it there as the plugin's peer, apart from the one frontend/ builds with.
  eslintPluginVuetify.configs["flat/recommended-v4"],
  VUETIFY_CLASSES,
  VUE_IDIOMS, // after JS_PRESETS, which turn these rules on
  VUE_SCRIPT_SETUP, // its `files` keep it to .vue, since .ts files get these too
]);

/**
Lints components as TypeScript all through. vueConfig cannot: ESLint picks
rules by file name, which does not say whether a component's script is
JavaScript, so it gives every component only what changes nothing in one.
These are the rules that do. The core rules that tsc or a typescript-eslint
rule replaces go off, no-undef among them, and so do the imports tsc checks.

Spread it after vueConfig. A project that still has JavaScript components
gives it the globs of those that are TypeScript.
@param {string[]} [files]
@returns {Config[]}
*/
export function typescriptComponents(files = VUE_FILES) {
  return [{ files, name: "devenv/typescript-components", rules: TS_RULES }];
}

// Spread it after baseConfig and webConfig. It includes frontendConfig.
const vueConfig = defineConfig([
  ...frontendConfig,
  {
    ...CONFIGS.js,
    extends: [...JS_PRESETS, ...WEB_JS_PRESETS, TS_SYNTAX_ONLY, ...VUE_PRESETS],
    files: VUE_FILES,
    languageOptions: {
      ...CONFIGS.js.languageOptions,
      // By the script's `lang`. One without it is not in the map, and gets the
      // parser it would get without one.
      parserOptions: { parser: { ts: TS_PARSER } },
    },
    name: "devenv/vue",
  },
  {
    // Composables and stores. Their .js twins get no Vue rules.
    extends: /** @type {(Config | Config[])[]} */ (VUE_PRESETS),
    files: ["frontend/**/*.ts"],
    name: "devenv/vue-typescript",
  },
  {
    ...VUE_IDIOMS,
    // The stores, routes and mixins beside the components. A pattern ending in
    // `/**` applies to the files other configs lint and adds none.
    files: ["frontend/**"],
  },
  ...PRETTIER_LAST,
]);

export default vueConfig;
