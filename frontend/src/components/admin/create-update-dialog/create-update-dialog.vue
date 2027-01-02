<template>
  <v-dialog v-model="showDialog" transition="scale-transition" v-bind="$attrs">
    <template #activator="{ props }">
      <AdminCreateUpdateButton
        :update="Boolean(oldRow)"
        :table="table"
        :label="label"
        v-bind="props"
        :size="size"
        :density="density"
        :title="buttonTitle"
      />
    </template>
    <v-form ref="form" class="cuForm">
      <h2 class="cuTitle">{{ title }}</h2>
      <component :is="inputs" :old-row="oldRow" @change="change" />
      <SubmitFooter
        :verb="verb"
        :table="table"
        :label="label"
        :disabled="!submitButtonEnabled"
        @submit="submit"
        @cancel="showDialog = false"
      />
    </v-form>
  </v-dialog>
</template>

<script>
import { dequal } from "dequal";
import { mapActions } from "pinia";

import { deepClone } from "@/api/v4/common";
import AdminCreateUpdateButton from "@/components/admin/create-update-dialog/create-update-button.vue";
import SubmitFooter from "@/components/submit-footer.vue";
import { useAdminStore } from "@/stores/admin";
import { useCommonStore } from "@/stores/common";

export default {
  name: "AdminCreateUpdateDialog",
  components: {
    AdminCreateUpdateButton,
    SubmitFooter,
  },
  props: {
    table: {
      type: String,
      required: true,
    },
    label: {
      type: String,
      default: "",
    },
    oldRow: {
      type: [Object, Boolean],
      default: false,
    },
    inputs: {
      type: Object,
      required: true,
    },
    size: {
      type: String,
      default: "default",
    },
    density: {
      type: String,
      default: "default",
    },
  },
  data() {
    return {
      row: {},
      showDialog: false,
      submitButtonEnabled: false,
      // Counts change() calls. Not rendered.
      validationId: 0,
    };
  },
  computed: {
    verb() {
      return this.oldRow ? "Update" : "Add";
    },
    title() {
      return this.label || this.table;
    },
    buttonTitle() {
      const verb = this.oldRow ? "Edit" : "Add";
      return verb + " " + this.title;
    },
  },
  watch: {
    showDialog(show) {
      this.row = this.getRow(show);
      // Dialog content stays mounted, so drop errors from an earlier attempt.
      if (show) this.clearErrors();
    },
  },
  methods: {
    ...mapActions(useAdminStore, ["createRow", "updateRow"]),
    ...mapActions(useCommonStore, ["clearErrors"]),
    async validate() {
      let isChanged = false;
      for (const [key, value] of Object.entries(this.row)) {
        if (!this.oldRow || !dequal(Reflect.get(this.oldRow, key), value)) {
          isChanged = true;
          break;
        }
      }
      if (!isChanged) {
        return false;
      }
      const form = this.$refs.form;
      if (!form) {
        return false;
      }
      try {
        const { valid } = await form.validate();
        return valid;
      } catch {
        return false;
      }
    },
    async change(event) {
      this.row = event;
      // Validations overlap and can settle out of order; only the newest
      // may set the button.
      const validationId = ++this.validationId;
      /*
       * The inputs emit from a watcher, before they re-render, so the form
       * would validate the fields' values from before this edit.
       */
      await this.$nextTick();
      const valid = await this.validate();
      if (validationId === this.validationId) {
        this.submitButtonEnabled = valid;
      }
    },
    getRow(show) {
      if (!show || !this.oldRow) {
        return deepClone(this.inputs.EMPTY_ROW);
      }
      /*
       * ``deepClone`` (over ``structuredClone``) because ``oldRow``
       * values can be reactive Vue arrays that ``structuredClone``
       * refuses to walk.
       */
      const updateRow = {};
      for (const key of this.inputs.UPDATE_KEYS) {
        Reflect.set(updateRow, key, deepClone(Reflect.get(this.oldRow, key)));
      }
      return updateRow;
    },
    async doUpdate() {
      // only pass diff from old user as update
      const updateRow = {};
      for (const [key, value] of Object.entries(this.row)) {
        if (!dequal(Reflect.get(this.oldRow, key), value)) {
          Reflect.set(updateRow, key, value);
        }
      }
      // Stay open on failure so the server's field errors show.
      if (await this.updateRow(this.table, this.oldRow.pk, updateRow)) {
        this.showDialog = false;
      }
    },
    async doCreate() {
      if (await this.createRow(this.table, this.row)) {
        this.showDialog = false;
      }
    },
    async submit() {
      const form = this.$refs.form;
      if (!form) {
        return;
      }
      try {
        const { valid } = await form.validate();
        if (valid) {
          await (this.oldRow ? this.doUpdate() : this.doCreate());
        }
      } catch (error) {
        console.warn(error);
      }
    },
  },
};
</script>

<style scoped lang="scss">
.cuForm {
  padding: 20px;
  max-height: 100%;
  overflow-y: scroll;
}

// Match ConfirmDialog's .title so both admin dialogs share one header look.
.cuTitle {
  margin: 0 0 10px;
  font-weight: bolder;
  font-size: larger;
}
</style>
