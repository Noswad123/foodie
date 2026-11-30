export const FOODIE_BRANDING_REVISION = "foodie-identity-v1";
export const FOODIE_SOURCE_URL = "/foodie-source.tar.gz";

export function isFoodie(brandingName?: string): boolean {
  return brandingName === "Foodie";
}

export function withBrandingRevision(url: string, revision: string): string {
  const hashIndex = url.indexOf("#");
  const path = hashIndex < 0 ? url : url.slice(0, hashIndex);
  const hash = hashIndex < 0 ? "" : url.slice(hashIndex);
  return `${path}${path.includes("?") ? "&" : "?"}brandingRevision=${encodeURIComponent(revision)}${hash}`;
}

export function foodieWordmarkUrl(dark: boolean, revision: string): string {
  return withBrandingRevision(`/branding/foodie-logo${dark ? "-dark" : ""}.svg`, revision);
}

export function brandedTitle(title: string | undefined, brand: string): string {
  return !title || title === brand ? brand : `${title} | ${brand}`;
}

export function foodieThemeColors(brand: string | undefined, dark: boolean): Record<string, string> {
  if (!isFoodie(brand)) return {};

  return {
    primary: dark ? "#6ED8C3" : "#142C38",
    accent: "#F4C66A",
    secondary: dark ? "#F4C66A" : "#6ED8C3",
    "on-primary": dark ? "#142C38" : "#FFF8EA",
    "on-accent": "#142C38",
    "on-secondary": "#142C38",
    background: dark ? "#0B1D27" : "#FFF8EA",
    "on-background": dark ? "#FFF8EA" : "#142C38",
    surface: dark ? "#142C38" : "#FFFFFF",
    "on-surface": dark ? "#FFF8EA" : "#142C38",
    "surface-bright": dark ? "#294A54" : "#FFFFFF",
    "on-surface-bright": dark ? "#FFF8EA" : "#142C38",
    "surface-light": dark ? "#294A54" : "#FFF8EA",
    "on-surface-light": dark ? "#FFF8EA" : "#142C38",
    "surface-variant": dark ? "#294A54" : "#142C38",
    "on-surface-variant": "#FFF8EA",
    "foodie-header": "#142C38",
    "on-foodie-header": "#FFF8EA",
  };
}
