# shuukatsu 🕯️

**shuukatsu (終活, "end-of-life preparations") is a privacy-friendly, self-hosted dead man's switch.** Every 30 days it emails you a check-in with one-time confirm and pause links; if no confirmation arrives within the 60-day deadline window, it sends the package email you prepared — your subject, your body, your attachments — to your chosen recipients, exactly once, with a re-arm link to start the cycle over. All configuration, state, and attachments live on your own host, and the only outbound traffic is the mail you send through your own SMTP provider.

AI tools were used during development.

## 🙋 Why shuukatsu?

Existing dead man's switches are cloud services: you would hand your final message, your recipients' addresses, and your proof-of-life cadence to a company and a subscription — precisely the kind of account that dies when you do. I wanted the whole mechanism on my own hardware, depending on nothing but my SMTP provider, so it keeps working as long as my server does. Second, I wanted to see how far agentic coding could take a project where correctness is not optional: a switch that silently fails, double-sends, or stays triggered is worse than none.

## 🧭 How it works

```mermaid
flowchart LR
    D[("data/<br/>config · state · attachments")] --> C[Scheduler cycle<br/>daily tick]
    C -->|check-in / package| M[Your SMTP server]
    M --> Y[You & recipients]
    Y -->|confirm · pause · re-arm links| T[Public token endpoints<br/>one-time 256-bit tokens]
    T --> D
    B[Web UI<br/>password-gated] -->|JSON API| D
```

A single Python process (FastAPI) serves the JSON API and the Zola-built UI, and a background scheduler runs one cycle per day: send a check-in when the configured interval has elapsed, trigger the package when the deadline passes. Confirming a check-in restarts the window; pausing shifts the deadline out by the pause length; a missed deadline sends the package once and stops all check-ins until the re-arm link in the package email is clicked. Every state change goes through pure transitions persisted atomically to `state.json`, so a crash or restart can never leave the schedule half-applied — and the cycle runs once immediately at startup, because a dead man's switch cannot afford to wait a day after a server reboot.

## ✨ Features

- **Check-in emails:** a plain-text + HTML check-in with one-click **confirm** and **pause** links every configured interval (30 days by default), delivered through your own SMTP server (STARTTLS on 587, implicit TLS on 465).
- **Personal package emails:** when the deadline window (60 days by default) passes without a confirmation, each recipient gets their own personal email — their own subject, body, and up to 10 attachments (25 MB total per recipient) — exactly once.
- **Self-healing:** the package email carries a re-arm link; clicking it clears the triggered state and restarts the cycle from that moment.
- **Pause without consequences:** the pause link silences check-ins for a fixed number of days and pushes the deadline out with it — a long vacation never triggers the package.
- **Rehearsal buttons:** **Test SMTP** (a real email to your own address) and **Trigger now** (the real package, behind a confirmation dialog) let you exercise the whole mechanism before it matters.
- **Password-gated UI:** a single scrypt-hashed password protects the interface; sessions are in-memory, so a restart just means logging in again. The email token links work without a session.
- **Themeable frontend:** Zola + the Kohaku design system, three switchable themes, no JavaScript framework.

## 🚀 Quick start (Docker)

1. Copy `example.env` to `.env` (everything in it is optional; `TZ` sets the scheduler's and logs' timezone).
2. Create the host data directory. Compose runs the container as non-root UID/GID `10001:10001`, and the mounted `/data` directory must be writable by it:

   ```sh
   mkdir -p ./shuukatsu-data
   sudo chown -R 10001:10001 ./shuukatsu-data
   ```

3. Start and follow the logs:

   ```sh
   docker compose pull
   docker compose up -d
   docker compose logs -f shuukatsu
   ```

   The Compose file pulls the published `ghcr.io/divin/shuukatsu` image; no local Docker build is needed. The container waits up to 35 seconds on shutdown so an in-flight email cycle can finish.

4. Open <http://localhost:8000>, set a password on first run, and fill in the settings page: base URL (the address the email links will use), SMTP credentials, your check-in address, and the package email. Press **Test SMTP** until the email lands in your inbox.

## 🛠️ Quick start (local)

Prerequisites: Python 3.12 with [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org), and [Zola 0.23](https://www.getzola.org). Then from the repository root:

```sh
just run    # builds the frontend and starts the backend on http://localhost:8000
```

Local runs store their data in the ignored `.local-data/` directory — production data lives only in the mounted `/data` volume.

## 📥 API

| Method | Path | Purpose |
|---|---|---|
| GET | `/healthz` | liveness probe (public) |
| GET / POST | `/api/settings` | read / save the configuration (session) |
| GET | `/api/status` | state, next check-in, deadline, last event (session) |
| GET / POST / DELETE | `/api/attachments?recipient_id=…` | list, upload, remove one recipient's package attachments (session); `DELETE /api/attachments/{recipient_id}/{name}` removes a single file |
| POST | `/api/test-smtp` | send a test email to the check-in address (session) |
| POST | `/api/trigger` | send the package now and mark triggered (session) |
| GET | `/api/tokens/confirm/{token}` | confirm a check-in, or re-arm after a trigger (public, single-use) |
| GET | `/api/tokens/pause/{token}` | pause check-ins for the pause duration (public, single-use) |

## ⚙️ Configuration (environment)

| Variable | Default | Meaning |
|---|---|---|
| `SHUUKATSU_DATA_DIR` | `/data` (container) | directory for `config.json`, `state.json`, `secrets.json`, and attachments |
| `SHUUKATSU_STATIC_DIR` | `../frontend/public` | built Zola site to serve |
| `TZ` | host default | scheduler and log timestamps |

Everything else — SMTP, intervals, package email — is configured in the settings UI and stored in `config.json`.

## 💾 Data and privacy

All state lives under the mounted data directory: `config.json` (settings), `state.json` (schedule), `secrets.json` (the scrypt-hashed UI password), and the uploaded attachments. Back up that directory and you have backed up shuukatsu. The only outbound traffic is SMTP to your configured provider; the emails themselves go to you (check-ins, receipts) and to your recipients (the package). The UI is meant for a trusted network such as Tailscale — the base URL you configure is what the email links point at, so set it to an address your phone can reach.

## 🧪 Development

Use Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js, Zola 0.23, and [Docker](https://www.docker.com). From the repository root:

```sh
just sync  # install the locked backend environment
just       # format, lint, type-check, and test everything
just run   # build the site and start a server on port 8000
```

Backend tests run against a local aiosmtpd server for the real-SMTP path; `just run` stores its data in the ignored `.local-data/` directory and leaves the production `/data` path untouched.

## 📄 License

Licensed under the GNU Affero General Public License v3.0 — see [LICENSE](LICENSE).
