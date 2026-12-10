# Running and deploying the web app

Phase 1a, weeks 1 and 2: sign in by email on a phone, then browse the courses and open a question.

## On a laptop

Two terminals, from the repository root.

```
cd backend
python -m venv .venv
.venv\Scripts\activate            # Mac or Linux: source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
python -m app.rehearsal.importer   # the question bank, from courses/ and questions/
uvicorn app.main:app --reload     # http://127.0.0.1:8000/api/docs
```

```
cd frontend
npm install
npm run dev                       # http://localhost:5173
```

On a laptop, emails are not sent. They are written to the API's terminal, so the sign-in link and
code appear there. The database is `backend/rehearse.db`; delete it and run `alembic upgrade head`
to start again.

Run the importer again after changing a file in `courses/` or `questions/`. On Render it runs on
every deploy.

Tests: `pytest` in `backend`, `npm test` in `frontend`.

## The question bank

The questions live in the repository as YAML, one file per question (`questions/`), and one file
per course with its skills (`courses/`). The importer brings the database in line with them:

| You change | The app |
|---|---|
| A question's text or scheme | Updates it in place |
| A new file | Adds it |
| A deleted file | Retires the question: hidden, but kept for the marks that point at it |
| A skill removed from a course file | Hides the skill |
| Anything invalid (unknown skill, wrong file name, steps out of order) | Imports nothing and stops; on Render the old version stays up |

Each question names its main `skill`. A step that tests something else names its own. The Phase 0
marking test reads the same files and ignores `skill`.

## Sign-in

| Step | What happens |
|---|---|
| 1 | You enter your email. The API sends one email with a link and a six-digit code |
| 2a | Open the link on the same device and tap **Sign in** |
| 2b | Or type the code where you asked for it: email on the phone, app on the laptop, or the app installed on the home screen, which does not share cookies with the browser |
| 3 | The first sign-in creates the account and asks for a first name and whether you are 18 or older |

Both work once, for 15 minutes. Five emails per address and thirty requests per connection per
hour; five tries per code. The session is a cookie for 30 days, extended while you use the app.
The database holds only hashes of links, codes and sessions.

## Deploying to Render

**Costs money.** About $7 a month for the service and $6 for the database on Render's smallest
paid plans when this was written; check [render.com/pricing](https://render.com/pricing). The free
database is deleted after 30 days, so it is not used.

### 1. Email

Sign-in depends on email arriving and not landing in spam. You need:

- **A domain** you control, for example `rehearse-app.eu`, about €10 a year. Mail from a Gmail
  address sent through another service usually goes to spam.
- **An email service** with SMTP. An EU service suits the data rules: Brevo (France) has a
  free daily allowance; Amazon SES in Frankfurt is cheap if you already use AWS.
- **SPF and DKIM records** for the domain, as the service describes. Without them, mail goes to spam.

### 2. Render

1. render.com → **New** → **Blueprint** → this repository. It reads `render.yaml`.
2. Fill in what it asks for:

| Variable | Example |
|---|---|
| `REHEARSE_PUBLIC_URL` | `https://rehearse.onrender.com`, or your own domain. Must start with `https://` |
| `REHEARSE_SMTP_HOST` | `smtp-relay.brevo.com` |
| `REHEARSE_SMTP_USER`, `REHEARSE_SMTP_PASSWORD` | From the email service |
| `REHEARSE_MAIL_FROM` | `Rehearse <sign-in@your-domain>` |

`REHEARSE_SECRET_KEY` and `DATABASE_URL` are filled in by Render. Optional:
`REHEARSE_SMTP_PORT` (587) and `REHEARSE_SMTP_TLS` (`starttls`, `ssl` or `none`).

3. Every push to `main` deploys. The service refuses to start in production without a secret key,
   an SMTP server or an `https://` address, and says which is missing in the log.

### 3. Check

- `https://<your address>/api/health` answers `{"ok":true}`.
- Open the address on your phone, sign in, and choose **Add to Home Screen**. In the installed
  app, sign in with the code.

Week 1 is done when that works.
