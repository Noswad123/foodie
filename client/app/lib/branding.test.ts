import { describe, expect, test } from "vitest";
import { brandedTitle, FOODIE_BRANDING_REVISION, foodieThemeColors, foodieWordmarkUrl, isFoodie, withBrandingRevision } from "./branding";

function luminance(hex: string): number {
  const channels = hex.slice(1).match(/../g)!.map((channel) => {
    const value = Number.parseInt(channel, 16) / 255;
    return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
  });
  return channels[0]! * 0.2126 + channels[1]! * 0.7152 + channels[2]! * 0.0722;
}

describe("Foodie identity", () => {
  test("uses an exact runtime brand guard", () => {
    expect(isFoodie("Foodie")).toBe(true);
    expect(isFoodie("Mealie")).toBe(false);
    expect(foodieThemeColors("Other", false)).toEqual({});
    expect(foodieThemeColors(undefined, true)).toEqual({});
  });

  test.each([false, true])("keeps text contrast at WCAG AA in dark=%s", (dark) => {
    const colors = foodieThemeColors("Foodie", dark);
    for (const token of ["primary", "accent", "secondary", "background", "surface", "surface-bright", "surface-light", "surface-variant", "foodie-header"]) {
      const first = luminance(colors[token]!);
      const second = luminance(colors[`on-${token}`]!);
      expect((Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05)).toBeGreaterThanOrEqual(4.5);
    }
    expect(colors["foodie-header"]).toBe("#142C38");
    for (const semantic of ["error", "success", "warning", "info"]) {
      expect(colors).not.toHaveProperty(semantic);
    }
  });

  test("uses cream and navy canvases with mint dark-mode actions", () => {
    expect(foodieThemeColors("Foodie", false)).toMatchObject({ background: "#FFF8EA", surface: "#FFFFFF", primary: "#142C38" });
    expect(foodieThemeColors("Foodie", true)).toMatchObject({ background: "#0B1D27", surface: "#142C38", primary: "#6ED8C3" });
  });

  test("adds a revision without losing a query or fragment", () => {
    expect(withBrandingRevision("/api/app/about/theme", FOODIE_BRANDING_REVISION))
      .toBe("/api/app/about/theme?brandingRevision=foodie-identity-v1");
    expect(withBrandingRevision("/api/media/logo.svg?size=40#logo", "build 2&3"))
      .toBe("/api/media/logo.svg?size=40&brandingRevision=build%202%263#logo");
  });

  test("selects full wordmarks for each surface", () => {
    expect(foodieWordmarkUrl(false, "abc")).toBe("/branding/foodie-logo.svg?brandingRevision=abc");
    expect(foodieWordmarkUrl(true, "abc")).toBe("/branding/foodie-logo-dark.svg?brandingRevision=abc");
  });

  test("adds the runtime brand once to page titles", () => {
    expect(brandedTitle(undefined, "Foodie")).toBe("Foodie");
    expect(brandedTitle("Foodie", "Foodie")).toBe("Foodie");
    expect(brandedTitle("Login", "Foodie")).toBe("Login | Foodie");
    expect(brandedTitle("Login", "Other")).toBe("Login | Other");
  });
});
