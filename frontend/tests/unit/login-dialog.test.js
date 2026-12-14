/*
 * Tests for the login/register dialog's client-side validation.
 *
 *   - The password minimum applies in register mode only; login accepts any
 *     non-empty password (the server decides).
 *   - The minimum comes from the generated ``limits.json``, which the
 *     server derives from the same constant it enforces, so a hardcoded
 *     4 in the component can never drift from it again (#867).
 *   - The password field is a VPasswordInput: masked until its show button
 *     is pressed, and still focusable from the username's Enter key.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";

import LIMITS from "@/choices/limits.json";
import AuthLoginDialog from "@/components/auth/login-dialog.vue";
import vuetify from "@/plugins/vuetify";

const MIN = LIMITS.passwordMinLength;
const VDialogStub = { name: "VDialog", template: "<div><slot /></div>" };

function mountDialog() {
  const pinia = createTestingPinia({
    initialState: {
      auth: {
        showLoginDialog: true,
        adminFlags: {
          registration: true,
          registerVerification: false,
          oidcEnabled: false,
        },
      },
    },
  });
  return mount(AuthLoginDialog, {
    global: {
      plugins: [vuetify, pinia],
      stubs: {
        VDialog: VDialogStub,
        SubmitFooter: true,
        CodexListItem: true,
        SsoLoginButton: true,
        ResetPasswordRequestDialog: true,
      },
    },
  });
}

async function validateWith(wrapper, { registerMode, password }) {
  wrapper.vm.registerMode = registerMode;
  await wrapper.vm.$nextTick();
  wrapper.vm.credentials.username = "alice";
  wrapper.vm.credentials.password = password;
  wrapper.vm.credentials.passwordConfirm = password;
  await flushPromises();
  const { valid, errors } = await wrapper.vm.$refs.form.validate();
  return { valid, messages: errors.flatMap((e) => e.errorMessages) };
}

describe("AuthLoginDialog password minimum", () => {
  test("register mode rejects a password shorter than the store minimum", async () => {
    const { valid, messages } = await validateWith(mountDialog(), {
      registerMode: true,
      password: "a".repeat(MIN - 1),
    });
    expect(valid).toBe(false);
    expect(messages).toContain(`Password must be at least ${MIN} characters`);
  });

  test("register mode accepts a password at the minimum", async () => {
    const { valid } = await validateWith(mountDialog(), {
      registerMode: true,
      password: "a".repeat(MIN),
    });
    expect(valid).toBe(true);
  });

  test("login mode does not enforce the minimum", async () => {
    const { valid } = await validateWith(mountDialog(), {
      registerMode: false,
      password: "a".repeat(MIN - 1),
    });
    expect(valid).toBe(true);
  });
});

describe("AuthLoginDialog show password", () => {
  test("the password is masked until its show button is pressed", async () => {
    const wrapper = mountDialog();
    // An unresolved <v-password-input> only warns; this fails instead.
    const field = wrapper.findComponent({ name: "VPasswordInput" });
    expect(field.exists()).toBe(true);
    const input = field.find("input");
    expect(input.attributes("type")).toBe("password");
    await field.find(".v-password-input__toggle").trigger("click");
    expect(input.attributes("type")).toBe("text");
  });

  test("the username's Enter key can still focus it", () => {
    // $refs.password.focus() relies on the component forwarding its input.
    const wrapper = mountDialog();
    expect(wrapper.vm.$refs.password.focus).toBeTypeOf("function");
  });
});

export default {};
