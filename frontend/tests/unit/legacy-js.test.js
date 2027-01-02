import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { describe, expect, test } from "vitest";

import { LEGACY_JS } from "../../legacy-js.js";

/*
 * eslint.config.js exempts the files LEGACY_JS lists from being TypeScript. A
 * line that outlives its file would exempt the next file of that name.
 */
const REPO_ROOT = path.resolve(import.meta.dirname, "../../..");
const LEGACY_PATH = /^frontend\/src\/.+\.(?:js|vue)$/v;
const TS_SCRIPT = /<script[^>]+lang="ts"/v;

const read = (file) => {
  const filePath = path.join(REPO_ROOT, file);
  // eslint-disable-next-line security/detect-non-literal-fs-filename
  return existsSync(filePath) ? readFileSync(filePath, "utf8") : undefined;
};

describe("LEGACY_JS", () => {
  test("lists only files that exist", () => {
    expect(LEGACY_JS.filter((file) => read(file) === undefined)).toEqual([]);
  });

  test("lists no component that is already TypeScript", () => {
    expect(
      LEGACY_JS.filter((file) => TS_SCRIPT.test(read(file) ?? "")),
    ).toEqual([]);
  });

  test("lists only .js and .vue files under frontend/src, each once", () => {
    expect(LEGACY_JS.filter((file) => !LEGACY_PATH.test(file))).toEqual([]);
    expect(new Set(LEGACY_JS).size).toBe(LEGACY_JS.length);
  });
});
