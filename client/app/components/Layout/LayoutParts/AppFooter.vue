<template>
  <v-footer
    :color="$appInfo.brandingName === 'Foodie' ? 'foodie-header' : 'primary'"
    padless
    app
  >
    <v-row
      justify="center"
      align="center"
      density="comfortable"
      no-gutters
    >
      <v-col
        class="py-2 text-center white--text"
        cols="12"
      >
        <v-btn
          color="white"
          icon
          href="https://github.com/mealie-recipes/mealie"
          target="_blank"
        >
          <v-icon>
            {{ $globals.icons.github }}
          </v-icon>
        </v-btn>
        {{ new Date().getFullYear() }} — <strong> Mealie </strong>
        <BaseFoodieSource />
      </v-col>
    </v-row>
  </v-footer>
</template>
