// Interface text in English, Sinhala and Tamil, from the files in src/locales/.
// A language is used only once a native speaker has marked its file reviewed; until then,
// and for any missing string, the interface falls back to English and says so.
// Nothing is machine-translated at runtime, and level words and warnings stay as written.
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import en from "./locales/en.json";
import si from "./locales/si.json";
import ta from "./locales/ta.json";

export type Lang = "en" | "si" | "ta";
export type Key = keyof typeof en.strings;

interface LocaleFile {
  language: string;
  name: string;
  reviewed: boolean;
  strings: Partial<Record<Key, string>>;
}

export const LOCALES: Record<Lang, LocaleFile> = { en, si, ta };
export const LANGS: Lang[] = ["en", "si", "ta"];
const STORAGE_KEY = "flood-lang";

/** The text to show for a key: the chosen language only if its file is reviewed. */
export function translate(lang: Lang, key: Key, locales: Record<Lang, LocaleFile> = LOCALES): string {
  const file = locales[lang];
  if (lang !== "en" && file.reviewed && file.strings[key]) return file.strings[key] as string;
  return locales.en.strings[key] ?? key;
}

/** True when the chosen language is waiting for review, so English is shown instead. */
export function underReview(lang: Lang, locales: Record<Lang, LocaleFile> = LOCALES): boolean {
  return lang !== "en" && !locales[lang].reviewed;
}

function readLang(storage: Storage | undefined): Lang {
  try {
    const v = storage?.getItem(STORAGE_KEY);
    return v === "si" || v === "ta" ? v : "en";
  } catch {
    return "en";
  }
}

interface I18n {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (key: Key) => string;
  reviewing: boolean;
}

const I18nContext = createContext<I18n>({ lang: "en", setLang: () => undefined, t: (k) => translate("en", k), reviewing: false });

export function LanguageProvider({ children, storage }: { children: ReactNode; storage?: Storage }) {
  const store = storage ?? (typeof window !== "undefined" ? window.localStorage : undefined);
  const [lang, setLangState] = useState<Lang>(() => readLang(store));
  const value = useMemo<I18n>(
    () => ({
      lang,
      setLang: (l) => {
        setLangState(l);
        try {
          store?.setItem(STORAGE_KEY, l);
        } catch {
          /* private mode: the choice lasts for this visit */
        }
      },
      t: (k) => translate(lang, k),
      reviewing: underReview(lang),
    }),
    [lang, store],
  );
  // The page's language is what is actually shown: English while a translation is under review.
  useEffect(() => {
    document.documentElement.lang = underReview(lang) ? "en" : lang;
  }, [lang]);
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export const useI18n = () => useContext(I18nContext);

export function LanguageSwitcher() {
  const { lang, setLang, t } = useI18n();
  // With one finished language there is nothing to choose.
  const ready = LANGS.filter((l) => l === "en" || l === lang || LOCALES[l].reviewed);
  if (ready.length < 2) return null;
  return (
    <label className="tool-select">
      <span className="tool-label">{t("header.language")}</span>
      <select value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
        {ready.map((l) => (
          <option key={l} value={l} lang={l}>
            {LOCALES[l].name}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Shown under the header while the chosen language waits for a native speaker's review. */
export function TranslationNote() {
  const { lang, reviewing } = useI18n();
  if (!reviewing) return null;
  return (
    <p className="translation-note" role="status">
      <span lang={lang}>{LOCALES[lang].name}</span>: translation under review by a native speaker, so the interface is
      shown in English for now.
    </p>
  );
}
