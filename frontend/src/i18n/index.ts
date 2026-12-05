// UI translations (F7.1): i18next with ICU message format. The app is French-only (#341): one
// catalogue, no language choice. Tests also get the pseudo-locale fr-XA, built from French, to
// catch text written outside the catalogue (src/i18n/__tests__/pseudoLocale.test.tsx).
import i18n from 'i18next'
import ICU from 'i18next-icu'
import { initReactI18next } from 'react-i18next'
import fr from '../locales/fr/translation.json'
import { pseudoLocalizeTree } from './pseudo'

export const PSEUDO_LOCALE = 'fr-XA'
const TESTING = import.meta.env.MODE === 'test'

i18n.on('languageChanged', lng => {
  if (typeof document !== 'undefined') document.documentElement.lang = lng
})

void i18n
  .use(ICU)
  .use(initReactI18next)
  .init({
    resources: {
      fr: { translation: fr },
      ...(TESTING ? { [PSEUDO_LOCALE]: { translation: pseudoLocalizeTree(fr) } } : {}),
    },
    lng: 'fr',
    fallbackLng: 'fr',
    supportedLngs: TESTING ? ['fr', PSEUDO_LOCALE] : ['fr'],
    interpolation: { escapeValue: false },
    returnNull: false,
    // Resources are bundled: initialise synchronously so the first render is translated.
    initAsync: false,
  })

export default i18n
