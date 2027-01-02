/*
 * The Jobs tab's status rows: what opens them, and that a click sticks.
 */
import { createTestingPinia } from "@pinia/testing";
import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import { ADMIN_JOBS } from "@/choices/admin-jobs.json";
import AdminJobsTab from "@/components/admin/tabs/job-tab.vue";
import vuetify from "@/plugins/vuetify";

const NIGHTLY = ADMIN_JOBS.flatMap((group) => group.jobs).find(
  (job) => job.value === "janitor_nightly",
);
const preactive = (codes) =>
  Object.fromEntries(
    codes.map((code) => [
      code,
      { statusType: code, active: null, preactive: "2026-01-01T00:00:00Z" },
    ]),
  );

function mountTab(codes) {
  const pinia = createTestingPinia({
    initialState: {
      auth: { user: { isStaff: true } },
      admin: { allLibrarianStatuses: preactive(codes) },
      common: { versions: { installed: "1.0.0", latest: "1.0.0" } },
    },
  });
  return mount(AdminJobsTab, {
    global: {
      plugins: [vuetify, pinia],
      mocks: { $route: { hash: "" } },
    },
  });
}

describe("AdminJobsTab — status rows", () => {
  test("one queued subtask is not a nightly run, two are", () => {
    expect(mountTab(NIGHTLY.statuses.slice(0, 1)).vm.isNightlyRunning).toBe(
      false,
    );
    expect(mountTab(NIGHTLY.statuses.slice(0, 2)).vm.isNightlyRunning).toBe(
      true,
    );
  });

  test("the toggle opens and closes a job's rows on screen", async () => {
    const wrapper = mountTab(NIGHTLY.statuses.slice(0, 2));
    const open = () => wrapper.findAll(".statusRows").length;
    const before = open();
    expect(before).toBeGreaterThan(0);

    wrapper.vm.manualExpanded = { [NIGHTLY.value]: false };
    await wrapper.vm.$nextTick();
    expect(open()).toBeLessThan(before);

    // A key the object did not have yet still has to re-render the rows.
    wrapper.vm.manualExpanded = {};
    await wrapper.vm.$nextTick();
    expect(open()).toBe(before);
    wrapper.vm.toggleExpand(NIGHTLY.value);
    wrapper.vm.toggleExpand(NIGHTLY.value);
    await wrapper.vm.$nextTick();
    expect(wrapper.vm.isExpanded(NIGHTLY)).toBe(false);
    expect(open()).toBeLessThan(before);
  });
});
