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

### API types

`src/api-schema.ts` holds the types of the backend's API, generated from its
OpenAPI schema. Git ignores it. `make build-api-types` writes it, and so do
`make lint`, `make typecheck-frontend`, `make test-frontend` and
`make build-frontend` when the API has changed.

```ts
import type { EndpointByMethod, Schemas } from "@/api-schema";

type Get = EndpointByMethod["get"];
type Library = Schemas.Library;
type SessionBody = Get["/api/v4/session"]["responses"][200];
```

An endpoint without parameters has `parameters: never`, so reading `path` from a
union of endpoints needs a conditional type:

```ts
type PathParams<E> = E extends { parameters: { path: infer P } } ? P : never;
```

The types leave out `readOnly`, limits such as a maximum length, and the type of
a body that is not JSON, which is `unknown`.

### After a Vuetify version change

`patches/` holds a two-line patch to Vuetify's types. Without it the type check
accepts misspelled props on Vuetify components. A patch belongs to one version,
so a new Vuetify drops it, and bun only warns. `make update` and `make lint`
then fail on `src/vuetify-props-check.vue`:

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
