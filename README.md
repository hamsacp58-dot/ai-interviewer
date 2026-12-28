# AI Interviewer

AI Interviewer is a resume-aware mock interview platform built with FastAPI, SQLite, Groq, and a responsive browser frontend.

## Features

- Candidate name and target-role setup
- PDF resume validation and text extraction
- Groq-powered resume analysis and personalised question plans
- Text-based one-question-at-a-time interviews
- Answer evaluation against a transparent 0-5 rubric
- 0-100 overall and category-level reports
- PDF report download
- Privacy controls and session deletion
- Video mode with a clear provider configuration fallback

## Setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Set `GROQ_API_KEY` and optionally `GROQ_MODEL` in `.env`.

Run the app:

```powershell
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000`.

## API

- `POST /api/candidates`
- `POST /api/interviews/{interview_id}/resume`
- `GET /api/interviews/{interview_id}/resume-summary`
- `POST /api/interviews/{interview_id}/start`
- `GET /api/interviews/{interview_id}/question`
- `POST /api/interviews/{interview_id}/answer`
- `POST /api/interviews/{interview_id}/finish`
- `GET /api/interviews/{interview_id}/report`
- `GET /api/interviews/{interview_id}/report/pdf`
- `DELETE /api/interviews/{interview_id}`
- `GET /api/health`

## Testing

```powershell
pytest -q
```

Tests mock provider-independent behavior and do not require live API credentials.

## Privacy

Only configure Groq when you have reviewed the provider terms. Resume text and answers should only contain information you permit to be processed externally. Uploaded PDF bytes are read in memory and original files are not stored. Database session data can be deleted through the privacy dialog.

## Video mode

Video mode embeds a Beyond Presence Managed Agent in the interview page. Set `BEYOND_PRESENCE_API_KEY` and `BEYOND_PRESENCE_AGENT_ID` in `.env`; the Agent ID is distinct from the Avatar ID. The embedded agent handles the live conversation, and this mode does not create the app's text-mode score report. Your voice/video is processed by Beyond Presence. If the agent is not configured, the app explains the missing setting and text mode remains available.
