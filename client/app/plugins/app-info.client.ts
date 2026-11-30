import axios from "axios";
import type { AppInfo } from "~/lib/api/types/admin";
import { brandedTitle, isFoodie, withBrandingRevision } from "~/lib/branding";

export default defineNuxtPlugin({
  name: "app-info",
  async setup() {
    const { data } = await axios.get<AppInfo>("/api/app/about");
    data.brandingName ||= "Foodie";
    const revision = useRuntimeConfig().public.FOODIE_BRANDING_REVISION;
    if (data.brandingLogoUrl) {
      data.brandingLogoUrl = withBrandingRevision(data.brandingLogoUrl, revision);
    }

    useHead({
      title: data.brandingName,
      titleTemplate: title => brandedTitle(title, data.brandingName!),
      link: data.brandingLogoUrl && !isFoodie(data.brandingName)
        ? [
            { rel: "icon", href: data.brandingLogoUrl },
            { rel: "shortcut icon", href: data.brandingLogoUrl },
          ]
        : [],
    });

    return {
      provide: {
        appInfo: data,
      },
    };
  },
});
