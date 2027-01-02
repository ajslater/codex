import { createRulesPlugin, type LocaleInstance } from "vuetify";

/*
 * Codex aliases for Vuetify's rules plugin (vuetifyjs.com/features/rules).
 *
 * An alias builder runs once, when a `:rules` array is resolved; the rule it
 * RETURNS runs on every validate(). A parameter passed as a getter therefore
 * stays live — ["$notIn", () => this.usernames] re-reads the Set at
 * validation time, while ["$notIn", this.usernames] freezes whatever it was
 * when the array was built. Vuetify never re-validates merely because the
 * rules array changed (it watches the model and focus, not props.rules), so
 * pass a getter for anything that can move while the form is open.
 */
type Names = false | null | ReadonlySet<string> | undefined;
type NamesSource = (() => Names) | Names;
const unwrap = (value: NamesSource) =>
  typeof value === "function" ? value() : value;

// A blank numeric field is "unset", not "out of range" — every numeric field
// in Codex is optional and clears to null or "". Call sites that require a
// value put "$required" ahead of the range rule.
const isBlank = (value: unknown) =>
  (["", null, undefined] as unknown[]).includes(value);

const RANGE_MESSAGE = "Must be {0}–{1}";

export function createCodexRulesPlugin(locale: LocaleInstance) {
  // Custom aliases don't inherit the built-ins' translator. t() returns any
  // key that doesn't start with "$vuetify." verbatim, with {0}/{1} filled in.
  const { t } = locale;
  const range =
    (isNumber: (value: number) => boolean) =>
    ([min, max]: readonly [number, number], err?: string) =>
    (v: unknown) =>
      isBlank(v) ||
      (isNumber(Number(v)) && Number(v) >= min && Number(v) <= max) ||
      t(err ?? RANGE_MESSAGE, min, max);

  return createRulesPlugin(
    {
      aliases: {
        intRange: range(Number.isInteger),
        numRange: range(Number.isFinite),
        notIn:
          (names: NamesSource, err = "Already used") =>
          (v: unknown) => {
            const taken = unwrap(names);
            return !v || !taken || !taken.has(String(v).trim()) || t(err);
          },
      },
    },
    locale,
  );
}
