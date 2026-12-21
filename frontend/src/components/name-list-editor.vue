<template>
  <div class="nameListEditor">
    <div v-if="items.length === 0" class="nameListEmpty">{{ emptyText }}</div>
    <v-list v-else class="nameList" density="compact">
      <template v-for="item of items" :key="item.pk">
        <div v-if="editingPk === item.pk" class="nameListEditRow">
          <v-text-field
            v-model="editName"
            autofocus
            class="nameListEditField"
            density="compact"
            :error-messages="editError"
            hide-details="auto"
            :label="renameTitle"
            :maxlength="maxLength"
            variant="outlined"
            @keydown.enter="onEnter"
            @keydown.esc.stop="cancelRename"
          />
          <v-btn
            class="nameListSaveBtn"
            density="compact"
            :disabled="!isEditValid"
            :icon="mdiCheck"
            size="small"
            title="Save"
            variant="text"
            @click="submitRename"
          />
          <v-btn
            class="nameListCancelBtn"
            density="compact"
            :icon="mdiClose"
            size="small"
            title="Cancel"
            variant="text"
            @click="cancelRename"
          />
        </div>
        <!-- Only a selectable list binds a click, which makes rows links. -->
        <v-list-item
          v-else
          :active="activePks.includes(item.pk)"
          class="nameListRow"
          density="compact"
          :title="itemLabel(item)"
          :subtitle="countLabel(item)"
          v-on="selectable ? { click: () => $emit('select', item.pk) } : {}"
        >
          <template v-if="item.lead !== undefined" #prepend>
            <span class="nameListLead">{{ item.lead }}</span>
          </template>
          <template #append>
            <!--
              A click inside a menu nested in another menu closes both, so a
              menu of only Rename and Delete closes itself instead.
            -->
            <v-menu
              v-if="$slots.menu || optionsMenu"
              :close-on-content-click="Boolean($slots.menu)"
              location="bottom end"
              :model-value="menuPk === item.pk"
              @update:model-value="onRowMenu(item.pk, $event)"
            >
              <template #activator="{ props }">
                <v-btn
                  v-bind="props"
                  :aria-label="`Actions for ${itemLabel(item)}`"
                  class="nameListMenuBtn"
                  density="compact"
                  :icon="mdiDotsVertical"
                  size="small"
                  title="Actions"
                  variant="text"
                  @click.stop
                />
              </template>
              <v-list class="nameListMenu" density="compact">
                <template v-if="$slots.menu">
                  <slot name="menu" :item="item" />
                  <v-divider />
                </template>
                <v-list-item title="Rename" @click="startRename(item)" />
                <v-list-item title="Delete" @click="onDelete(item)" />
              </v-list>
            </v-menu>
            <template v-else>
              <v-btn
                class="nameListRenameBtn"
                density="compact"
                :icon="mdiPencil"
                size="small"
                :title="renameTitle"
                variant="text"
                @click="startRename(item)"
              />
              <v-btn
                class="nameListDeleteBtn"
                density="compact"
                :icon="mdiTrashCan"
                size="small"
                :title="deleteTitle"
                variant="text"
                @click="onDelete(item)"
              />
            </template>
          </template>
        </v-list-item>
      </template>
    </v-list>
    <ConfirmDialog
      :model-value="Boolean(deleteTarget)"
      confirm-text="Delete"
      :text="deleteText"
      :title-text="deleteTitle"
      @confirm="confirmDelete"
      @update:model-value="onDeleteDialog"
    />
  </div>
</template>

<script>
import {
  mdiCheck,
  mdiClose,
  mdiDotsVertical,
  mdiPencil,
  mdiTrashCan,
} from "@mdi/js";

import ConfirmDialog from "@/components/confirm-dialog.vue";
import { isImeEnter } from "@/util";

/*
 * A list of named things the user can rename and delete in place.
 * It owns no data: the parent passes ``items`` and acts on the
 * ``rename`` / ``delete`` events, so any named list of the user's can use it.
 * ``noun`` words the labels. A parent that fills the ``menu`` slot gets
 * one menu per row, its items above Rename and Delete, so a narrow row
 * keeps room for the name; ``options-menu`` gives that menu with only
 * Rename and Delete. Otherwise a row has rename and delete buttons.
 *
 * Every other prop defaults to the reading lists drawer's behaviour. A
 * ``selectable`` list emits ``select`` when a row is clicked; ``lead`` on an
 * item shows before its title, ``label`` replaces its name as the title.
 */
export default {
  name: "NameListEditor",
  components: { ConfirmDialog },
  props: {
    // ``[{pk, name, count?}]`` in display order.
    items: {
      type: Array,
      required: true,
    },
    // What one item is called, lower case: "reading list".
    noun: {
      type: String,
      default: "item",
    },
    // What ``count`` counts, singular: "item" renders "3 items".
    countNoun: {
      type: String,
      default: "item",
    },
    emptyText: {
      type: String,
      default: "",
    },
    // Extra sentence for the delete confirmation.
    deleteHint: {
      type: String,
      default: "",
    },
    maxLength: {
      type: Number,
      default: 128,
    },
    // Rows are links that emit ``select`` with the item's pk.
    selectable: {
      type: Boolean,
      default: false,
    },
    // The pks of the rows to highlight.
    activePks: {
      type: Array,
      default: () => [],
    },
    // Rename and Delete in a row menu without a ``menu`` slot.
    optionsMenu: {
      type: Boolean,
      default: false,
    },
    // A rename may clear the name.
    allowEmpty: {
      type: Boolean,
      default: false,
    },
    // No two items may share a name.
    uniqueNames: {
      type: Boolean,
      default: true,
    },
    // Ask before deleting an item that has no name.
    confirmUnnamedDelete: {
      type: Boolean,
      default: true,
    },
  },
  emits: ["delete", "rename", "select"],
  data() {
    return {
      deleteTarget: null,
      editingPk: null,
      // The row whose menu is open.
      menuPk: null,
      editName: "",
      mdiCheck,
      mdiClose,
      mdiDotsVertical,
      mdiPencil,
      mdiTrashCan,
    };
  },
  computed: {
    renameTitle() {
      return `Rename ${this.noun}`;
    },
    deleteTitle() {
      return `Delete ${this.noun}`;
    },
    deleteText() {
      const name = this.deleteTarget ? this.itemLabel(this.deleteTarget) : "";
      const text = `Delete the ${this.noun} "${name}"?`;
      return this.deleteHint ? `${text} ${this.deleteHint}` : text;
    },
    trimmedEditName() {
      return this.editName.trim();
    },
    isEditDuplicate() {
      return (
        this.uniqueNames &&
        this.items.some(
          (item) =>
            item.pk !== this.editingPk && item.name === this.trimmedEditName,
        )
      );
    },
    isEditValid() {
      return (
        (this.allowEmpty || this.trimmedEditName.length > 0) &&
        this.trimmedEditName.length <= this.maxLength &&
        !this.isEditDuplicate
      );
    },
    editError() {
      return this.isEditDuplicate
        ? `A ${this.noun} with this name already exists`
        : "";
    },
  },
  methods: {
    itemLabel(item) {
      return item.label ?? item.name;
    },
    countLabel(item) {
      if (typeof item.count !== "number") return;
      const plural = item.count === 1 ? "" : "s";
      return `${item.count} ${this.countNoun}${plural}`;
    },
    onRowMenu(pk, open) {
      if (open) {
        this.menuPk = pk;
      } else if (this.menuPk === pk) {
        this.menuPk = null;
      }
    },
    startRename(item) {
      this.menuPk = null;
      this.editingPk = item.pk;
      this.editName = item.name;
    },
    onEnter(event) {
      if (!isImeEnter(event)) this.submitRename();
    },
    cancelRename() {
      this.editingPk = null;
      this.editName = "";
    },
    submitRename() {
      if (!this.isEditValid) return;
      const item = this.items.find(({ pk }) => pk === this.editingPk);
      // An unchanged name is a cancel, not a request.
      if (item && item.name !== this.trimmedEditName) {
        this.$emit("rename", { pk: item.pk, name: this.trimmedEditName });
      }
      this.cancelRename();
    },
    onDelete(item) {
      this.menuPk = null;
      if (!this.confirmUnnamedDelete && !item.name) {
        this.$emit("delete", item.pk);
      } else {
        this.deleteTarget = item;
      }
    },
    onDeleteDialog(open) {
      if (!open) this.deleteTarget = null;
    },
    confirmDelete() {
      if (this.deleteTarget) {
        this.$emit("delete", this.deleteTarget.pk);
      }
      this.deleteTarget = null;
    },
  },
};
</script>

<style scoped lang="scss">
.nameList {
  padding-top: 0;
  padding-bottom: 0;
  background-color: transparent;
}

.nameListLead {
  min-width: 2.5em;
  padding-right: 10px;
  text-align: end;
  font-variant-numeric: tabular-nums;
  color: rgb(var(--v-theme-text-secondary));
}

.nameListEmpty {
  padding: 5px 15px;
  color: rgb(var(--v-theme-text-disabled));
}

.nameListEditRow {
  display: flex;
  align-items: flex-start;
  gap: 4px;
  padding: 5px 10px;
}

.nameListEditField {
  flex: 1;
}

.nameListSaveBtn,
.nameListCancelBtn {
  flex-shrink: 0;
  margin-top: 8px;
}
</style>
