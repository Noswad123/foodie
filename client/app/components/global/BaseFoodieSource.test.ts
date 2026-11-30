import { mount } from "@vue/test-utils";
import { describe, expect, test } from "vitest";
import BaseFoodieSource from "./BaseFoodieSource.vue";

describe("Foodie corresponding source", () => {
  test.each(["Foodie", "Mealie"])("shows the download only for Foodie, not %s", (brand) => {
    const wrapper = mount(BaseFoodieSource, {
      props: { attribution: true },
      global: { mocks: { $appInfo: { brandingName: brand } } },
    });
    try {
      if (brand === "Foodie") {
        expect(wrapper.get('a[download]').attributes("href")).toBe("/foodie-source.tar.gz");
        expect(wrapper.get('a[download]').text()).toBe("Download Foodie Source (AGPL-3.0)");
        expect(wrapper.text()).toContain("Powered by Mealie");
        expect(wrapper.get('a[href="https://mealie.io/"]').text()).toBe("Mealie");
      }
      else {
        expect(wrapper.find("a").exists()).toBe(false);
      }
    }
    finally {
      wrapper.unmount();
    }
  });
});
