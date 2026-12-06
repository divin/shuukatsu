# 🕯️ shuukatsu

**shuukatsu (終活, *end-of-life preparations*) is a self-hosted dead man's
switch that proves you're alive — and tells your people what to do if you stop.**

Every 30 days it emails you a check-in with a confirm button. If no
confirmation arrives within the deadline window, it sends the package email
you prepared — subject, body, attachments — to your chosen recipients.

AI tools were used during development.

## Why

A dead man's switch has to survive the very moment it matters: you being
unable to act. shuukatsu keeps the whole mechanism on your own hardware,
talks to a single third party (your SMTP provider) only to deliver mail, and
lets you rehearse the real thing before you need it.

## How it works

The app sits on your server (reachable over Tailscale). A scheduler emails
you a check-in every 30 days; you click confirm (or pause) in the email. If
the deadline window passes without a confirmation, shuukatsu sends your
pre-configured package email to your recipients — once, and only once.

## Features

- Monthly check-in emails with one-click confirm and pause
- One-shot package email (subject, body, attachments) on missed deadline
- Self-healing: a confirm link in the trigger email re-arms the schedule
- Test SMTP and Trigger now buttons to rehearse the real thing
- Single password gate, everything stored on a local volume
- Zola + Kohaku status and settings pages, theme switchable

## Quick start

```bash
docker compose up -d --build
```

Open `http://<your-server>:8000/`, set a password, configure SMTP and the
package email, and press Test SMTP.

## Privacy and access

No personal data lives in this repository. All configuration — SMTP
credentials, recipients, the package email, attachments — is entered in the
settings UI and stored on the local `/data` volume. The app is designed to be
reachable only over Tailscale.

## Development

```bash
just          # format, lint, type-check, test
just test     # run the backend tests
just run      # build the frontend and run the app locally
```

## License

shuukatsu is licensed under the [AGPL-3.0](LICENSE).
