import { mount } from "@vue/test-utils";
import { afterEach, describe, expect, test, vi } from "vitest";
import { nextTick, ref, type Ref } from "vue";
import AppLogo from "./AppLogo.vue";

const theme = vi.hoisted(() => ({ current: undefined as unknown }));
vi.mock("vuetify", () => ({ useTheme: () => theme }));

afterEach(() => vi.unstubAllGlobals());

describe("AppLogo wordmark", () => {
  function mountLogo(brand = "Foodie", dark = false) {
    theme.current = ref({ dark: false });
    vi.stubGlobal("useRuntimeConfig", () => ({ public: { FOODIE_BRANDING_REVISION: "build-123" } }));
    return mount(AppLogo, {
      props: { wordmark: true, dark, size: 56 },
      global: { mocks: { $appInfo: { brandingName: brand } } },
    });
  }

  test("renders a full wordmark without an avatar or duplicate name", async () => {
    const wrapper = mountLogo();
    try {
      expect(wrapper.get("img").attributes()).toMatchObject({
        src: "/branding/foodie-logo.svg?brandingRevision=build-123",
        alt: "Foodie",
        width: "560",
        height: "160",
      });
      expect(wrapper.text()).toBe("");
      expect(wrapper.find(".icon-container").exists()).toBe(false);
      (theme.current as Ref<{ dark: boolean }>).value.dark = true;
      await nextTick();
      expect(wrapper.get("img").attributes("src")).toContain("foodie-logo-dark.svg");
    }
    finally {
      wrapper.unmount();
    }
  });

  test("uses cream lettering on the navy header in light mode", () => {
    const wrapper = mountLogo("Foodie", true);
    try {
      expect(wrapper.get("img").attributes("src")).toContain("foodie-logo-dark.svg");
    }
    finally {
      wrapper.unmount();
    }
  });

  test("keeps the runtime name for other brands", () => {
    const wrapper = mountLogo("Other");
    try {
      expect(wrapper.text()).toBe("Other");
      expect(wrapper.find("img").exists()).toBe(false);
    }
    finally {
      wrapper.unmount();
    }
  });
});
