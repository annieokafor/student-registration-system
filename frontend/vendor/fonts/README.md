Self-hosted web fonts, downloaded once from the Fontsource CDN (cdn.jsdelivr.net/fontsource) so the app
makes no third-party font requests. All are licensed under the SIL Open Font License 1.1; the licence
texts are next to the files.

| Family | Use | Files |
|---|---|---|
| Bricolage Grotesque (variable, 200–800) | Headings, wordmark, buttons | `bricolage-grotesque-*-var.woff2` |
| Atkinson Hyperlegible (400, 700, 400 italic) | Body text, forms | `atkinson-hyperlegible-*.woff2` |
| IBM Plex Mono (500) | Course codes, numbers, timers | `ibm-plex-mono-*.woff2` |

Each family has a `latin` and a `latin-ext` file; `assets/fonts.css` loads the right one per character.
