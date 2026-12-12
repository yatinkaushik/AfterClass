# Physical mobile testing follow-up

## Reported issues and root causes

- **Photo/prompt compliments missing from chat:** the discovery endpoint saved contextual likes in `swipes`, but reciprocal match creation only made a `Match` and a match notification. It did not transfer the original text into the new conversation.
- **Sign out hard to find:** mobile navigation hides the desktop sidebar sign-out. The Profile page had no sign-out control in the section navigation, and the existing control was buried in account data.
- **Unexpected sign-out / “Failed to fetch”:** session restoration treated every transport or server failure as an anonymous session and cleared client auth state. A WebSocket close with code 4401 also immediately cleared auth without attempting the cookie-backed recovery endpoint. LAN logs showed transient Vite WebSocket proxy resets; recorded API requests and session checks around the inspected window returned successfully. Those logs alone do not establish whether a physical session had expired.
- **Re-login reliability:** browser refresh-cookie restoration and explicit logout revocation are covered by isolated tests. Physical-phone re-login still needs the user’s confirmation.

## Changes

- Reciprocal matching creates an idempotent initial chat text message for each eligible prior compliment, using a stable message client ID. Photo and prompt context is a reference, not copied media or a snapshot. Chat serialization resolves it only for the two current match participants and checks the owner’s current profile; removed content returns an unavailable placeholder. Delete-for-everyone clears the context reference. Protected photo URLs remain behind the existing media authorization route.
- Added the nullable `messages.profile_context_json` field in migration `c2d6a8f11740`, following the current feature-flag migration head. The migration is additive.
- Profile and Privacy & Safety section navigation now both show an obvious Sign out control. It opens a native accessible confirmation dialog. The confirmed action calls the server logout endpoint, which revokes the shared session ID and clears access, refresh and media cookies.
- Browser-session restoration distinguishes confirmed anonymous state from transport/server unavailability. A refresh cookie can renew an expired access cookie only after full server-side account and session checks. API fetch failures retain auth state and show retry. WebSocket authentication closure attempts the same recovery before any confirmed logout.
- Returning to a visible tab or regaining network retries only while a connection error is present, avoiding needless token rotation during normal app use.

## Verification and limits

The final isolated regression run passed **132 backend tests**, **4 Vitest tests**, **80 serial Playwright tests**, and **80 parallel Playwright tests**. TypeScript and the production build passed. A fresh isolated Alembic upgrade passed at revision `c2d6a8f11740`. Focused tests cover concurrent reciprocal likes, original prompt comment delivery, photo-comment delivery with two newly registered synthetic accounts, context revocation after photo removal, refresh-cookie restoration and server-side logout revocation. Browser tests cover transient request failure/retry and the mobile confirmation control. The fresh synthetic registration journey also covers verification, onboarding, profile, sign-out, re-login and page refresh.

The LAN logs inspected for this report showed successful session, profile, discovery and chat API responses in the captured period, plus intermittent Vite WebSocket proxy resets (`ECONNRESET`). They did not contain enough correlated evidence to prove the exact physical-phone logout timestamp or whether a particular logout was caused by expiry versus a network interruption. Account credentials were not read or exposed. Test databases and media were isolated; no normal database, account or upload was modified by these checks.

Physical follow-up still requires a trusted phone, a real screen lock and Wi-Fi interruption, a contextual match and an explicit sign-out and re-login.

## Round 2 · delivery and loading

Both participants already received post-commit WebSocket hints from the same server path. The inspected LAN logs included successful message reads, sends and read acknowledgements. They did not establish when the affected phone received a frame. Neither the reported 20-second wait nor persistent one-way delivery reproduced in the baseline browser exercise.

The client did have three concrete failure modes.

1. A suspended connection could still look open on resume. A silent socket then depended on the heartbeat timeout. Returning to the foreground, reconnecting to the network or restoring from browser history now replaces that socket and requests an authenticated snapshot. Obsolete socket events are ignored. The cookie recovery path can reconnect after successful reauthentication.
2. An event during the initial history fetch could coalesce with that older request. A pending conversation hint now schedules a follow-up snapshot once the initial request settles. Rendering deduplicates by server ID and orders by ID. Visibility changes and withdrawal still purge sensitive previews. The existing eight-second fallback only runs while disconnected.
3. Opening a thread previously waited for list resolution and sometimes a second summary request. History, summary and list can now load concurrently without waiting for WSS. History keeps cursor pagination and refreshes on reopen. A stalled history request is aborted after eight seconds with no automatic retry loop. Retry remains available. Browser debug output records slow history duration, online state and socket close code/visibility without message bodies or account identifiers.

### Identity and navigation

Migration `d7e4a326b501` adds nullable verification time and private Secret Crush label fields. Existing IDs, profile keys and relationships remain intact. New private compatibility keys use random UUIDs. Display names can repeat. Exact-name collisions require a choice among eligible, visible profiles. Unknown names do not auto-bind to future registrations. Legacy unrevealed entries without a label display “Private entry”.

The existing normalized full email remains unique. Verified local part and domain are derived for existing and new accounts without copying identifiers. Identical local parts at different domains are distinct. Campus membership remains tied to the account. No registration number, department, graduation year or historical verification time is inferred. Profile edits cannot change verified email. Any future address change must verify the new address before replacing the old identity.

Navigation indicators use authorized server state. Likes count unseen incoming likes, Chats count unread eligible messages across conversations and both cap at 99+. Preferences, mute/archive, blocks and enabled features apply. Secret Crush signals eligible mutual reveals only. Discover signals meaningful changes such as restored access. Viewing these sections acknowledges only the relevant notices. Profile links to the notification centre for verification, account and safety notices. Read changes invalidate the owner’s other sessions.

### Verification method

Two independently authenticated Chromium contexts used synthetic accounts, the LAN address and the local TLS/WSS proxy configuration on alternate ports with an isolated API, database, uploads and outbox. The test browser accepted the local test certificate. Both clients ran on the laptop. The benchmark measures click to visible composer with loading gone and send click to visible recipient text, including browser automation overhead. Two samples per direction cannot predict phone performance or establish a speedup.

Fresh initialization and an isolated upgrade passed. A verified backup preceded the live additive migration. All prior application table columns were compared to the immediate pre-upgrade snapshot. Integrity, foreign keys and all 16,536 upload hashes checked out. No private snapshots or test screenshots belong in Git.

| Milliseconds | Baseline 452e8cf | Round 2 |
| --- | ---: | ---: |
| Mobile thread, first open / reopen | 259 / 225 | 178 / 206 |
| Desktop thread, first open / reopen | 159 / 189 | 286 / 206 |
| Mobile to desktop, two sends | 392 / 310 | 415 / 352 |
| Desktop to mobile, two sends | 902 / 927 | 883 / 401 |
| First history GET, mobile / desktop | 51 / 26 | 39 / 45 |

In the second run a DOM observer saw recipient text in 301–452 ms. The browser visibility waits in the table can take longer. Desktop session restoration took 12 ms, profile 22 ms, first match list 96 ms and sampled protected media 20 ms. Selected SQLite message cursor executions took 0.16–12.30 ms, excluding fetching and serialization. The first mobile socket was observed about 5.6 seconds into cold development navigation versus 0.78 seconds for the subsequent desktop client. These are navigation-to-socket observations, not handshake durations. Thread timings start from the already visible chat list. Two messages sent during simulated offline time appeared once each, in order, after returning online and simulating foreground restoration.

On a real device, retest both directions, cold navigation, reopening, screen lock and Wi-Fi recovery. If the delay returns, record time, foreground state, live status, slow-history timing and close code. Keep message contents, credentials, cookies and raw network captures private.
