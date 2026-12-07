# AfterClass Privacy Policy (DRAFT — Requires Legal & Operational Review)

> **Status:** Draft for closed-beta preparation. Not legal advice and not yet approved for public launch.

## 1. What AfterClass Collects
- **Account & Verification Data:** Institutional email address, hashed password (Argon2id), self-declared birth date (18+ gate), and campus affiliation.
- **Profile & Preferences:** Display name, handle, pronouns, department, graduation year, bio, prompts, interests, music taste, and uploaded photographs (with EXIF/GPS metadata stripped).
- **Interactions:** Likes, passes, Super Notes, Secret Crush handles (private unless mutual), Blind Match anonymous sessions, match messages, Hangout participation, and safety reports.
- **Double Dates:** Friend invitation status, shared pair profiles, individual approval decisions, group messages, game choices, and date preferences. Invitation codes are kept as digests. Pair profiles and group activity are visible only within their authorized campus scopes.
- **Campus Moments:** Optional posts, audience settings, protected photos, votes, private reactions, bookmarks, seen state, and author mutes.
- **Music and date experiences:** Optional music profile details, track and playlist metadata, game submissions, bucket list choices, date plan revisions and private reflections.

## 2. How Data Is Used
- Strictly to operate campus-exclusive discovery, matching, messaging, safety moderation, and abuse prevention.
- **No third-party advertising, behavioral ad trackers, or data-broker sharing.**

## 3. Visibility & Privacy Controls
- Students control Incognito mode, Discovery pause, department/graduation-year visibility, same-department/year exclusions, read receipts, and notification preferences.
- Profile photos are served only to authorized, verified, non-blocked peers at the same campus (`Cache-Control: private, no-store`).
- Manual pose-verification selfies are visible only to the owner and campus moderators during review and are deleted upon approval or rejection.
- Double Date profile revisions require both friends’ approval. A group opens only after everyone confirms. Pending votes and game choices are private. Departure, blocking or loss of eligibility can close the whole group. Group voice recordings and photos use the same authenticated media boundary as other private media.
- Campus Moments default to existing romantic matches. Authors can choose eligible campus Discovery or selected one-to-one connections. Replies go to an already authorized conversation. Vote identities, bookmarks and viewing activity stay private. Poll results appear as aggregates after the minimum participation threshold. Authors can opt out or narrow an audience immediately.
- Only disclosed music contributes to shared music explanations. Pass the Aux reveals songs within its romantic match after both participants submit or skip and one requests reveal. Each person can remove their own playlist contributions. Opening a provider link takes the user to that provider's site.
- Reflection answers and notes are available only to their author. AfterClass displays interest in meeting again when each person says the date took place, indicates interest and expressly chooses to share it if mutual. A date plan requires each person to confirm the same revision. Each person separately decides whether to confirm that the activity took place.

## 4. Export, Deletion & Retention
- Students can export their account/profile JSON or delete their account at any time from **Profile -> Privacy & safety**.
- Expired verification tokens, revoked sessions, stale rate-limit windows, and old read notifications are purged per [Data Retention Policy](DATA_RETENTION.md).
- Campus Moments expire after 24 hours by default. An optional private archive keeps the author's own text for 30 days by default. Pending safety reviews can retain separate evidence under the existing moderation policy. Previously downloaded or captured content cannot be remotely erased.
- Music and date metadata expires after 90 days by default under the applicable record's retention rule. An export includes the account holder's own contributions and private responses. Shared material stops being available through its ordinary conversation endpoint when eligibility is revoked. [Music and date retention](DATA_RETENTION.md#music-and-date-experiences)
- For grievance or privacy inquiries during the beta, contact the designated campus beta administrator listed in the beta invitation.
