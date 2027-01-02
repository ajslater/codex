<template>
  <button
    type="button"
    class="clipboard"
    :title="tooltipText"
    @click.stop="onClick"
  >
    <span class="clipboardTitle">
      {{ title }}
      <span v-if="isSupported" class="iconContainer">
        <v-icon class="clipboardIcon" size="small" :icon="icon" />
        <v-fade-transition>
          <span v-show="copied" class="copied">Copied</span>
        </v-fade-transition>
      </span>
    </span>
    <span v-if="subtitle" class="subtitle">{{ subtitle }}</span>
    <span class="bodyText">{{ text }}</span>
  </button>
</template>
<script>
import { mdiClipboardCheckOutline, mdiClipboardOutline } from "@mdi/js";
import { useClipboard } from "@vueuse/core";

export default {
  name: "ClipBoard",
  props: {
    tooltip: { type: String, required: true },
    title: { type: String, required: true },
    subtitle: { type: String, default: "" },
    text: { type: String, required: true },
  },
  setup(props) {
    const { copy, copied, isSupported } = useClipboard({
      source: () => props.text,
      copiedDuring: 5000,
      // ``navigator.clipboard`` is undefined on insecure origins, which
      // is every plain-http LAN deployment. Without the fallback
      // ``isSupported`` is false there: the icon is hidden, the tooltip
      // suppressed, and clicking does nothing at all.
      legacy: true,
    });
    return { copy, copied, isSupported };
  },
  computed: {
    tooltipText() {
      return this.isSupported ? this.tooltip : undefined;
    },
    icon() {
      return this.copied ? mdiClipboardCheckOutline : mdiClipboardOutline;
    },
  },
  methods: {
    onClick() {
      if (this.isSupported) {
        void this.copy().catch(console.warn);
      }
    },
  },
};
</script>
<style scoped lang="scss">
/* A real button for the keyboard, laid out as the block it replaced. */
.clipboard {
  display: block;
  width: 100%;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: start;
  cursor: pointer;
}

.clipboard:hover {
  background-color: rgb(var(--v-theme-surface));
}

.clipboardTitle {
  font-size: larger;
  font-weight: bolder;
}

.subtitle {
  padding-left: 0.5em;
  font-size: small;
  font-weight: normal;
  color: rgb(var(--v-theme-text-disabled));
}

.copied {
  font-size: small;
  font-weight: normal;
  color: rgb(var(--v-theme-text-secondary));
}

.clipboardIcon {
  color: rgb(var(--v-theme-icons-inactive));
}

.bodyText {
  display: block;
  color: rgb(var(--v-theme-text-secondary));
}

.clipboard:hover .clipboardIcon,
.clipboard:hover .bodyText {
  color: rgb(var(--v-theme-text-primary));
}
</style>
