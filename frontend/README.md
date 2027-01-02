# Codex Frontend

The codex frontend runs on [VueJS](https://vuejs.org/) and
[Vuetify](https://vuetifyjs.com).

## Development

See the package.json file for common development scripts. Running the live
reloading dev server is your best bet.

## TypeScript

The frontend is moving from JavaScript to TypeScript 7. `make lint` checks the
types of every `.ts` file and every `<script lang="ts">` component, templates
included. To run only that check:

```sh
make typecheck-frontend
```

It is `tsc` itself, reading components through `@vue/content-mapper`. The mapper
is an alpha, pinned to an exact version: update it on purpose.

[legacy-js.js](legacy-js.js) lists the files that are still JavaScript, and lint
rejects any other. When you convert a file, delete its line and run
`bunx eslint_d stop`, because the ESLint daemon keeps the list it loaded.

### Choices

`make build-choices` writes the enums, defaults and tables the backend shares to
`src/choices/`, which git ignores. Beside each `<name>.json` it writes
`<name>.d.json.ts`, so an import has the file's literal types. Name a set of
choices by deriving it:

```ts
import BROWSER_CHOICES from "@/choices/browser-choices.json";

export type OrderBy = (typeof BROWSER_CHOICES.ORDER_BY)[number]["value"];
```

To add a file, add it to a table in `codex/choices/choices_to_json.py`. Its
types need no other step. If the frontend looks the file up by a string it may
not hold, such as a code from the server, add it to `_OPEN_TABLES` there too:
any string is then a valid key, and the result may be `undefined`.

Import a choices file with its `.json` extension. `src/choices-types-check.ts`
fails the type check when the types are missing or no longer literal.

### API types

`src/api-schema.ts` holds the types of the backend's API, generated from its
OpenAPI schema. Git ignores it. `make build-api-types` writes it, and so do
`make lint`, `make typecheck-frontend`, `make test-frontend` and
`make build-frontend` when the API has changed.

```ts
import type { EndpointByMethod, Schemas } from "@/api-schema";

export type Library = Schemas.Library;
export type SessionBody =
    EndpointByMethod["get"]["/api/v4/session"]["responses"][200];
```

An endpoint without parameters has `parameters: never`, so reading `path` from a
union of endpoints needs a conditional type:

```ts
export type PathParams<E> = E extends { parameters: { path: infer P } }
    ? P
    : never;
```

The types leave out `readOnly`, limits such as a maximum length, and the type of
a body that is not JSON, which is `unknown`.

### After a Vuetify version change

`patches/` holds a two-line patch to Vuetify's types. Without it the type check
accepts misspelled props on Vuetify components. A patch belongs to one version,
so a new Vuetify drops it, and bun only warns. The type check in `make lint`
then fails on `src/vuetify-props-check.vue`:

```text
Unused '@vue-expect-error' directive.
```

To carry the patch over, in `frontend/`:

1. Rename the file in `patches/` to the new version, and change the version in
   its `patchedDependencies` entry in `package.json` to match.
2. Run `bun install`, then `make typecheck-frontend` from the root.

If the patch no longer fits, `bun install` fails. Make it again: remove the old
file and entry, run `bun patch vuetify`, put the lines of the old patch into
`node_modules/vuetify/lib/util/defineComponent.types.d.ts`, and run
`bun patch --commit node_modules/vuetify`.

## Production

The Django collectstatic script packages the vite rolled up modules from
`codex/static_build/` and packages them with the main server app in
`codex/static/`.
