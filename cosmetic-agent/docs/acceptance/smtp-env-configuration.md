# Development SMTP configuration

`cosmetic-agent/scripts/configure_dev_smtp.py` reads the existing canonical
`cosmetic-agent/.env`, using `SMTP_USERNAME` for authentication and
`SMTP_FROM_EMAIL` for the sender. If the sender is absent, it uses the username.
Explicit process environment values override these settings. No personal sender
address is embedded in source. Configure these values before running the helper.

The helper remains Gmail SSL on port 465 and prompts privately for the app
password. It verifies authentication only; it does not send mail. Missing or
invalid identity stops before prompting or connecting. Existing password-reset
signing secrets and unrelated settings are preserved; concurrent edits prevent
an overwrite. Actual application delivery continues through the existing shared
SMTP mailer and is not changed by this helper update.

Six bounded offline cases mock SMTP and block DNS. They cover configured identity,
process override, missing/invalid values, successful configuration, login failure,
and concurrent file changes. They do not establish live deliverability. Existing
production `.env` values are not edited as part of this source change.
