/*
 * A check for `tsc`; nothing imports this file, so it is never bundled.
 *
 * `make build-choices` writes the types of the choices JSON. An error here means
 * they are missing, or no longer say what the JSON holds. An "Unused
 * '@ts-expect-error' directive" means a wrong value passes again.
 */
import STATUS_TITLES from "@/choices/admin-status-titles.json";
import BROWSER_CHOICES from "@/choices/browser-choices.json";
import LANGUAGES from "@/choices/languages.json";
import { fitTo } from "@/choices/reader-defaults.json";

// Closed: the values the file holds and no other.
type ViewMode = (typeof BROWSER_CHOICES.VIEW_MODE)[number]["value"];
export const viewMode: ViewMode = "table";
// @ts-expect-error `tables` is misspelled on purpose
export const wrongViewMode: ViewMode = "tables";

// A named import has the same types as the default one.
export const defaultFitTo: "W" = fitTo;

// Open: any string can be looked up, and may not be there.
const code: string = viewMode;
export const title: string | undefined = STATUS_TITLES[code];
// @ts-expect-error the title may be undefined
export const wrongTitle: string = STATUS_TITLES[code];

// An open list holds any number of rows.
export const languages: typeof LANGUAGES = [{ title: "Elvish", value: "x-e" }];
// @ts-expect-error a language's value is a string
export const wrongLanguages: typeof LANGUAGES = [{ title: "Elvish", value: 1 }];
