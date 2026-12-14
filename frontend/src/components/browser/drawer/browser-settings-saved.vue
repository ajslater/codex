<template>
  <div class="savedSettingsBlock">
    <div class="settingsSubHeader">Saved Views</div>
    <div class="savedSettingsRow">
      <v-combobox
        ref="combobox"
        v-model="selectedName"
        :items="savedItems"
        class="savedSettingsCombobox"
        clearable
        density="compact"
        hide-details="auto"
        item-title="name"
        item-value="name"
        label="Load Saved View"
        :menu-props="{ maxHeight: 300 }"
        return-object
        variant="outlined"
        @update:model-value="onSelect"
        @click:clear="onClear"
      >
        <template #item="{ internalItem, props }">
          <v-list-item v-bind="props" role="option" :title="internalItem.title">
            <template #append>
              <span class="savedSettingsRowActions">
                <v-icon
                  v-if="internalItem.raw.opdsStart"
                  class="savedSettingsOpdsIcon"
                  :icon="mdiRss"
                  size="18"
                  title="On OPDS start page"
                />
                <v-btn
                  :aria-label="`Options for ${internalItem.raw.name}`"
                  class="savedSettingsOptionsBtn"
                  density="comfortable"
                  :icon="mdiDotsVertical"
                  size="small"
                  title="Options"
                  variant="text"
                  @click.stop="onOptionsClick(internalItem.raw)"
                />
              </span>
            </template>
          </v-list-item>
        </template>
      </v-combobox>
      <v-btn
        class="savedSettingsSaveBtn"
        density="compact"
        :icon="mdiContentSave"
        size="small"
        title="Save Current View"
        @click="showSaveDialog = true"
      />
    </div>
  </div>
  <!-- Save dialog -->
  <v-dialog
    v-model="showSaveDialog"
    min-width="320"
    width="auto"
    transition="fab-transition"
  >
    <div class="saveDialog">
      <div class="saveDialogTitle">Save View</div>
      <v-text-field
        v-model="saveName"
        autofocus
        class="saveNameField"
        :counter="nameMaxLength"
        density="compact"
        hide-details="auto"
        label="View Name"
        :maxlength="nameMaxLength"
        persistent-counter
        variant="outlined"
        @keyup.enter="onSaveSubmit"
      />
      <div class="saveDialogActions">
        <v-btn size="small" @click="showSaveDialog = false">Cancel</v-btn>
        <v-btn
          color="primary"
          :disabled="!canSave"
          size="small"
          @click="onSaveSubmit"
        >
          Save
        </v-btn>
      </div>
    </div>
  </v-dialog>
  <!-- Overwrite confirmation dialog -->
  <v-dialog
    v-model="showOverwriteConfirm"
    min-width="320"
    width="auto"
    transition="fab-transition"
  >
    <div class="saveDialog">
      <div class="saveDialogTitle">Overwrite View</div>
      <div>
        A saved view named "<strong>{{ saveName }}</strong
        >" already exists. Overwrite it?
      </div>
      <div class="saveDialogActions">
        <v-btn size="small" @click="showOverwriteConfirm = false">
          Cancel
        </v-btn>
        <v-btn color="warning" size="small" @click="doSave">Overwrite</v-btn>
      </div>
    </div>
  </v-dialog>
  <!-- Options dialog. Outside the combobox so the menu closing can't
       unmount it. -->
  <v-dialog
    v-model="showOptions"
    min-width="320"
    width="auto"
    transition="fab-transition"
  >
    <div v-if="optionsItem" class="saveDialog savedSettingsOptions">
      <div class="saveDialogTitle">{{ optionsItem.name }}</div>
      <v-checkbox
        class="savedSettingsOpdsCheckbox"
        density="compact"
        :disabled="Boolean(opdsDisabledHint)"
        :hint="opdsDisabledHint || opdsHint"
        label="Show on OPDS start page"
        :model-value="Boolean(optionsItem.opdsStart)"
        persistent-hint
        @update:model-value="onOpdsStart"
      />
      <div class="saveDialogActions">
        <v-btn
          class="savedSettingsDeleteBtn"
          color="error"
          size="small"
          variant="tonal"
          @click="onDeleteClick(optionsItem)"
        >
          Delete
        </v-btn>
        <v-btn size="small" @click="showOptions = false">Close</v-btn>
      </div>
    </div>
  </v-dialog>
  <!-- Delete confirmation dialog. Outside the combobox so the menu
       closing can't unmount it. -->
  <v-dialog
    v-model="showDeleteConfirm"
    min-width="320"
    width="auto"
    transition="fab-transition"
  >
    <div class="saveDialog">
      <div class="saveDialogTitle">Delete View</div>
      <div>
        Delete the saved view "<strong>{{ deleteTarget?.name }}</strong
        >"?
      </div>
      <div class="saveDialogActions">
        <v-btn size="small" @click="showDeleteConfirm = false">Cancel</v-btn>
        <v-btn color="error" size="small" @click="doDelete">Delete</v-btn>
      </div>
    </div>
  </v-dialog>
  <v-divider />
</template>
<script>
import { mdiContentSave, mdiDotsVertical, mdiRss } from "@mdi/js";
import { mapActions, mapState } from "pinia";

import LIMITS from "@/choices/limits.json";
import { useAuthStore } from "@/stores/auth";
import { useBrowserStore } from "@/stores/browser";

// Why the OPDS checkbox can't be ticked, and how to change that.
const OPDS_DISABLED_HINTS = Object.freeze({
  signedOut: "Log in to show saved views in OPDS.",
  opdsOff: "OPDS is turned off on this server.",
});

export default {
  name: "BrowserSettingsSaved",
  data() {
    return {
      mdiContentSave,
      mdiDotsVertical,
      mdiRss,
      // The server's limit on a view name.
      nameMaxLength: LIMITS.maxNameLen,
      opdsHint:
        "Adds this view to the start page of your OPDS reader apps. " +
        "Changes take up to a minute.",
      // The view whose options are open, by pk: the item itself is read
      // from the list, so the dialog shows the server's state.
      optionsPk: null,
      selectedName: null,
      showSaveDialog: false,
      showOverwriteConfirm: false,
      saveName: "",
      showDeleteConfirm: false,
      deleteTarget: null,
    };
  },
  computed: {
    ...mapState(useBrowserStore, {
      savedItems: (state) => state.savedSettingsList || [],
      browserSettings: (state) => state.settings,
    }),
    ...mapState(useAuthStore, ["adminFlags", "user"]),
    existingNames() {
      return new Set(this.savedItems.map((item) => item.name));
    },
    // A name the server takes: not blank, and within its limit.
    canSave() {
      return (
        this.saveName.trim().length > 0 &&
        this.saveName.length <= this.nameMaxLength
      );
    },
    optionsItem() {
      if (this.optionsPk == null) {
        return null;
      }
      return this.savedItems.find((item) => item.pk === this.optionsPk) || null;
    },
    showOptions: {
      get() {
        return Boolean(this.optionsItem);
      },
      set(value) {
        if (!value) {
          this.optionsPk = null;
        }
      },
    },
    opdsDisabledHint() {
      if (!this.user) {
        return OPDS_DISABLED_HINTS.signedOut;
      }
      if (this.adminFlags.opds === false) {
        return OPDS_DISABLED_HINTS.opdsOff;
      }
      return "";
    },
  },
  watch: {
    optionsItem(item) {
      // The view left the list, deleted in another tab perhaps.
      if (!item) {
        this.optionsPk = null;
      }
    },
    browserSettings: {
      handler() {
        if (this.selectedName?.pk != null) {
          // Clearing a picked view re-opens a focused combobox's menu.
          this.$refs.combobox?.blur();
        }
        this.selectedName = null;
      },
      deep: true,
    },
  },
  created() {
    this.loadSavedSettingsList();
  },
  methods: {
    ...mapActions(useBrowserStore, [
      "loadSavedSettingsList",
      "saveCurrentSettings",
      "loadSavedSettings",
      "deleteSavedSettings",
      "setSavedSettingsOpdsStart",
    ]),
    onSelect(item) {
      if (!item) {
        return;
      }
      if (typeof item === "object" && item.pk != null) {
        this.loadSavedSettings(item.pk);
      }
    },
    onClear() {
      this.selectedName = null;
    },
    onSaveSubmit() {
      if (!this.canSave) {
        return;
      }
      if (this.existingNames.has(this.saveName)) {
        this.showSaveDialog = false;
        this.showOverwriteConfirm = true;
      } else {
        this.doSave();
      }
    },
    doSave() {
      this.showSaveDialog = false;
      this.showOverwriteConfirm = false;
      this.saveCurrentSettings(this.saveName);
      this.saveName = "";
    },
    onOptionsClick(item) {
      this.optionsPk = item.pk;
    },
    onOpdsStart(value) {
      this.setSavedSettingsOpdsStart(this.optionsPk, Boolean(value));
    },
    onDeleteClick(item) {
      this.optionsPk = null;
      this.deleteTarget = item;
      this.showDeleteConfirm = true;
    },
    doDelete() {
      this.showDeleteConfirm = false;
      if (this.selectedName?.pk === this.deleteTarget.pk) {
        this.selectedName = null;
      }
      this.deleteSavedSettings(this.deleteTarget.pk);
    },
  },
};
</script>
<style scoped lang="scss">
.savedSettingsBlock {
  padding-bottom: 5px;
}

.savedSettingsRow {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 5px;
  padding-left: 10px;
  padding-right: 10px;
}

.savedSettingsCombobox {
  flex: 1;
}

.savedSettingsSaveBtn {
  flex-shrink: 0;
}

.savedSettingsRowActions {
  display: flex;
  align-items: center;
  gap: 2px;
  /* A long name must not run into the icon. */
  margin-inline-start: 8px;
}

.savedSettingsOptions .savedSettingsOpdsCheckbox {
  text-align: start;
}

.saveDialog {
  padding: 20px;
  text-align: center;
}

.saveDialogTitle {
  padding-bottom: 10px;
  font-weight: bolder;
  font-size: larger;
}

.saveDialogActions {
  display: flex;
  justify-content: center;
  gap: 10px;
  padding-top: 15px;
}
</style>
