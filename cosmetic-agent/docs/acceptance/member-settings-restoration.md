# Member settings and quiz restoration (2026-12-06)

Scope: frontend restoration only. Existing profile, quiz and shared cache APIs are reused; no backend route, database client, schema, model or GPU changes.

## Member settings

- Wait for a successful authoritative profile read before enabling the form or updating its owner-scoped draft. Failed reads preserve drafts and offer manual reload.
- Register quiz-read rejection handling immediately, independently from the profile request.
- Validate profile read/save acknowledgement; use the canonical saved profile. A same-tick second save is ignored. Edits made during a pending save remain unsaved drafts.
- Ignore identity reads finishing after the page was left.

## Quiz

- Restore the currently selected option even before Next was clicked; validate question/option IDs and old draft indexes.
- Restore completed member results through the existing latest-result endpoint. Guest results stay in owner-scoped session storage and are never presented as database writes.
- Consume the retake URL once and retain an empty-attempt marker, so repeated refreshes do not erase a retake or reopen the previous result.
- A submit is single-flight; restarting is unavailable while it is pending. Failed requests retain the answers. Keyed member submissions now retain a UUID in the existing owner-scoped draft before POST; manual retry/reload reuses it. An intentional retake starts a new key. There is no automatic resend.
- Successful submissions invalidate only this owner's profile and latest-quiz caches.

## Evidence and limits

`frontend/tests/member-settings-restoration.mjs` contains 16 isolated VM cases executing the actual page/components/API modules with network calls replaced by fixtures. TypeScript, targeted lint and repository credential/layout checks also passed. No real member data was accessed or modified.

This is not browser/database end-to-end acceptance. Drafts use sessionStorage: restoration applies to refresh/reopening within the retained browser tab/session, not a promise of cross-device or permanently closed-tab draft recovery. Confirmed member results are read from the backend when no unfinished draft takes precedence. Recommendation-preferences transport and account security remain unchanged.

## Quiz lost-response repair (2026-12-06)

- Existing `POST /api/quiz/submit` accepts an optional UUID `request_id`. The existing quiz-attempt primary key, namespaced by authenticated user, serializes duplicate inserts. Matching retries return the saved result/event; mismatched answers/version/context return 409. Account switches are rejected before writing. Unkeyed legacy callers keep their existing semantics.
- Answers, audit event and the profile's customer type now commit with the quiz attempt using one existing PostgreSQL connection. The existing profile writer supports a caller-owned transaction; it does not open another connection or re-read the profile in that mode. A failed profile write rolls back the whole submission. Replaying an old attempt cannot overwrite a later profile type.
- Frontend requires the same request key in the acknowledgement before accepting member success. Guests remain session-only. Failure to persist the retry key stops the POST. Never deploy the keyed frontend ahead of the compatible backend: old backends do not provide this guarantee.
- 12 new backend scenarios passed in two bounded groups (9 submission scenarios, then 3 newly added atomic-profile scenarios); 6 new frontend scenarios passed once. SQL/HTTP doubles and browser VM fixtures blocked external access. Only the `submission recovery:` frontend tests were run; the earlier 16 were not repeated. TypeScript and targeted lint passed.
- No real PostgreSQL concurrency or live browser acceptance is implied by these offline tests. Reloads retain the key only while the browser session draft is available. Old unkeyed attempts are not retroactively deduplicated.
