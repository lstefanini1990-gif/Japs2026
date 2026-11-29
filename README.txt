JAPAN 2026 — iPhone travel companion

FILES: index.html (standalone preview), manifest.webmanifest, sw.js, icon-192.png, icon-512.png.

INSTALL FOR FREE USING GITHUB PAGES
1. On a computer, unzip Japan-2026-iPhone.zip. Sign into https://github.com and create a new PUBLIC repository, e.g. japan-2026.
2. Use Add file > Upload files. Upload the five application files listed above to the repository root (not a nested folder). Commit changes. Do not upload your private backup JSON or any personal booking references to the public repository.
3. Open repository Settings > Pages. Under Build and deployment, select Deploy from a branch, choose main and / (root), and Save.
4. Once the Pages site is published, open its HTTPS address on your iPhone in Safari. It normally looks like https://YOUR-USERNAME.github.io/japan-2026/ (replace the username and repository name).
5. Tap Share (or Safari menu > Share), then Add to Home Screen. Open the new icon online once. In More, check the cache status. Then test airplane mode. If the app doesn't work offline yet, reopen it online and reload.
6. Export a JSON backup regularly from More. Import it when changing devices or installations. Photos are compressed and stored locally; local storage is limited, so keep backups. Your changes are not uploaded to GitHub.

PREVIEW: Open index.html on a computer in a browser. The same file can be tried on iPhone, but local file previews may not execute scripts or persist data. Offline PWA installation requires HTTPS. The app does not include live opening hours, bookings, automatic directions, cloud sync, or downloaded maps. Google Maps and Tabelog links are external and need internet.

DATA: The itinerary uses earlier conversation plans; suggested times and unverified details are labelled. Some conference days have placeholders. No actual attraction photos are bundled; the app has original decorative artwork and lets you attach your own photos to activities. A public Pages deployment exposes the preloaded itinerary, so use a trusted private HTTPS hosting solution instead if itinerary privacy is important. Never upload sensitive personal details or JSON backups to a public repository.

VERSION 2 — Planner snapshot revision 154
The public seed now includes all itinerary days, activities, restaurants, transport, shopping and reservation records, with accommodation identifiers and booking costs omitted. It is a point-in-time copy, not a live connection. Existing local v1 data is retained under its old storage key; the v2 app carries forward activity photos and completion flags, shopping completion, local-only records, daily notes and expenses. Prior edits to existing seed records are available in the pre-upgrade backup. Export it from More before changing devices. Public GitHub Pages must never contain private booking identifiers or personal documents.

VERSION 2.1 — Refresh itinerary
Tap Refresh itinerary on the main itinerary or More while online. The app reads the latest published index.html seed and merges against the last downloaded baseline by record ID and field. Local-only records, notes, photos, checklist state, expenses and edits stay local; conflicting simultaneous edits retain the phone version and are reported. Untouched deleted published records are removed. The public seed must be republished after private planner changes; refresh is one-way and does not upload local phone edits. No authentication tokens are embedded.
