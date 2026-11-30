<template>
  <div v-if="isFoodie($appInfo.brandingName)" class="text-caption text-center pa-3">
    <span v-if="attribution">Powered by <a href="https://mealie.io/">Mealie</a>. </span>
    <a :href="FOODIE_SOURCE_URL" download>{{ $t('about.download-foodie-source') }}</a>
  </div>
</template>

<script setup lang="ts">
import { FOODIE_SOURCE_URL, isFoodie } from "~/lib/branding";

withDefaults(defineProps<{ attribution?: boolean }>(), { attribution: false });
</script>

<style scoped>
a {
  color: inherit;
  text-decoration: underline;
  text-underline-offset: 0.15em;
}
</style>
