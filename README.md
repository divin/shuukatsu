# 🕯️ shuukatsu

**shuukatsu (終活, *end-of-life preparations*) is a self-hosted dead man's
switch that proves you're alive — and tells your people what to do if you
stop.**

Every 30 days it emails you a check-in with confirm and pause links. If no
confirmation arrives within the 60-day deadline window, it sends the package
email you prepared — your subject, your body, your attachments — to your
chosen recipients. Once. And only once.

AI tools were used during development.

## 🙋 Why shuukatsu?

A dead man's switch has to survive the very moment it matters: you being
unable to act. So shuukatsu keeps the whole mechanism on your own hardware,
talks to a single third party (your SMTP provider) only to deliver mail, and
lets you rehearse the real thing — test email, real trigger — before you ever
need it. No cloud, no subscriptions, no one else's idea of what your package
should say.

## 🧭 How it works

The app sits on your server, reachable over Tailscale. A scheduler sends you
a check-in email every 30 days; you click **confirm** (restarts the cycle)
or **pause** (a fixed break) in the email. If the deadline window passes
without a confirmation, shuukatsu sends your pre-configured package email to
your recipients — once, and only once. The package email carries a re-arm
link so the schedule can start over when things are settled.

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Pending: check-in sent every 30 days
    Pending --> Pending: confirm link (window restarts)
    Pending --> Paused: pause link (fixed days)
    Paused --> Pending: pause ends
    Pending --> Triggered: deadline window missed
    Triggered --> Pending: re-arm link in the package email
    note right of Triggered
        the package was sent to your
        recipients — exactly once
    end note
```

## ✨ Features

- Check-in emails with one-click **confirm** and **pause** links (one-time
  256-bit tokens, single use)
- One-shot **package email** — your subject, body, and up to 10 attachments
  (25 MB total) — sent to your recipients when the deadline is missed
- Self-healing: a **re-arm link** in the package email restarts the schedule
- **Test SMTP** and **Trigger now** buttons to rehearse the real thing from
  the status page
- Single password gate; settings, state, and attachments all live on a local
  volume
- Status page with the live state, next check-in, and deadline
- Zola + Kohaku static frontend, three switchable themes
- One Docker image; healthcheck included

## 🚀 Quick start

Docker (recommended):

```bash
docker compose up -d --build
# the container runs as uid 10001 and needs the data directory:
sudo chown 10001:10001 shuukatsu-data
docker compose restart shuukatsu
```

Then open `http://<your-server>:8000/`, set a password on first run,
configure the base URL, SMTP, check-in address, and package email in the
settings page, and press **Test SMTP** until an email lands in your inbox.

Local development:

```bash
just run
```

Then open `http://localhost:8000/` (data is stored in `.local-data/`).

## 🔒 Privacy and access

No personal data lives in this repository. All configuration — SMTP
credentials, recipients, the package email, attachments — is entered in the
settings UI and stored on the local `/data` volume (`shuukatsu-data/` in
docker compose). The only traffic that leaves your host is the outgoing mail
to your SMTP provider, and the emails themselves (check-ins to you, the
package to your recipients). The app is designed to be reachable only over
Tailscale; links in emails use the base URL you configure.

## 🧪 Development

Prerequisites: Python 3.12 (managed by [uv](https://docs.astral.sh/uv/)),
Node.js (for the frontend tests), [Zola](https://www.getzola.org/) 0.23
(static site builder), and Docker for the image.

| Recipe               | What it does                                              |
| -------------------- | --------------------------------------------------------- |
| `just`               | Format, lint, type-check, and test everything             |
| `just check`         | Non-mutating checks: ruff format, ruff, ty, Zola check    |
| `just test`          | Backend test suite (pytest)                               |
| `just run`           | Build the frontend and run the app locally on :8000       |
| `just frontend-test` | Dependency-free frontend tests (node --test)              |
| `just sync`          | Install/update the locked Python environment              |
| `just docker-build`  | Build the Docker image                                    |
| `just docker-run`    | Build and start the container with docker compose         |

## 📄 License

Licensed under the GNU Affero General Public License v3.0 — see
[LICENSE](LICENSE).
