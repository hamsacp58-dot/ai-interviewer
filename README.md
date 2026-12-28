# AI Interviewer

🚀 **Live Demo:** [Open AI Interviewer](https://ai-interviewer-3e5l.onrender.com)

💻 **GitHub Repository:** [hamsacp58-dot/ai-interviewer](https://github.com/hamsacp58-dot/ai-interviewer)

AI Interviewer is a resume-aware mock interview app for practising interviews for a chosen role. It extracts text from a PDF resume, uses Groq to create a question plan and evaluate text answers, and produces a practice report.

This is a practice tool, not a hiring or employability assessment.

## Live demo

[Open the live AI Interviewer demo](https://ai-interviewer-3e5l.onrender.com). The deployment uses Render's free web service; it may take about a minute to wake after inactivity, and its temporary SQLite data can be lost when it sleeps, restarts, or redeploys.

## Deploy on Render

The root `render.yaml` defines the app as a free Python web service. To deploy:

1. Sign in to Render and choose **New → Blueprint**.
2. Connect `hamsacp58-dot/ai-interviewer` and select the `main` branch.
3. Review the Blueprint and choose the **Free** plan; do not upgrade to a paid service.
4. Enter your Groq API key as the `GROQ_API_KEY` secret in Render. Never put it in this repository or share it in chat.
5. Create the service and wait for the deployment to finish. Render assigns the real `onrender.com` address.
6. Open that address and check `/api/health`. Update the README and the repository's GitHub Website field after the deployment has been verified.

The public service has no user authentication and uses an ephemeral filesystem. Do not use it for sensitive resumes or production data. Free instances sleep after inactivity, and local SQLite data is discarded on sleep/restart/redeploy. Text interview features need a working Groq key; video mode needs a Beyond Presence Managed Agent ID configured in Render.

## Features

- Candidate name and target-role setup
- PDF resume validation, text extraction, and AI-generated summary
- Role- and resume-aware text interview questions
- AI answer feedback using a five-category rubric
- Overall and category scores, strengths, and improvement suggestions
- Downloadable PDF report
- Session deletion from the privacy dialog
- Optional Beyond Presence video-agent embed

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
```

Set `GROQ_API_KEY` to your own Groq key. Set `BEYOND_PRESENCE_AGENT_ID` only when enabling video mode. The agent ID is used to build the provider iframe URL; this app does not call the Beyond Presence REST API or require its API key. Keep API keys private and review each provider's data-handling terms before sending resume text, answers, voice, or video to it.

## Run

With the virtual environment activated:

```powershell
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000>. FastAPI's interactive API documentation is available at <http://127.0.0.1:8000/docs>.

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
| `DELETE` | `/api/interviews/{interview_id}` | Delete an interview session and its associated data |

## Tests

```powershell
pytest -q
```

Tests cover provider-independent behavior and mock provider calls; they do not verify live Groq or Beyond Presence credentials or external service availability.

## Modes and limitations

- **Text mode** generates its question plan from the resume summary and target role, then evaluates submitted answers. It requires a working Groq API key.
- **Video mode** embeds a configured Beyond Presence Managed Agent. The video conversation is handled by that provider; this app does not create a text-mode score report for video interviews.
- If the video agent ID is missing, video start returns a user-friendly message; `/api/health` reports `video_configured: false`. This flag checks that an ID is set, not that the provider agent is reachable.
- Resume text and text answers are sent to Groq when using AI features. Video/audio is processed by Beyond Presence when video mode is used.
- This project has no user authentication or authorization. Use it for local practice or a controlled demonstration; do not expose it as a public service without adding appropriate access controls, rate limits, and production security measures.
- Scores and feedback are AI-generated practice guidance, may contain errors, and are not scientifically validated measures of job performance.
