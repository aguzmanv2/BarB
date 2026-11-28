import type { Href, useRouter } from 'expo-router';

/** "Volver" que no falla si no hay pantalla anterior (p. ej. tras recargar la app en esa pantalla). */
export function volver(router: ReturnType<typeof useRouter>, alternativa: Href) {
  if (router.canGoBack()) router.back();
  else router.replace(alternativa);
}
