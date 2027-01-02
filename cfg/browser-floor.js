// The one reader of the browser floor in .browserslistrc. browserFloor() in
// eslint.config.web.js and a Vite config's build.target both follow it. It
// imports only node: built-ins, so a Vite config in frontend/ can load it
// without the root's node_modules.
//
// No @ts-check line, unlike the ESLint configs: a frontend's own tsc reads this
// file through its Vite config, and may not find the types named below.
import { readFileSync } from "node:fs";

/** @import { BrowserName, SimpleSupportStatement, SupportBlock } from "@mdn/browser-compat-data" */

/** @typedef {{ mdn: BrowserName, vite: string }} Engine */

/**
Versions by MDN browser id. In a comment of its own: after Engine's, in one
comment, TypeScript 7 does not see it.
@typedef {Partial<Record<BrowserName, string>>} Floor
*/

/**
A pattern whose named groups take part in every match.
@template {string} Names
@typedef {{ exec(text: string): { groups: Record<Names, string> } | null }} NamedPattern
*/

const RC_FILE = new URL("../.browserslistrc", import.meta.url);

// What MDN's data and Vite call each browser, by lowercase browserslist name.
/** @type {Engine} */
const IOS = { mdn: "safari_ios", vite: "ios" };
/** @type {Partial<Record<string, Engine>>} */
const ENGINES = {
  chrome: { mdn: "chrome", vite: "chrome" },
  edge: { mdn: "edge", vite: "edge" },
  firefox: { mdn: "firefox", vite: "firefox" },
  ios: IOS,
  ios_saf: IOS,
  safari: { mdn: "safari", vite: "safari" },
};

const QUERY = /** @type {NamedPattern<"name" | "version">} */ (
  /^(?<name>\w+)\s*>=\s*(?<version>\d+\.\d+|\d+)$/v
);

// MDN's version_added is a version, "≤" and a version, "preview" or false.
const RELEASE = /** @type {NamedPattern<"version">} */ (
  /^≤?(?<version>\d[\d.]*)$/v
);

// Fields of an MDN support statement that mean pages cannot rely on it.
/** @type {(keyof SimpleSupportStatement)[]} */
const CAVEATS = [
  "alternative_name",
  "flags",
  "partial_implementation",
  "prefix",
  "version_removed",
];

/**
Read a floor: its queries, its versions by MDN browser id, Vite's targets.
@param {string | URL} file
@returns {{ buildTarget: string[], floor: Floor, queries: string[] }}
*/
export function readFloor(file) {
  // eslint-disable-next-line security/detect-non-literal-fs-filename -- the caller's own file
  const queries = readFileSync(file, "utf8")
    .split("\n")
    .map((line) => line.replace(/#.*/v, "").trim())
    .filter(Boolean);
  const entries = queries.map((query) => parseQuery(query, file));
  return {
    buildTarget: entries
      .map(({ engine, version }) => `${engine.vite}${version}`)
      .toSorted((a, b) => a.localeCompare(b)),
    floor: Object.fromEntries(
      entries.map(({ engine, version }) => [engine.mdn, version]),
    ),
    queries,
  };
}

/**
Compare dotted versions part by part, so 16.10 is past 16.6.
@param {string} version
@param {string} minimum
*/
function isAtLeast(version, minimum) {
  const parts = version.split(".").map(Number);
  const minimumParts = minimum.split(".").map(Number);
  const length = Math.max(parts.length, minimumParts.length);
  for (let index = 0; index < length; index += 1) {
    const difference = (parts[index] ?? 0) - (minimumParts[index] ?? 0);
    if (difference !== 0) {
      return difference > 0;
    }
  }
  return true;
}

/**
@param {string} query
@param {string | URL} file
@returns {{ engine: Engine, version: string }}
*/
function parseQuery(query, file) {
  const match = QUERY.exec(query);
  if (!match) {
    throw new Error(`${file}: "${query}" is not "<browser> >= <version>"`);
  }
  const { name, version } = match.groups;
  const engine = ENGINES[name.toLowerCase()];
  if (!engine) {
    throw new Error(
      `${file}: unknown browser "${name}"; add it to ENGINES in devenv's copy/web/cfg/browser-floor.js`,
    );
  }
  return { engine, version };
}

export const {
  buildTarget: BUILD_TARGET,
  floor: FLOOR,
  queries: QUERIES,
} = readFloor(RC_FILE);

/**
Tell from MDN's support data whether every browser of a floor has a feature.
@param {SupportBlock} compatSupport
@param {Floor} [floor]
@returns {boolean}
*/
// eslint-disable-next-line unicorn/consistent-boolean-name -- projects import it by this name
export function supports(compatSupport, floor = FLOOR) {
  return Object.entries(floor).every(([browser, version]) =>
    [compatSupport[/** @type {BrowserName} */ (browser)] ?? []]
      .flat()
      .some((statement) => {
        const added = RELEASE.exec(
          /** @type {string} */ (statement.version_added),
        )?.groups.version;
        return (
          added !== undefined &&
          isAtLeast(version, added) &&
          CAVEATS.every((caveat) => statement[caveat] === undefined)
        );
      }),
  );
}
