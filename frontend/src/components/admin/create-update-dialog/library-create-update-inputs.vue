<template>
  <section>
    <AdminServerFolderTree
      v-if="!oldRow"
      :rules="rules.path"
      autofocus
      label="Library Folder"
      @change="row.path = $event"
    />
    <v-input
      v-else
      hide-details="auto"
      hint="A library's folder can't be changed. If the comics move, mount or link them at this path again. Deleting the library erases its reading progress for everyone."
      :persistent-hint="true"
    >
      <div>
        <div class="text-body-small text-medium-emphasis">Library Folder</div>
        <div class="text-break">{{ oldRow.path }}</div>
      </div>
    </v-input>
    <v-checkbox
      v-model="row.events"
      hide-details="auto"
      hint="Update Codex instantly when the filesystem changes"
      label="Watch Filesystem Events"
      :persistent-hint="true"
    />
    <v-checkbox
      v-model="row.poll"
      label="Poll Filesystem Periodically"
      hide-details="auto"
      hint="Periodically poll the library for changes"
      :persistent-hint="true"
    />
    <DurationInput
      v-model="row.pollEvery"
      label="Poll Every"
      :disabled="!row.poll"
    />
    <v-checkbox
      v-model="row.readOnly"
      label="Read Only"
      hide-details="auto"
      hint="Never write tags into comics in this library"
      :persistent-hint="true"
    />
    <AdminRelationPicker
      v-model="row.groups"
      label="Groups"
      :objs="groups"
      group-type
      title-key="name"
    />
  </section>
</template>

<script>
import { mapState } from "pinia";

import LIMITS from "@/choices/limits.json";
import DurationInput from "@/components/admin/create-update-dialog/duration-input.vue";
import AdminRelationPicker from "@/components/admin/create-update-dialog/relation-picker.vue";
import createUpdateInputsMixin from "@/components/admin/create-update-dialog/create-update-inputs-mixin.js";
import { isPathParent } from "@/components/admin/create-update-dialog/path-parent";
import AdminServerFolderTree from "@/components/admin/create-update-dialog/server-folder-tree.vue";
import { useAdminStore } from "@/stores/admin";

const UPDATE_KEYS = Object.freeze([
  "events",
  "poll",
  "readOnly",
  "pollEvery",
  "groups",
]);
const EMPTY_ROW = Object.freeze({
  path: "",
  events: true,
  poll: true,
  readOnly: false,
  pollEvery: "01:00:00",
  groups: [],
});

export default {
  // eslint-disable-next-line no-secrets/no-secrets
  name: "AdminLibraryCreateUpdateInputs",
  components: {
    AdminRelationPicker,
    AdminServerFolderTree,
    DurationInput,
  },
  mixins: [createUpdateInputsMixin],
  data() {
    return {
      rules: {
        path: [
          (v) => !!v || "Path is required",
          (v) => {
            if (!v) {
              return false;
            }
            for (const path of this.paths) {
              if (isPathParent(path, v)) {
                return "Path is a child of an existing library";
              }
              if (isPathParent(v, path)) {
                return "Path is a parent of an existing library";
              }
            }
            return true;
          },
          ["$maxLength", LIMITS.maxPathLen],
        ],
      },
    };
  },
  computed: {
    ...mapState(useAdminStore, ["libraries"]),
    ...mapState(useAdminStore, {
      groups: (state) => state.groups,
    }),
    paths() {
      return this.nameSet(this.libraries, "path", this.oldRow, false);
    },
  },
  UPDATE_KEYS,
  EMPTY_ROW,
};
</script>
