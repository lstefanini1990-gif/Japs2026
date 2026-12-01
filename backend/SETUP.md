# Japan 2026 shared synchronization (v3.5)

Status: project and database provisioned; traveller accounts and end-to-end testing are pending. Offline mode continues to work without a cloud connection.

## Administrator setup
1. Create a Supabase project on the Free plan. Keep project database credentials and service-role/secret keys private. Do not commit any credentials or traveller data to GitHub.
2. Run `backend/japan-trip-sync.sql` as the database administrator in the SQL editor.
3. Create two authorized, confirmed email/password users in Authentication. Disable public self-registration if not needed. Generate a random trip UUID and insert membership rows for those two user IDs only into `public.japan_trip_members`.
4. Verify row-level security with authenticated and unauthorized users: authorized members can read their trip; unauthorized users cannot read or commit it; direct writes are blocked; commits with stale revisions fail.
5. On each traveller's phone, export a backup of the current Japan app. Open More > Shared trip sync and sign in with their own authorized email and password. Build 3.5.1 preconfigures the public project endpoint and publishable key, and discovers their trip membership after authentication. No private trip ID is embedded in GitHub. Passwords and tokens are not stored persistently by this app.
6. The first traveller explicitly initializes the empty trip after checking the data. The other traveller selects Start shared sync, reviews any conflicts, and verifies the merged result. Do not initialize twice.
7. Test a harmless checklist edit in both directions, a simultaneous edit, a disconnected edit and reconnect, and confirm the private planner bridge before relying on cloud sync.

## Design and limitations
- The shared snapshot includes activities, booking and restaurant records, shopping, expenses, notes, inline photos, custom map pins and travel-tool data. Local undo history and baseline metadata are excluded.
- Revision checks and three-way merge avoid silent overwrites. Conflicting fields require a decision. A maximum of 20 cloud revisions is retained.
- Current implementation polls every 30 seconds in the foreground while signed in. Offline edits remain in browser storage; sign in again after closing the app. No background push.
- The snapshot limit is 8 MiB and browser storage may have a lower limit. Separate private object storage for photos is a follow-up improvement.
- This is a new backend, not a direct API connection to the pre-existing private planner. The existing ChatGPT planner connector is unchanged. Before enabling automatic planner-to-cloud updates, establish an authenticated bridge or migrate the planner as the single authoritative source. Do not publish private data in the public GitHub snapshot.
- App installation, account authorization, live end-to-end testing and private data migration are not completed by adding this code.
