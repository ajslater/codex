import eslintPluginVue from "eslint-plugin-vue";
import eslintPluginVueScopedCSS from "eslint-plugin-vue-scoped-css";
import { defineConfig } from "eslint/config";

import {
  CONFIGS,
  FLAT_RECOMMENDED,
  JS_PRESETS,
  PRETTIER_LAST,
} from "./eslint.config.base.js";
import { WEB_JS_PRESETS } from "./eslint.config.web.js";

export const VUE_FILES = ["**/*.vue"];

// Preset rules that clash with how Vue code is written, whatever the project.
// Choices a project makes, such as file name case or `unicorn/no-null`, belong
// in its own eslint.config.js.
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

// Presets for single-file components, for `extends` after JS_PRESETS and
// WEB_JS_PRESETS. A project's typescript-eslint presets go between those and
// these: they set a parser for every file, and Vue's has to win on .vue files.
export const VUE_PRESETS = Object.freeze([
  eslintPluginVue.configs[FLAT_RECOMMENDED],
  eslintPluginVueScopedCSS.configs.all,
  VUE_IDIOMS, // after JS_PRESETS, which turn these rules on
  VUE_SCRIPT_SETUP, // its `files` keep it to .vue where a project adds *.ts
]);

// Spread it after baseConfig and webConfig.
const vueConfig = defineConfig([
  {
    ...CONFIGS.js,
    extends: [...JS_PRESETS, ...WEB_JS_PRESETS, ...VUE_PRESETS],
    files: VUE_FILES,
    name: "devenv/vue",
  },
  {
    ...VUE_IDIOMS,
    // The stores, routes and mixins beside the components. A pattern ending in
    // `/**` applies to the files other configs lint and adds none: `*.ts` here
    // would have a project without a TypeScript parser lint its .ts files.
    files: ["frontend/**"],
  },
  ...PRETTIER_LAST,
]);

export default vueConfig;
