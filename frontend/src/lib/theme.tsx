"use client";

import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";

export type ThemeName =
  | "royal-silver"
  | "midnight-azure"
  | "forest-sage"
  | "warm-sandstone";
export type ThemeMode = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";
export type AudienceProfile = "student" | "corporate" | "researcher";

export interface ThemeOption {
  id: ThemeName;
  title: string;
  desc: string;
  swatches: [string, string, string, string];
}

/** Central catalogue of the four selectable Synaptix themes. */
export const THEME_OPTIONS: ThemeOption[] = [
  {
    id: "royal-silver",
    title: "Royal Silver (default)",
    desc: "Pearl white, silver grey and charcoal with restrained royal blue accents.",
    swatches: ["#F4F5F7", "#FFFFFF", "#34528A", "#252C38"],
  },
  {
    id: "midnight-azure",
    title: "Midnight Azure",
    desc: "Deep navy and slate blue with cool silver surfaces and azure accents.",
    swatches: ["#0B1626", "#EEF2F8", "#1F5F9E", "#122236"],
  },
  {
    id: "forest-sage",
    title: "Forest Sage",
    desc: "Muted forest green and sage with warm off-white surfaces.",
    swatches: ["#F7F7F2", "#2F6B4F", "#D8DDD2", "#1E2A22"],
  },
  {
    id: "warm-sandstone",
    title: "Warm Sandstone",
    desc: "Warm ivory and sand with taupe, deep brown-charcoal and muted bronze.",
    swatches: ["#FAF6EE", "#8A5A2B", "#E0D5C0", "#2E2620"],
  },
];

export const DEFAULT_THEME_NAME: ThemeName = "royal-silver";
export const DEFAULT_THEME_MODE: ThemeMode = "light";

interface AppPreferencesContextValue {
  themeName: ThemeName;
  themeMode: ThemeMode;
  resolvedTheme: ResolvedTheme;
  setThemeName: (name: ThemeName) => void;
  setThemeMode: (mode: ThemeMode) => void;
  restoreDefaultTheme: () => void;
  audience: AudienceProfile;
  setAudience: (audience: AudienceProfile) => void;
  onboardingDismissed: boolean;
  setOnboardingDismissed: (dismissed: boolean) => void;
}

const THEME_NAME_KEY = "synaptix_theme_name_v1";
const THEME_MODE_KEY = "synaptix_theme_mode_v1";
const LEGACY_THEME_KEY = "synaptix_theme_pref_v3";
const AUDIENCE_KEY = "synaptix_audience_profile";
const ONBOARDING_KEY = "synaptix_onboarding_dismissed";

const AppPreferencesContext = createContext<AppPreferencesContextValue>({
  themeName: DEFAULT_THEME_NAME,
  themeMode: DEFAULT_THEME_MODE,
  resolvedTheme: "light",
  setThemeName: () => undefined,
  setThemeMode: () => undefined,
  restoreDefaultTheme: () => undefined,
  audience: "researcher",
  setAudience: () => undefined,
  onboardingDismissed: false,
  setOnboardingDismissed: () => undefined,
});

function isThemeName(value: string | null): value is ThemeName {
  return THEME_OPTIONS.some((option) => option.id === value);
}

function resolveMode(mode: ThemeMode): ResolvedTheme {
  if (mode === "dark") return "dark";
  if (mode === "light") return "light";
  if (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches
  ) {
    return "dark";
  }
  return "light";
}

function applyHtmlTheme(name: ThemeName, resolved: ResolvedTheme) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  root.dataset.theme = name;
  root.classList.toggle("dark", resolved === "dark");
  root.classList.toggle("light", resolved === "light");
}

export function AppPreferencesProvider({ children }: { children: ReactNode }) {
  const [themeName, setThemeNameState] = useState<ThemeName>(DEFAULT_THEME_NAME);
  const [themeMode, setThemeModeState] = useState<ThemeMode>(DEFAULT_THEME_MODE);
  const [resolvedTheme, setResolvedTheme] = useState<ResolvedTheme>("light");
  const [audience, setAudienceState] = useState<AudienceProfile>("researcher");
  const [onboardingDismissed, setOnboardingDismissedState] = useState(false);

  useEffect(() => {
    const savedName = window.localStorage.getItem(THEME_NAME_KEY);
    const savedMode = window.localStorage.getItem(THEME_MODE_KEY);
    const legacy = window.localStorage.getItem(LEGACY_THEME_KEY);

    const initialName: ThemeName = isThemeName(savedName)
      ? savedName
      : DEFAULT_THEME_NAME;
    let initialMode: ThemeMode = DEFAULT_THEME_MODE;
    if (savedMode === "light" || savedMode === "dark" || savedMode === "system") {
      initialMode = savedMode;
    } else if (legacy === "light" || legacy === "dark" || legacy === "system") {
      // Migrate theme mode from the previous single-palette preference.
      initialMode = legacy;
    }

    setThemeNameState(initialName);
    setThemeModeState(initialMode);
    const resolved = resolveMode(initialMode);
    setResolvedTheme(resolved);
    applyHtmlTheme(initialName, resolved);

    // Persist migrated values so the new keys become the source of truth.
    window.localStorage.setItem(THEME_NAME_KEY, initialName);
    window.localStorage.setItem(THEME_MODE_KEY, initialMode);

    const savedAud = window.localStorage.getItem(AUDIENCE_KEY);
    if (
      savedAud === "student" ||
      savedAud === "corporate" ||
      savedAud === "researcher"
    ) {
      setAudienceState(savedAud);
    }

    setOnboardingDismissedState(
      window.localStorage.getItem(ONBOARDING_KEY) === "true",
    );

    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const onSystemChange = () => {
      if (window.localStorage.getItem(THEME_MODE_KEY) === "system") {
        const nextResolved = resolveMode("system");
        const currentName = window.localStorage.getItem(THEME_NAME_KEY);
        setResolvedTheme(nextResolved);
        applyHtmlTheme(isThemeName(currentName) ? currentName : DEFAULT_THEME_NAME, nextResolved);
      }
    };
    mq.addEventListener("change", onSystemChange);
    return () => mq.removeEventListener("change", onSystemChange);
  }, []);

  const setThemeName = useCallback(
    (name: ThemeName) => {
      setThemeNameState(name);
      window.localStorage.setItem(THEME_NAME_KEY, name);
      applyHtmlTheme(name, resolvedTheme);
    },
    [resolvedTheme],
  );

  const setThemeMode = useCallback(
    (mode: ThemeMode) => {
      setThemeModeState(mode);
      window.localStorage.setItem(THEME_MODE_KEY, mode);
      const resolved = resolveMode(mode);
      setResolvedTheme(resolved);
      applyHtmlTheme(themeName, resolved);
    },
    [themeName],
  );

  const restoreDefaultTheme = useCallback(() => {
    setThemeNameState(DEFAULT_THEME_NAME);
    setThemeModeState(DEFAULT_THEME_MODE);
    window.localStorage.setItem(THEME_NAME_KEY, DEFAULT_THEME_NAME);
    window.localStorage.setItem(THEME_MODE_KEY, DEFAULT_THEME_MODE);
    setResolvedTheme("light");
    applyHtmlTheme(DEFAULT_THEME_NAME, "light");
  }, []);

  const setAudience = useCallback((next: AudienceProfile) => {
    setAudienceState(next);
    window.localStorage.setItem(AUDIENCE_KEY, next);
  }, []);

  const setOnboardingDismissed = useCallback((dismissed: boolean) => {
    setOnboardingDismissedState(dismissed);
    window.localStorage.setItem(ONBOARDING_KEY, dismissed ? "true" : "false");
  }, []);

  return (
    <AppPreferencesContext.Provider
      value={{
        themeName,
        themeMode,
        resolvedTheme,
        setThemeName,
        setThemeMode,
        restoreDefaultTheme,
        audience,
        setAudience,
        onboardingDismissed,
        setOnboardingDismissed,
      }}
    >
      {children}
    </AppPreferencesContext.Provider>
  );
}

export function useAppPreferences(): AppPreferencesContextValue {
  return useContext(AppPreferencesContext);
}
