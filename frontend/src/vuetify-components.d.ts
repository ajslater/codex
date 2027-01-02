/*
 * Makes the type check report misspelled props and listeners on Vuetify
 * components. Without it a library component takes any attribute. paths in
 * tsconfig.app.json puts this file in place of "vuetify/components", where
 * Vuetify's own types find every global component. Only tsc reads it.
 *
 * skipLibCheck hides the mistakes in a .d.ts; vuetify-props-check.vue fails
 * when this one stops working.
 */

import type { AnchorHTMLAttributes, InputHTMLAttributes } from "vue";
import type * as components from "vuetify/lib/components/index.js";

type Components = typeof components;

/*
 * What @vue/content-mapper reads to learn where undeclared attributes go. It is
 * WithFallthrough of vue-component-type-helpers 4, which is still an alpha.
 */
interface Fallthrough {
  readonly __fallthroughAttributes?: true;
  __VLS_ft: (props: AnchorHTMLAttributes & InputHTMLAttributes) => void;
}

declare const checked: {
  [K in keyof Components]: K extends `V${string}`
    ? Components[K] & Fallthrough
    : Components[K];
};

export = checked;
