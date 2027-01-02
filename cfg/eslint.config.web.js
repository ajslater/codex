// @ts-check
import eslintPluginStylistic from "@stylistic/eslint-plugin";
import eslintPluginCompat from "eslint-plugin-compat";
import eslintPluginEsX from "eslint-plugin-es-x";
import eslintPluginHtml from "eslint-plugin-html";
import eslintPluginNoUnsanitized from "eslint-plugin-no-unsanitized";
import eslintPluginRegexp from "eslint-plugin-regexp";
import eslintPluginUnicorn from "eslint-plugin-unicorn";
import { defineConfig } from "eslint/config";
import { createRequire } from "node:module";

import { QUERIES, supports } from "./browser-floor.js";
import { FLAT_RECOMMENDED, PRETTIER_LAST } from "./eslint.config.base.js";

/**
@import { Identifier, SupportBlock } from "@mdn/browser-compat-data"
@import { ESLint, Linter } from "eslint"
@import { Config } from "eslint/config"
*/

// Presets for JavaScript that a browser runs, for `extends` beside the base
// config's JS_PRESETS. compat's also declares the browser's globals.
/** @type {readonly Config[]} */
export const WEB_JS_PRESETS = Object.freeze([
  eslintPluginCompat.configs[FLAT_RECOMMENDED],
  eslintPluginNoUnsanitized.configs.recommended,
]);

// es-x checks a prototype method only where it can infer the receiver's type,
// so `list.toSorted()` on a parameter passes. This setting makes it go by the
// method's name alone. It is for names nothing else uses: on `map`, `toArray`
// or `toHex` it would report arrays and libraries.
/** @type {Linter.RuleEntry} */
const BY_NAME = ["error", { aggressive: true }];

// APIs newer than some browser we have supported, and the rules that follow
// them across the floor. While the floor lacks the API its `forbid` rules apply
// and its `prefer` rules, whose fixes introduce it, are off; once the floor has
// it, the reverse. `feature` is its key in @mdn/browser-compat-data; methods
// that shipped together share the row of one of them. Rows without `forbid`
// have no es-x rule, since es-x knows only ECMAScript. Not exhaustive: add a
// row when a rule starts recommending a newer API or a page breaks on one.
/** @type {{ feature: string, forbid?: Linter.RulesRecord, prefer?: string[] }[]} */
const FLOOR_APIS = [
  {
    feature: "javascript.builtins.Array.toSorted",
    forbid: {
      "es-x/no-array-prototype-toreversed": BY_NAME,
      "es-x/no-array-prototype-tosorted": BY_NAME,
      "es-x/no-array-prototype-tospliced": BY_NAME,
    },
    prefer: [
      "unicorn/no-array-reverse",
      "unicorn/no-array-sort",
      "unicorn/no-array-splice",
    ],
  },
  {
    feature: "javascript.builtins.Array.fromAsync",
    forbid: { "es-x/no-array-fromasync": "error" },
    prefer: ["unicorn/prefer-array-from-async"],
  },
  {
    feature: "api.AbortSignal.timeout_static",
    prefer: ["unicorn/prefer-abort-signal-timeout"],
  },
  {
    feature: "javascript.builtins.Intl.DurationFormat",
    forbid: { "es-x/no-intl-durationformat": "error" },
  },
  {
    feature: "javascript.builtins.RegExp.unicodeSets",
    forbid: { "es-x/no-regexp-v-flag": "error" },
    prefer: ["regexp/require-unicode-sets-regexp"],
  },
  {
    feature: "javascript.builtins.Set.union",
    forbid: {
      "es-x/no-set-prototype-difference": BY_NAME,
      "es-x/no-set-prototype-intersection": BY_NAME,
      "es-x/no-set-prototype-isdisjointfrom": BY_NAME,
      "es-x/no-set-prototype-issubsetof": BY_NAME,
      "es-x/no-set-prototype-issupersetof": BY_NAME,
      "es-x/no-set-prototype-symmetricdifference": BY_NAME,
      "es-x/no-set-prototype-union": BY_NAME,
    },
    prefer: ["unicorn/prefer-set-methods"],
  },
  {
    feature: "api.URL.canParse_static",
    prefer: ["unicorn/prefer-url-can-parse"],
  },
  {
    feature: "api.Response.json_static",
    prefer: ["unicorn/prefer-response-static-json"],
  },
  {
    feature: "javascript.builtins.Promise.withResolvers",
    forbid: { "es-x/no-promise-withresolvers": "error" },
    prefer: ["unicorn/prefer-promise-with-resolvers"],
  },
  {
    feature: "javascript.builtins.Object.groupBy",
    forbid: {
      "es-x/no-map-groupby": "error",
      "es-x/no-object-groupby": "error",
    },
    prefer: ["unicorn/prefer-group-by"],
  },
  {
    feature: "api.AbortSignal.any_static",
    prefer: ["unicorn/prefer-abort-signal-any"],
  },
  {
    feature: "api.Element.getHTML",
    prefer: ["unicorn/prefer-dom-node-html-methods"],
  },
  {
    feature: "javascript.builtins.Promise.try",
    forbid: { "es-x/no-promise-try": "error" },
    prefer: ["unicorn/prefer-promise-try"],
  },
  {
    feature: "javascript.builtins.RegExp.escape",
    forbid: { "es-x/no-regexp-escape": "error" },
  },
  {
    // eslint-disable-next-line no-secrets/no-secrets -- an MDN key
    feature: "javascript.builtins.Uint8Array.fromBase64",
    forbid: {
      "es-x/no-uint8array-frombase64": "error",
      "es-x/no-uint8array-fromhex": "error",
      "es-x/no-uint8array-prototype-setfrombase64": BY_NAME,
      "es-x/no-uint8array-prototype-setfromhex": BY_NAME,
      "es-x/no-uint8array-prototype-tobase64": "error",
      "es-x/no-uint8array-prototype-tohex": "error",
    },
  },
  {
    feature: "javascript.builtins.Iterator.map",
    forbid: {
      "es-x/no-iterator": "error",
      "es-x/no-iterator-prototype-drop": "error",
      "es-x/no-iterator-prototype-every": "error",
      "es-x/no-iterator-prototype-filter": "error",
      "es-x/no-iterator-prototype-find": "error",
      "es-x/no-iterator-prototype-flatmap": "error",
      "es-x/no-iterator-prototype-foreach": "error",
      "es-x/no-iterator-prototype-map": "error",
      "es-x/no-iterator-prototype-reduce": "error",
      "es-x/no-iterator-prototype-some": "error",
      "es-x/no-iterator-prototype-take": "error",
      "es-x/no-iterator-prototype-toarray": "error",
    },
    prefer: [
      "unicorn/prefer-iterator-helpers",
      "unicorn/prefer-iterator-to-array",
      "unicorn/prefer-iterator-to-array-at-end",
    ],
  },
  {
    feature: "javascript.builtins.Iterator.zip",
    forbid: {
      "es-x/no-iterator-zip": "error",
      "es-x/no-iterator-zipkeyed": "error",
    },
    prefer: ["unicorn/prefer-iterator-zip"],
  },
  {
    // eslint-disable-next-line no-secrets/no-secrets -- an MDN key
    feature: "javascript.builtins.Map.getOrInsertComputed",
    forbid: {
      "es-x/no-map-prototype-getorinsert": BY_NAME,
      "es-x/no-map-prototype-getorinsertcomputed": BY_NAME,
      // By name these would report every call the Map rules do, twice.
      "es-x/no-weakmap-prototype-getorinsert": "error",
      "es-x/no-weakmap-prototype-getorinsertcomputed": "error",
    },
    prefer: ["unicorn/prefer-get-or-insert-computed"],
  },
  {
    feature: "javascript.builtins.Temporal",
    forbid: {
      "es-x/no-date-prototype-totemporalinstant": BY_NAME,
      "es-x/no-temporal": "error",
    },
    prefer: ["unicorn/prefer-temporal-conversion"],
  },
  {
    feature: "javascript.builtins.Math.sumPrecise",
    forbid: { "es-x/no-math-sumprecise": "error" },
  },
];

/**
Holds browser code to the floor in .browserslistrc. Give it the globs of the
files a browser runs, .vue included, and spread the result after baseConfig,
whose presets turn every `prefer` rule on. webConfig leaves it out because
Node scripts may use newer APIs.
@param {string[]} files
@returns {Config[]}
*/
export function browserFloor(files) {
  // Several megabytes, so only a project that has browser code loads it.
  /** @type {Identifier} */
  const data = createRequire(import.meta.url)("@mdn/browser-compat-data");
  /** @type {Linter.RulesRecord} */
  const rules = { "compat/compat": "error" };
  for (const { feature, forbid = {}, prefer = [] } of FLOOR_APIS) {
    const isAllowed = supports(mdnSupport(data, feature));
    for (const [rule, setting] of Object.entries(forbid)) {
      rules[rule] = isAllowed ? "off" : setting;
    }
    for (const rule of prefer) {
      rules[rule] = isAllowed ? "error" : "off";
    }
  }
  return [
    {
      files,
      name: "devenv/browser-floor",
      plugins: {
        // The preset registers another object than the module's default export,
        // and ESLint refuses two plugins under one name.
        ...eslintPluginCompat.configs[FLAT_RECOMMENDED].plugins,
        "es-x": eslintPluginEsX,
        regexp: eslintPluginRegexp,
        unicorn: eslintPluginUnicorn,
      },
      rules,
      // compat finds .browserslistrc by itself. Repeating the floor here puts it
      // in the config that ESLint hashes, so --cache drops its results when the
      // floor moves.
      settings: { targets: QUERIES },
    },
  ];
}

/**
A key MDN does not have must fail loudly: skipping its row would leave the
API unchecked.
@param {Identifier} data
@param {string} feature
@returns {SupportBlock}
*/
function mdnSupport(data, feature) {
  /** @type {Identifier | undefined} */
  let node = data;
  for (const key of feature.split(".")) {
    node = node?.[key];
  }
  if (!node?.__compat) {
    throw new Error(
      `@mdn/browser-compat-data has no "${feature}"; fix FLOOR_APIS in devenv's copy/web/cfg/eslint.config.web.js`,
    );
  }
  return node.__compat.support;
}

// Spread it after baseConfig.
const webConfig = defineConfig([
  {
    // The scripts in HTML files, which the base config does not lint.
    ...eslintPluginStylistic.configs.all,
    files: ["**/*.html"],
    name: "devenv/stylistic-html",
  },
  {
    files: ["**/*.html"],
    plugins: { html: /** @type {ESLint.Plugin} */ (eslintPluginHtml) },
  },
  {
    extends: /** @type {Config[]} */ (WEB_JS_PRESETS),
    files: ["**/*.js"],
    name: "devenv/web-js",
  },
  ...PRETTIER_LAST,
]);

export default webConfig;
