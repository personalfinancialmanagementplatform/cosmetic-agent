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
- A submit is single-flight; restarting is unavailable while it is pending. Failed requests retain the answers. This does not guarantee server-side idempotency after a response is lost: the current quiz repository inserts a new attempt on each accepted POST. There is no automatic resend.
- Successful submissions invalidate only this owner's profile and latest-quiz caches.

## Evidence and limits

`frontend/tests/member-settings-restoration.mjs` contains 16 isolated VM cases executing the actual page/components/API modules with network calls replaced by fixtures. TypeScript, targeted lint and repository credential/layout checks also passed. No real member data was accessed or modified.

This is not browser/database end-to-end acceptance. Drafts use sessionStorage: restoration applies to refresh/reopening within the retained browser tab/session, not a promise of cross-device or permanently closed-tab draft recovery. Confirmed member results are read from the backend when no unfinished draft takes precedence. Recommendation-preferences transport and account security remain unchanged.
