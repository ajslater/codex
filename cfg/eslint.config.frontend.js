// @ts-check
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

import {
  CONFIGS,
  JS_PRESETS,
  PRETTIER_LAST,
  SHARED_RULES,
} from "./eslint.config.base.js";
import { WEB_JS_PRESETS } from "./eslint.config.web.js";

/**
@import { Linter } from "eslint"
@import { Config } from "eslint/config"
*/

/** @type {string[]} */
export const TS_FILES = ["**/*.ts"];

/** @type {Linter.Parser} */
export const TS_PARSER = tseslint.parser;

// tsc checks these, and import-x cannot follow an import alias or a .vue
// module without a TypeScript resolver.
/** @type {Config} */
const IMPORTS_LEFT_TO_TSC = {
  name: "devenv/imports-left-to-tsc",
  rules: {
    "import-x/default": "off",
    "import-x/named": "off",
    "import-x/namespace": "off",
    "import-x/no-named-as-default-member": "off",
    "import-x/no-unresolved": "off",
  },
};

// Presets for TypeScript, for `extends` after JS_PRESETS and WEB_JS_PRESETS.
// They set typescript-eslint's parser for every file they are extended onto.
//
// Only the presets that need no type information. The others build a TypeScript
// program, which eslint_d would keep in its daemon, and with TypeScript 7.1 they
// report the wrong positions in .vue files (typescript-eslint issue 13375).
/** @type {readonly Config[]} */
export const TS_PRESETS = Object.freeze([
  ...tseslint.configs.recommended,
  IMPORTS_LEFT_TO_TSC, // after JS_PRESETS, which turn these rules on
]);

// Rules of the recommended preset that report plain JavaScript too. The rest
// report only syntax that JavaScript does not have.
const READS_JAVASCRIPT = new Set([
  "@typescript-eslint/ban-ts-comment",
  "@typescript-eslint/no-array-constructor",
  "@typescript-eslint/no-require-imports",
  "@typescript-eslint/no-this-alias",
  "@typescript-eslint/no-unused-expressions",
  "@typescript-eslint/no-unused-vars",
  "@typescript-eslint/triple-slash-reference",
]);

// Every rule TS_PRESETS set, the core rules they turn off included.
// typescript-eslint limits those to *.ts, where no component would get them.
/** @type {Readonly<Linter.RulesRecord>} */
export const TS_RULES = Object.freeze(
  Object.assign({}, ...TS_PRESETS.map(({ rules }) => rules)),
);

// The part of TS_PRESETS that changes nothing in JavaScript, for files that may
// hold either language. It sets no parser.
/** @type {Readonly<Config>} */
export const TS_SYNTAX_ONLY = Object.freeze({
  name: "devenv/typescript-syntax-only",
  plugins: { "@typescript-eslint": tseslint.plugin },
  rules: Object.fromEntries(
    Object.entries(TS_RULES).filter(
      ([rule]) =>
        rule.startsWith("@typescript-eslint/") && !READS_JAVASCRIPT.has(rule),
    ),
  ),
});

// Spread it after baseConfig and webConfig. vueConfig includes it.
const frontendConfig = defineConfig([
  {
    // The api_types feature generates it. A disable comment in the file would
    // not do: three rules report the comment itself.
    ignores: ["frontend/src/api-schema.ts"],
    name: "devenv/generated-api-types",
  },
  {
    ...CONFIGS.js,
    extends: [...JS_PRESETS, ...WEB_JS_PRESETS, ...TS_PRESETS],
    files: TS_FILES,
    name: "devenv/typescript",
    rules: { ...SHARED_RULES },
  },
  {
    // TypeScript reads comments and trailing commas in them.
    files: ["**/tsconfig*.json"],
    language: "json/jsonc",
    name: "devenv/tsconfig",
  },
  ...PRETTIER_LAST,
]);

export default frontendConfig;
