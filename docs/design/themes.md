# Themes and Appearance

## Available Themes

| Name | Key | Intended feel | Default |
|---|---|---|---|
| Royal Silver | `royal-silver` | Neutral silver surfaces with restrained accent (original light default) | Yes |
| Midnight Azure | `midnight-azure` | Deep blue-accented surfaces for focused analytics work | No |
| Forest Sage | `forest-sage` | Calm green/sage surfaces for reading and research | No |
| Warm Sandstone | `warm-sandstone` | Warm neutral surfaces for comfortable long sessions | No |

Each theme supports **Light** and **Dark** palettes. Users also select **Follow System**, which applies the OS `prefers-color-scheme` setting and listens for changes.

## Implementation

- **Theme provider:** `frontend/src/lib/theme.tsx`
  - Types: `ThemeName = "royal-silver" | "midnight-azure" | "forest-sage" | "warm-sandstone"`, `ThemeMode = "light" | "dark" | "system"` (stored resolved value remains `resolvedTheme: "light" | "dark"`).
  - Metadata: `THEME_OPTIONS` (label, description, light/dark swatches).
  - Defaults: `DEFAULT_THEME_NAME = "royal-silver"`, `DEFAULT_THEME_MODE = "system"` (with fallback to light when the OS has no preference).
  - Persistence keys: `synaptix_theme_name_v1` and `synaptix_theme_mode_v1` in `localStorage`. Legacy `synaptix_theme_pref_v3` (`light`/`dark`) is migrated on first load.
  - Actions: `setThemeName`, `setThemeMode`, `restoreDefaultTheme` (resets Royal Silver + Follow System), `applyHtmlTheme` sets `<html data-theme="..." class="light|dark">`.
- **Palettes:** `frontend/src/app/globals.css`
  - Eight variable blocks: `:root` / `html.light[data-theme="royal-silver"]`, `html.dark[data-theme="royal-silver"]`, and light/dark variants for `midnight-azure`, `forest-sage` and `warm-sandstone`.
  - Existing semantic Tailwind tokens (`bg-surface`, `text-ink`, `border-border-subtle`, `accent`, etc.) resolve through these variables, so pages inherit the active theme without per-page colour changes.
- **Settings UI:** `frontend/src/app/w/[workspaceId]/settings/page.tsx` → Appearance section:
  - Four theme preview cards showing Light/Dark swatches and active state.
  - Light / Dark / Follow System mode cards with active-mode summary text.
  - **Restore default** action.
- **Charts:** `frontend/src/components/EChartView.tsx` uses `CHART_PALETTES[themeName][resolvedTheme]` (axis, grid, text, tooltip and categorical series colours) so charts respond to both theme and light/dark mode.
- **Navigation and landing:** `WorkspaceShell.tsx` and `app/page.tsx` use `setThemeMode` from the theme provider. No new dependencies or environment variables are required.

## Verification Status

- Passed: `npm run lint`, `npm run typecheck`, `npm run build` (16 routes).
- Not yet done: manual visual review of all four themes in Light/Dark/System across landing, dashboard, assistant, data studio, policy centre and settings previews; automated visual regression tests are not set up.
