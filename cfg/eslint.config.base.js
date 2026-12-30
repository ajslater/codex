import eslintPluginComments from "@eslint-community/eslint-plugin-eslint-comments/configs";
import eslintJs from "@eslint/js";
import eslintJson from "@eslint/json";
import markdown from "@eslint/markdown";
import eslintPluginStylistic from "@stylistic/eslint-plugin";
import eslintConfigPrettier from "eslint-config-prettier";
import eslintPluginCompat from "eslint-plugin-compat";
import eslintPluginDeMorgan from "eslint-plugin-de-morgan";
import eslintPluginDepend from "eslint-plugin-depend";
import eslintPluginEsX from "eslint-plugin-es-x";
import eslintPluginHtml from "eslint-plugin-html";
import eslintPluginImport from "eslint-plugin-import-x";
import eslintPluginMath from "eslint-plugin-math";
import eslintPluginNoSecrets from "eslint-plugin-no-secrets";
import eslintPluginNoUnsanitized from "eslint-plugin-no-unsanitized";
import eslintPluginNoUseExtendNative from "eslint-plugin-no-use-extend-native";
import eslintPluginPerfectionist from "eslint-plugin-perfectionist";
import eslintPluginPrettierRecommended from "eslint-plugin-prettier/recommended";
import eslintPluginPromise from "eslint-plugin-promise";
import eslintPluginRegexp from "eslint-plugin-regexp";
import eslintPluginSecurity from "eslint-plugin-security";
import eslintPluginSonarjs from "eslint-plugin-sonarjs";
import eslintPluginToml from "eslint-plugin-toml";
import eslintPluginUnicorn from "eslint-plugin-unicorn";
import eslintPluginYml from "eslint-plugin-yml";
import { defineConfig } from "eslint/config";
import globals from "globals";
import { createRequire } from "node:module";

import { QUERIES, supports } from "./browser-floor.js";

export const FLAT_RECOMMENDED = "flat/recommended";

export const SHARED_RULES = {
  "@stylistic/multiline-comment-style": "off",
  "max-params": ["warn", 4],
  "no-console": "warn",
  "no-debugger": "warn",
  "no-secrets/no-secrets": "error",
  "security/detect-object-injection": "off",
  // Duplicates core no-unused-vars, which has the options worth configuring.
  "sonarjs/no-unused-vars": "off",
  // Unicorn's twin of @stylistic/multiline-comment-style. Both of its autofix
  // modes mangle one-line `/** x */` or starred multi-line block comments.
  "unicorn/single-line-block-comment-style": "off",
};

// Presets for JavaScript. Each becomes its own flat-config entry through
// defineConfig's `extends`, so every preset's rules, plugins and
// languageOptions survive. Spreading them into one object made the last spread
// win and silently discarded everything but SHARED_RULES. `extends` also throws
// on an undefined entry, so a preset name that does not exist fails loudly.
export const JS_PRESETS = Object.freeze([
  eslintJs.configs.recommended,
  eslintPluginComments.recommended,
  eslintPluginCompat.configs[FLAT_RECOMMENDED],
  eslintPluginDeMorgan.configs.recommended,
  eslintPluginDepend.configs[FLAT_RECOMMENDED],
  eslintPluginImport.flatConfigs.recommended, // no `all` preset exists
  eslintPluginMath.configs.recommended,
  eslintPluginNoUnsanitized.configs.recommended,
  eslintPluginPerfectionist.configs["recommended-natural"],
  eslintPluginPromise.configs[FLAT_RECOMMENDED], // no `flat/all` preset exists
  eslintPluginRegexp.configs.all,
  eslintPluginSonarjs.configs.recommended, // no `all` preset exists
  eslintPluginUnicorn.configs.recommended, // `all` adds the opinionated tail
]);

export const CONFIGS = Object.freeze({
  js: {
    extends: JS_PRESETS,
    languageOptions: {
      ecmaVersion: "latest",
    },
    name: "devenv/js",
    rules: {
      ...SHARED_RULES,
    },
  },
});

// @eslint/markdown's processor replaces a Markdown file with its fenced code
// blocks, so with the processor alone the markdown/* rules never see the
// file (docs/processors/markdown.md suggests two ESLint runs instead).
// Returning the whole file as the first block makes ESLint lint the file
// itself, with this config, and then the blocks. ESLint lints a bare-string
// block as the parent file on purpose ("Keep the legacy behavior" in
// lib/linter/linter.js); eslint-plugin-mdx and antfu/eslint-config rely on
// the same mechanism.
const codeBlocks = markdown.processors.markdown;
export const markdownAndCodeBlocks = {
  meta: { name: "devenv/markdown-and-code-blocks", version: "1.0.0" },
  postprocess: ([fileMessages, ...blockMessages], filename) => [
    ...fileMessages,
    ...codeBlocks.postprocess(blockMessages, filename),
  ],
  preprocess: (text, filename) => [
    text,
    ...codeBlocks.preprocess(text, filename),
  ],
  supportsAutofix: true,
};

export const MARKDOWN_CONFIGS = [
  {
    extends: ["markdown/recommended"],
    files: ["**/*.md"],
    // GitHub-Flavored Markdown: tables, autolinks, task lists. Also required
    // by no-bare-urls and table-column-count, which are GFM-only in 9.0.
    // Known upstream crash (eslint/markdown#619, #710): "Custom getLoc()
    // method must be implemented in the subclass", with no file name, means
    // some Markdown file has `<www.…>` or a URL, www host or email inside
    // brackets that are not a link, such as `[https://…]`. --fix also hits it
    // on a bare www host, which no-bare-urls rewrites to `<www.…>`. Write a
    // full link or `<https://…>` instead.
    language: "markdown/gfm",
    languageOptions: { frontmatter: "yaml" },
    // The whole-file pass sees `<!-- eslint-disable-next-line ... -->`
    // comments meant for the code block that follows and would report them
    // unused; --fix would then delete them.
    linterOptions: { reportUnusedDisableDirectives: "off" },
    name: "devenv/markdown",
    plugins: { markdown },
    processor: markdownAndCodeBlocks,
    rules: {
      // remark-preset-lint-markdown-style-guide enforced both of these.
      "markdown/no-bare-urls": "error",
      // Changelogs repeat section headings like `### ✨ Added` under every
      // version, so only flag a repeat among headings with the same parent.
      "markdown/no-duplicate-headings": ["error", { checkSiblingsOnly: true }],
      // `> [!NOTE]` and its kin are GitHub alerts, not label references.
      // GitHub renders them, and since devenv 0.3.2 so does Zensical:
      // pymdownx.quotes.callouts turns them into admonitions.
      "markdown/no-missing-label-refs": [
        "error",
        {
          allowLabels: ["!NOTE", "!TIP", "!IMPORTANT", "!WARNING", "!CAUTION"],
        },
      ],
    },
  },
  {
    // Fenced js blocks become virtual files such as README.md/1_0.js. Doc
    // snippets are fragments, so relax what @eslint/markdown's processor
    // preset relaxes, plus no-console.
    files: ["**/*.md/*.js"],
    languageOptions: {
      parserOptions: { ecmaFeatures: { impliedStrict: true } },
    },
    name: "devenv/markdown-code-blocks",
    rules: {
      "eol-last": "off",
      "no-console": "off",
      "no-undef": "off",
      "no-unused-expressions": "off",
      "no-unused-vars": "off",
      "padded-blocks": "off",
      strict: "off",
      "unicode-bom": "off",
    },
  },
];

// es-x checks a prototype method only where it can infer the receiver's type,
// so `list.toSorted()` on a parameter passes. This setting makes it go by the
// method's name alone. It is for names nothing else uses: on `map`, `toArray`
// or `toHex` it would report arrays and libraries.
const BY_NAME = ["error", { aggressive: true }];

// APIs newer than some browser we have supported, and the rules that follow
// them across the floor. While the floor lacks the API its `forbid` rules apply
// and its `prefer` rules, whose fixes introduce it, are off; once the floor has
// it, the reverse. `feature` is its key in @mdn/browser-compat-data; methods
// that shipped together share the row of one of them. Rows without `forbid`
// have no es-x rule, since es-x knows only ECMAScript. Not exhaustive: add a
// row when a rule starts recommending a newer API or a page breaks on one.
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

// Holds browser code to the floor in .browserslistrc. Give it the globs of the
// files a browser runs, .vue included, and spread the result after baseConfig,
// whose presets turn every `prefer` rule on. The base config leaves it out
// because Node scripts may use newer APIs.
export function browserFloor(files) {
  // Several megabytes, so only a project that has browser code loads it.
  const data = createRequire(import.meta.url)("@mdn/browser-compat-data");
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

// A key MDN does not have must fail loudly: skipping its row would leave the
// API unchecked.
function mdnSupport(data, feature) {
  let node = data;
  for (const key of feature.split(".")) {
    node = node?.[key];
  }
  if (!node?.__compat) {
    throw new Error(
      `@mdn/browser-compat-data has no "${feature}"; fix FLOOR_APIS in devenv's copy/node_root/cfg/eslint.config.base.js`,
    );
  }
  return node.__compat.support;
}

// unicorn/no-top-level-side-effects reports `export default <call>`.
const baseConfig = defineConfig([
  {
    ignores: [
      // Unlike a .gitignore line, an ESLint pattern is anchored at the project
      // root: "dist/" ignores dist/ but lints frontend/dist/. Tool output can
      // land in any subproject, so it takes "**/". The last four are root-level
      // state; deeper down, tasks/ and typings/ can be real source directories.
      "**/*.min.css",
      "**/*.min.js",
      "**/*~",
      "**/.*cache/",
      "**/.eslintcache",
      "**/.venv/",
      "**/__pycache__/",
      "**/bun.lock",
      "**/coverage/",
      "**/dist/",
      "**/htmlcov/",
      "**/node_modules/",
      "**/test-results/",
      "**/uv.lock",
      ".claude",
      ".git/",
      "site/",
      "tasks/",
      "typings/",
    ],
    name: "globalIgnores",
  },
  eslintPluginNoUseExtendNative.configs.recommended,
  eslintPluginSecurity.configs.recommended,
  {
    // @stylistic rules only understand JavaScript. Unscoped, configs.all also
    // runs them on Markdown and JSON, whose SourceCode has no
    // getAllComments(); since 6.1.0 multiline-comment-style calls it as soon
    // as it starts and crashes ESLint. HTML stays for its inline scripts.
    ...eslintPluginStylistic.configs.all,
    files: ["**/*.js", "**/*.html"],
    name: "devenv/stylistic",
  },
  eslintPluginPrettierRecommended,
  {
    languageOptions: {
      globals: {
        ...globals.node,
      },
    },
    linterOptions: {
      reportUnusedDisableDirectives: "warn",
    },
    plugins: {
      "no-secrets": eslintPluginNoSecrets,
    },
    rules: {
      "prettier/prettier": "warn",
    },
  },
  {
    files: ["**/*.html"],
    plugins: { html: eslintPluginHtml },
  },
  {
    files: ["**/*.js"],
    ...CONFIGS.js,
  },
  {
    files: ["**/eslint.config*.js"],
    name: "devenv/eslint-config-files",
    rules: {
      // Plugin modules export `configs` both as a property of the default
      // export and by name; reading it off the default export is their
      // documented usage.
      "import-x/no-named-as-default-member": "off",
    },
  },
  {
    files: ["**/*.json"],
    plugins: {
      json: eslintJson,
    },
    ...eslintJson.configs.recommended,
    language: "json/json",
  },
  {
    files: ["**/package.json"],
    plugins: { depend: eslintPluginDepend },
    rules: {
      "depend/ban-dependencies": "error",
    },
  },
  ...MARKDOWN_CONFIGS,
  ...eslintPluginToml.configs.recommended,
  {
    files: ["**/*.toml"],
    rules: {
      "prettier/prettier": ["error", { parser: "toml" }],
    },
  },
  ...eslintPluginYml.configs.standard,
  ...eslintPluginYml.configs.prettier,
  {
    files: ["**/*.yaml", "**/*.yml"],
    rules: {
      "prettier/prettier": ["error", { parser: "yaml" }],
    },
  },
  {
    files: ["**/certbot.yaml", "**/compose*.yaml", "**/.*_treestamps.yaml"],
    rules: {
      "yml/no-empty-mapping-value": "off",
    },
  },
  eslintConfigPrettier, // Best if last
  {
    // eslint-config-prettier turns off the stylistic rules Prettier owns, but
    // only those it knows. configs.all turns on every rule a new
    // @stylistic/eslint-plugin release adds; tests/test_eslint_stylistic.py
    // fails until each one is either kept or turned off here.
    name: "devenv/prettier-owns-stylistic",
    rules: {
      // Added in @stylistic 6.0.0 and unknown to eslint-config-prettier
      // 10.1.8. It reports the line break Prettier puts between a wrapped last
      // argument's trailing comma and the `)`, and Prettier undoes its fix.
      "@stylistic/list-style": "off",
    },
  },
]);

export default baseConfig;
