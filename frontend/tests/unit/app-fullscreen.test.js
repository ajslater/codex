/*
 * Codex's own full screen: a sidebar row, a reader toolbar button and the f
 * key share one composable. All three show the state, and none is drawn where
 * the browser cannot do it, as on an iPhone, which has the methods but not the
 * enabled flag.
 */
import { mdiFullscreen, mdiFullscreenExit } from "@mdi/js";
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount, shallowMount } from "@vue/test-utils";
import { afterEach, describe, expect, test, vi } from "vitest";

import CodexListItem from "@/components/codex-list-item.vue";
import KeyboardShortcutsTable from "@/components/reader/drawer/keyboard-shortcuts-table.vue";
import ReaderToolbarTop from "@/components/reader/toolbars/top/reader-toolbar-top.vue";
import SettingsDrawer from "@/components/settings/settings-drawer.vue";
import vuetify from "@/plugins/vuetify";

const wrappers = [];
const faked = [];

function fake(target, name, descriptor) {
  Object.defineProperty(target, name, { configurable: true, ...descriptor });
  faked.push([target, name]);
}

// A browser's full screen, with the flag under the given name.
function fakeFullscreen({
  flag = "fullscreenEnabled",
  isEnabled = true,
  isRefused = false,
} = {}) {
  let element;
  const change = (to) => {
    element = to;
    document.dispatchEvent(new Event("fullscreenchange"));
  };
  const request = vi.fn(async () => {
    if (isRefused) {
      throw new TypeError("Permissions check failed");
    }
    change(document.documentElement);
  });
  const exit = vi.fn(async () => change());
  fake(document, flag, { value: isEnabled });
  fake(document, "fullscreenElement", { get: () => element });
  fake(document, "webkitIsFullScreen", { get: () => Boolean(element) });
  fake(document, "exitFullscreen", { value: exit });
  fake(document.documentElement, "requestFullscreen", { value: request });
  return { exit, request };
}

function mountDrawer() {
  return track(
    shallowMount(SettingsDrawer, {
      props: { title: "Reader" },
      global: {
        plugins: [createTestingPinia(), vuetify],
        renderStubDefaultSlot: true,
        stubs: { CodexListItem: false, VListItem: false },
      },
    }),
  );
}

function mountShortcuts() {
  return track(
    mount(KeyboardShortcutsTable, {
      global: { plugins: [createTestingPinia(), vuetify] },
    }),
  );
}

function mountToolbar() {
  return track(
    shallowMount(ReaderToolbarTop, {
      global: {
        plugins: [createTestingPinia(), vuetify],
        renderStubDefaultSlot: true,
      },
    }),
  );
}

function track(wrapper) {
  wrappers.push(wrapper);
  return wrapper;
}

const sidebarRow = (wrapper) => wrapper.findComponent(CodexListItem);
const rowLook = (row) => [
  row.findComponent({ name: "VListItem" }).props("prependIcon"),
  row.text(),
];
const toolbarButton = (wrapper) => wrapper.find(".readerFullscreenButton");
const shortcutKeys = (wrapper) =>
  wrapper
    .findAllComponents({ name: "VHotkey" })
    .map((hotkey) => hotkey.props("keys"));

async function pressKey(key, code, held = {}) {
  for (const type of ["keydown", "keyup"]) {
    document.body.dispatchEvent(
      new KeyboardEvent(type, { bubbles: true, code, key, ...held }),
    );
  }
  await flushPromises();
}

afterEach(() => {
  for (const wrapper of wrappers) wrapper.unmount();
  wrappers.length = 0;
  for (const [target, name] of faked) delete target[name];
  faked.length = 0;
});

describe("where the browser cannot go full screen", () => {
  test.each([
    ["no flag at all", () => {}],
    [
      "the methods but a false flag",
      () => fakeFullscreen({ isEnabled: false }),
    ],
  ])("nothing is drawn: %s", (_name, setup) => {
    setup();
    expect(sidebarRow(mountDrawer()).exists()).toBe(false);
    expect(toolbarButton(mountToolbar()).exists()).toBe(false);
    expect(shortcutKeys(mountShortcuts())).not.toContain("f");
  });

  test("the f key does nothing", async () => {
    const { request } = fakeFullscreen({ isEnabled: false });
    mountToolbar();
    await pressKey("f", "KeyF");
    expect(request).not.toHaveBeenCalled();
  });
});

describe("where it can", () => {
  test.each(["fullscreenEnabled", "webkitFullscreenEnabled"])(
    "%s draws the row, the button and the shortcut",
    (flag) => {
      fakeFullscreen({ flag });
      expect(sidebarRow(mountDrawer()).exists()).toBe(true);
      expect(toolbarButton(mountToolbar()).exists()).toBe(true);
      expect(shortcutKeys(mountShortcuts())).toContain("f");
    },
  );

  test("the sidebar row toggles it and shows the state", async () => {
    const { exit, request } = fakeFullscreen();
    const row = sidebarRow(mountDrawer());
    expect(rowLook(row)).toStrictEqual([mdiFullscreen, "Full Screen"]);

    await row.trigger("click");
    await flushPromises();
    expect(request).toHaveBeenCalledOnce();
    expect(rowLook(row)).toStrictEqual([mdiFullscreenExit, "Exit Full Screen"]);

    await row.trigger("click");
    await flushPromises();
    expect(exit).toHaveBeenCalledOnce();
    expect(rowLook(row)).toStrictEqual([mdiFullscreen, "Full Screen"]);
  });

  test("the toolbar button toggles it and shows the state", async () => {
    const { exit, request } = fakeFullscreen();
    const wrapper = mountToolbar();
    const look = () => {
      const {
        "aria-label": label,
        icon,
        title,
      } = toolbarButton(wrapper).attributes();
      return { icon, label, title };
    };
    const off = {
      icon: mdiFullscreen,
      label: "Full Screen",
      title: "Full Screen",
    };
    const on = {
      icon: mdiFullscreenExit,
      label: "Exit Full Screen",
      title: "Exit Full Screen",
    };
    expect(look()).toStrictEqual(off);

    await toolbarButton(wrapper).trigger("click");
    await flushPromises();
    expect(request).toHaveBeenCalledOnce();
    expect(look()).toStrictEqual(on);

    await toolbarButton(wrapper).trigger("click");
    await flushPromises();
    expect(exit).toHaveBeenCalledOnce();
    expect(look()).toStrictEqual(off);
  });

  test("one control's change shows in the other", async () => {
    fakeFullscreen();
    const row = sidebarRow(mountDrawer());
    const toolbar = mountToolbar();
    await toolbarButton(toolbar).trigger("click");
    await flushPromises();
    expect(row.text()).toBe("Exit Full Screen");
  });

  test("a refusal changes nothing", async () => {
    const { request } = fakeFullscreen({ isRefused: true });
    const wrapper = mountToolbar();
    await toolbarButton(wrapper).trigger("click");
    await flushPromises();
    expect(request).toHaveBeenCalledOnce();
    expect(toolbarButton(wrapper).attributes("title")).toBe("Full Screen");
  });

  test.each([
    ["f", {}],
    ["F", { shiftKey: true }],
  ])("%s toggles it", async (key, held) => {
    const { exit, request } = fakeFullscreen();
    mountToolbar();
    await pressKey(key, "KeyF", held);
    expect(request).toHaveBeenCalledOnce();
    await pressKey(key, "KeyF", held);
    expect(exit).toHaveBeenCalledOnce();
  });

  test.each([
    ["Cmd", { metaKey: true }],
    ["Ctrl", { ctrlKey: true }],
  ])("%s and F is left to the browser", async (_name, held) => {
    const { request } = fakeFullscreen();
    mountToolbar();
    await pressKey("f", "KeyF", held);
    expect(request).not.toHaveBeenCalled();
  });

  test("Escape leaves full screen first and closes the book second", async () => {
    fakeFullscreen();
    const wrapper = mountToolbar();
    const close = vi.spyOn(wrapper.vm.$refs.closeBook.$el, "click");
    await pressKey("f", "KeyF");
    await pressKey("Escape", "Escape");
    expect(close).not.toHaveBeenCalled();

    await document.exitFullscreen();
    await pressKey("Escape", "Escape");
    expect(close).toHaveBeenCalledOnce();
  });
});

export default {};
