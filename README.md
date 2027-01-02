# AI Interviewer

🚀 **Live website:** [Open AI Interviewer](https://ai-interviewer-3e5l.onrender.com)

💻 **GitHub Repository:** [hamsacp58-dot/ai-interviewer](https://github.com/hamsacp58-dot/ai-interviewer)

AI Interviewer is a resume-aware mock interview app for practising interviews for a chosen role. It extracts text from a PDF resume, uses Groq to create a question plan and evaluate text answers, and produces a practice report.

This is a practice tool, not a hiring or employability assessment.

## Live website

[Open AI Interviewer](https://ai-interviewer-3e5l.onrender.com). The deployment uses Render's existing free web service; it may take about a minute to wake after inactivity.

## Deploy on Render

The root `render.yaml` defines the existing free Python web service. To update this deployment:

1. Open the existing `ai-interviewer` service in Render and confirm it uses this repository's `main` branch. Do not create another service or change the current URL.
2. Check that the build command is `pip install -r requirements.txt` and the start command is `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
3. Configure `GROQ_API_KEY` for text features and the three SMTP variables for account email. Add `BEYOND_PRESENCE_AGENT_ID` only if you intend to enable video. Keep credentials in Render's environment settings only.
4. Save the environment changes, wait for the existing service to deploy, then check its existing URL and `/api/health`.

### Render email environment variables

The existing `render.yaml` already declares the SMTP settings. For the existing Render service, open **Environment** and make sure these exact variables are present. The `sync: false` values are secrets that the blueprint does not populate; add them in Render rather than in this repository.

| Variable | Value |
| --- | --- |
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` |
| `SMTP_USE_TLS` | `true` (STARTTLS) |
| `SMTP_USERNAME` | Your Gmail account address |
| `SMTP_PASSWORD` | That account's Google App Password (not its normal password) |
| `SMTP_SENDER` | The same Gmail address or an authorized Gmail alias |
| `AUTH_EMAIL_VERIFICATION_REQUIRED` | `true` |
| `PUBLIC_BASE_URL` | `https://ai-interviewer-3e5l.onrender.com` |

For an existing deployment, add or update the values in that service's **Environment** page, save, and wait for Render to redeploy. Gmail requires a Google App Password and permission for the sender address. Do not put the password in `render.yaml`, Git, or chat. If one of the SMTP settings is missing, registration, verification-link resend, and password recovery return a configuration error naming the required settings.

Render Free web services block outbound SMTP ports `25`, `465`, and `587`. Even with valid Gmail credentials, account email delivery may therefore require a provider or hosting path that permits SMTP egress. No live SMTP delivery is claimed until an inbox receives and opens a real message.

The public service requires account creation or login before interview features are available. It uses an ephemeral filesystem, so accounts, sessions, and interview data can be lost when the service sleeps, restarts, or redeploys. Do not upload sensitive resumes or use this as a production service. Text interview features need a working Groq key; video mode needs a Beyond Presence Managed Agent ID configured in Render.

## Database configuration

The existing deployment and local development use SQLite. Keep this storage configuration unchanged until a verified backup of the actual live SQLite database is available:

```powershell
DATABASE_URL=sqlite:///./ai_interviewer.db
```

Do not switch the live service to PostgreSQL or another database, and do not overwrite or delete the live SQLite database without an integrity-checked backup.

## Features

- Candidate name and target-role setup
- PDF resume validation, text extraction, and AI-generated summary
- Role- and resume-aware text interview questions
- AI answer feedback using a five-category rubric
- Overall and category scores, strengths, and improvement suggestions
- Downloadable PDF report
- Session deletion from the privacy dialog
- Optional Beyond Presence video-agent embed
- Email/password accounts with secure password hashing and session cookies
- Private history for signed-in users to reopen completed text interview reports
- Optional email verification and single-use, time-limited password-reset links over configurable SMTP
- Fixed-window request limits on sign-in, signup, resume uploads, and AI-backed interview actions
- Account-owned interview sessions; authentication is required to create or review interview data

## Technology

- Python 3.10+
- FastAPI and Uvicorn for the API and web server
- SQLite for interview data
- Groq API for resume analysis, question generation, and answer evaluation
- PyMuPDF for PDF text extraction
- ReportLab for PDF reports
- HTML, CSS, and vanilla JavaScript for the browser frontend

## Project structure

```text
app/
  api/routes/       Candidate, resume, interview, and report endpoints
  core/             Settings and ID helpers
  models/           Data model definitions
  schemas/          Pydantic request/response schemas
  services/         Groq, PDF, resume, scoring, and video-provider logic
frontend/           Browser UI (HTML, CSS, JavaScript)
tests/              Pytest tests
uploads/            Placeholder only; uploaded PDF files are not stored here
.env.example        Safe environment-variable template
requirements.txt    Python dependencies
```

## Requirements

- Python 3.10 or later
- A Groq API key for the text interview workflow
- A Beyond Presence Managed Agent ID only if you configure video mode

## Setup (Windows PowerShell)

From the project directory:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` and set your Groq API key. For video mode, set the Managed Agent ID copied from the Beyond Presence Studio embed link. The iframe integration does not use a Beyond Presence API key. Never commit `.env`; it is excluded by `.gitignore`.

```dotenv
GROQ_API_KEY=replace_with_your_groq_api_key
GROQ_MODEL=openai/gpt-oss-20b

# Only needed for video mode; copy the ID from the agent's Studio embed link:
BEYOND_PRESENCE_AGENT_ID=

# Optional settings (defaults shown):
DATABASE_URL=sqlite:///./ai_interviewer.db
MAX_RESUME_SIZE_MB=5
MAX_INTERVIEW_QUESTIONS=8
CORS_ORIGINS=http://localhost:8000,http://127.0.0.1:8000
AUTH_COOKIE_SECURE=false
AUTH_EMAIL_VERIFICATION_REQUIRED=false
PUBLIC_BASE_URL=http://127.0.0.1:8000
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
# Gmail address, Gmail App Password, and the same address or an authorized alias:
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_SENDER=
SMTP_USE_TLS=true
SMTP_TIMEOUT_SECONDS=10
```

Set `GROQ_API_KEY` to your own Groq key. Set `BEYOND_PRESENCE_AGENT_ID` only when enabling video mode. The agent ID is used to build the provider iframe URL; this app does not call the Beyond Presence REST API or require its API key. Keep API keys private and review each provider's data-handling terms before sending resume text, answers, voice, or video to it.

For Gmail SMTP, keep `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, and `SMTP_USE_TLS=true` (STARTTLS). Set `SMTP_USERNAME` to the Gmail account, `SMTP_PASSWORD` to that account's 16-character Google App Password (without spaces, not its normal password), and `SMTP_SENDER` to that account or an authorized Gmail alias. All three values and TLS are required; the application refuses to send mail with missing credentials or TLS disabled. Store credentials only in environment variables or deployment secret settings. `.env` is ignored by Git; `.env.example` contains empty placeholders.

To enable account verification, set `AUTH_EMAIL_VERIFICATION_REQUIRED=true`. `PUBLIC_BASE_URL` must be the canonical HTTPS origin in production so emailed links point to the correct site. Local development defaults to verification disabled.

To safely verify real delivery after configuring the Render environment variables, use an inbox you control: create a new account, receive and open its verification email, then request a password reset for that account, receive the reset email, and complete the reset. Do not share the App Password or the links/tokens from either email. Mocked tests do not establish live delivery; delivery is verified only after the emails arrive in that inbox.

## Run

With the virtual environment activated:

```powershell
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>, then create an account at `/signup` or log in at `/login` to use the interview dashboard. FastAPI's interactive API documentation is available at <http://127.0.0.1:8000/docs>.

Set `AUTH_COOKIE_SECURE=true` when serving the application over HTTPS. Render configures this automatically. Keep it `false` only for local HTTP development.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health plus Groq and video-configuration status (booleans only) |
| `POST` | `/api/candidates` | Create a candidate and interview session |
| `POST` | `/api/interviews/{interview_id}/resume` | Upload and analyze a PDF resume |
| `GET` | `/api/interviews/{interview_id}/resume-summary` | Retrieve the latest resume summary |
| `POST` | `/api/interviews/{interview_id}/start` | Start a text or video interview |
| `GET` | `/api/interviews/{interview_id}/question` | Get the current unanswered text question |
| `POST` | `/api/interviews/{interview_id}/answer` | Submit and evaluate a text answer |
| `POST` | `/api/interviews/{interview_id}/finish` | Finish an interview and create its text report |
| `GET` | `/api/interviews/{interview_id}/report` | Retrieve a text interview report |
| `GET` | `/api/interviews/{interview_id}/report/pdf` | Download a text interview report as PDF |
| `GET` | `/api/interviews/history` | List the signed-in user's completed text interview reports |
| `DELETE` | `/api/interviews/{interview_id}` | Delete an interview session and its associated data |
| `POST` | `/api/auth/signup` | Create an account and sign in |
| `POST` | `/api/auth/login` | Sign in with an email and password |
| `POST` | `/api/auth/verify` | Verify an email using a single-use token |
| `POST` | `/api/auth/verification/resend` | Resend an email verification link |
| `POST` | `/api/auth/password-reset` | Request a password-reset link |
| `POST` | `/api/auth/password-reset/confirm` | Set a new password with a single-use token |
| `GET` | `/api/auth/me` | Return the current signed-in account |
| `POST` | `/api/auth/logout` | Revoke the current account session |

## Tests

```powershell
pytest -q
```

Tests cover provider-independent behavior and mock SMTP/provider calls; they do not verify live Gmail, Groq, or Beyond Presence credentials or external service availability.

## Modes and limitations

- **Text mode** generates its question plan from the resume summary and target role, then evaluates submitted answers. It requires a working Groq API key.
- **Video mode** embeds a configured Beyond Presence Managed Agent. The video conversation is handled by that provider; this app does not create a text-mode score report for video interviews.
- If the video agent ID is missing, video start returns a user-friendly message; `/api/health` reports `video_configured: false`. This flag checks that an ID is set, not that the provider agent is reachable.
- Resume text and text answers are sent to Groq when using AI features. Video/audio is processed by Beyond Presence when video mode is used.
- Interview APIs require a valid account session. Interview records are scoped to the signed-in account, and other accounts cannot access them.
- Email verification is enabled in the Render blueprint but requires SMTP credentials to be added to the service before account creation can send mail. Real email delivery has not been verified by the test suite; tests use a mocked SMTP transport.
- SQLite is used for both account and interview data. Data may be lost when the free Render service sleeps, restarts, or redeploys; durable storage requires a managed database or persistent disk.
- Fixed-window request limits: signup 5/email/hour, login 10/email/15 minutes, verification resend and reset requests 3/email/15 minutes, candidate creation 10/account/hour, resume uploads 5/account/hour, interview starts 10/account/hour, and answer evaluations 50/account/hour. These basic application limits are not a replacement for edge-level abuse monitoring.
- Account deletion is not currently exposed as a user-facing account setting.
- Scores and feedback are AI-generated practice guidance, may contain errors, and are not scientifically validated measures of job performance.
