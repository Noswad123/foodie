import { foodieThemeColors, withBrandingRevision } from "~/lib/branding";

export interface ThemeConfig {
  lightPrimary: string;
  lightAccent: string;
  lightSecondary: string;
  lightSuccess: string;
  lightInfo: string;
  lightWarning: string;
  lightError: string;
  darkPrimary: string;
  darkAccent: string;
  darkSecondary: string;
  darkSuccess: string;
  darkInfo: string;
  darkWarning: string;
  darkError: string;
}

let __cachedTheme: ThemeConfig | undefined;

async function fetchTheme(revision: string): Promise<ThemeConfig | undefined> {
  const route = withBrandingRevision("/api/app/about/theme", revision);

  try {
    const response = await fetch(route);
    const data = await response.json();
    return data as ThemeConfig;
  }
  catch {
    return undefined;
  }
}

export default defineNuxtPlugin({
  dependsOn: ["app-info"],
  setup(nuxtApp) {
    nuxtApp.hook("vuetify:before-create", async ({ vuetifyOptions }) => {
      let theme = __cachedTheme;
      if (!theme) {
        theme = await fetchTheme(nuxtApp.$config.public.FOODIE_BRANDING_REVISION);
        __cachedTheme = theme;
      }
      const light = foodieThemeColors(nuxtApp.$appInfo.brandingName, false);
      const dark = foodieThemeColors(nuxtApp.$appInfo.brandingName, true);
      const defaults = nuxtApp.$config.public.themes;
      vuetifyOptions.theme = {
        defaultTheme: nuxtApp.$config.public.useDark ? "dark" : "light",
        variations: {
          colors: ["primary", "accent", "secondary", "success", "info", "warning", "error", "background"],
          lighten: 3,
          darken: 3,
        },
        themes: {
          light: {
            dark: false,
            colors: {
              ...light,
              primary: theme?.lightPrimary ?? defaults.light.primary,
              accent: theme?.lightAccent ?? defaults.light.accent,
              secondary: theme?.lightSecondary ?? defaults.light.secondary,
              success: theme?.lightSuccess ?? defaults.light.success,
              info: theme?.lightInfo ?? defaults.light.info,
              warning: theme?.lightWarning ?? defaults.light.warning,
              error: theme?.lightError ?? defaults.light.error,
            },
          },
          dark: {
            dark: true,
            colors: {
              ...dark,
              primary: theme?.darkPrimary ?? defaults.dark.primary,
              accent: theme?.darkAccent ?? defaults.dark.accent,
              secondary: theme?.darkSecondary ?? defaults.dark.secondary,
              success: theme?.darkSuccess ?? defaults.dark.success,
              info: theme?.darkInfo ?? defaults.dark.info,
              warning: theme?.darkWarning ?? defaults.dark.warning,
              error: theme?.darkError ?? defaults.dark.error,
              background: dark.background ?? "#1E1E1E",
              surface: dark.surface ?? "#1E1E1E",
            },
          },
        },
      };
    });
  },
});
