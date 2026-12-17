/// <reference types="vite/client" />

interface KaatloRuntimeConfig {
  turnstileSiteKey?: string;
  supportEmail?: string;
}

interface Window {
  __KAATLO_CONFIG__?: KaatloRuntimeConfig;
}
