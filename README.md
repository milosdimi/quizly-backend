# Quizly – Backend

[![Tests](https://github.com/milosdimi/quizly-backend/actions/workflows/ci.yml/badge.svg)](https://github.com/milosdimi/quizly-backend/actions/workflows/ci.yml)

REST API for **Quizly**, an app that turns YouTube videos into quizzes.
The user sends a YouTube link, the backend downloads the audio,
transcribes it locally with **Whisper AI** and lets **Gemini Flash** write
a quiz with 10 questions and 4 answer options each.

This repository contains **only the backend**. The frontend (Vanilla JS)
is provided separately by the Developer Akademie and talks to this API.

Built with **Django** and **Django REST Framework**, using **JWT
authentication in HttpOnly cookies**.

## Live demo

| Part      | URL                                       | Hosting                                  |
|-----------|-------------------------------------------|------------------------------------------|
| Frontend  | <https://quizly.dimit.cc>                 | Namecheap                                |
| API       | <https://quizly-api.join-dimit.cc/api/>   | own Ubuntu server (Nginx + Gunicorn) via Cloudflare Tunnel |

Register your own account and create a quiz from a YouTube video of at
most **5 minutes** (the live server transcribes on a small CPU). The live
API uses its own database, separate from any local installation.

Frontend and API run on different domains, so the auth cookies are sent
as `Secure; SameSite=None` cookies. The live demo is tested with Chrome and Firefox. Browsers that
block third-party cookies (for example Safari with its default settings
or Chrome in incognito mode) may not keep the login on the live demo.

---

## Table of contents

- [Live demo](#live-demo)
- [How a quiz is created](#how-a-quiz-is-created)
- [Tech stack](#tech-stack)
- [Requirements](#requirements)
- [Install FFmpeg](#install-ffmpeg)
- [Install deno (recommended)](#install-deno-recommended)
- [Installation](#installation)
- [Gemini API key](#gemini-api-key)
- [Run the server](#run-the-server)
- [Connect the frontend](#connect-the-frontend)
- [Authentication](#authentication)
- [API endpoints](#api-endpoints)
- [Admin panel](#admin-panel)
- [Special notes](#special-notes)
- [Run the tests](#run-the-tests)
- [Project structure](#project-structure)

---

## How a quiz is created

```
YouTube URL ──► yt-dlp + FFmpeg ──► Whisper AI ──► Gemini Flash ──► database
               (audio as mp3)     (transcript)    (10 questions)
```

1. The URL is checked: only YouTube links are accepted.
2. **yt-dlp** downloads the audio track, **FFmpeg** converts it to mp3
   (into a temporary folder that is deleted afterwards).
3. **Whisper** transcribes the audio locally, no external service needed.
4. **Gemini Flash** gets the transcript and returns the quiz as structured
   JSON (title, description, 10 questions with 4 options and the answer).
5. The answer is checked (10 questions, 4 different options, answer is one
   of them) and saved together with the quiz in one transaction.

## Tech stack

| Package                        | Purpose                                     |
|--------------------------------|---------------------------------------------|
| Django                         | Web framework, ORM, admin                   |
| djangorestframework            | REST API, serializers                       |
| djangorestframework-simplejwt  | JWT access/refresh tokens and blacklist     |
| django-cors-headers            | Allows requests (with cookies) from the frontend |
| python-dotenv                  | Reads settings from a local `.env` file     |
| yt-dlp                         | Downloads the audio of YouTube videos       |
| yt-dlp-ejs                     | Solves YouTube's JavaScript challenges (with deno) |
| openai-whisper                 | Local speech-to-text (uses PyTorch)         |
| google-genai                   | Gemini API client                           |
| coverage                       | Test coverage report                        |
| pycodestyle                    | PEP 8 check                                 |

Only these packages were installed directly. All other entries in
[`requirements.txt`](requirements.txt) are their dependencies (mainly
PyTorch for Whisper), pinned to exact versions so every installation is
identical.

## Requirements

- Python **3.12** (developed with Python 3.12)
- Git
- **FFmpeg, installed globally** (see below) – **required**
- **deno**, installed globally (see below) – recommended for YouTube
- A free **Gemini API key** (see [Gemini API key](#gemini-api-key))

## Install FFmpeg

> **FFmpeg is required.** Whisper and yt-dlp call the `ffmpeg` program
> to read and convert audio. Without a global FFmpeg installation no
> quiz can be created.

Windows (with winget):

```bash
winget install ffmpeg
```

macOS (with Homebrew):

```bash
brew install ffmpeg
```

Linux (Debian/Ubuntu):

```bash
sudo apt install ffmpeg
```

Open a **new** terminal afterwards and check the installation:

```bash
ffmpeg -version
```

## Install deno (recommended)

YouTube protects its videos with small JavaScript challenges. yt-dlp
solves them with a JavaScript runtime (**deno**) and the solver scripts
from the Python package `yt-dlp-ejs` (already in `requirements.txt`).
Without deno, yt-dlp prints a warning and falls back to a deprecated way
that YouTube may stop supporting at any time.

Windows (with winget):

```bash
winget install DenoLand.Deno
```

macOS (with Homebrew):

```bash
brew install deno
```

Linux (system wide, needs `unzip`):

```bash
curl -fsSL https://deno.land/install.sh | sudo DENO_INSTALL=/usr/local sh -s -- -y
```

Open a **new** terminal afterwards and check the installation:

```bash
deno --version
```

## Installation

**1. Clone the repository**

```bash
git clone https://github.com/milosdimi/quizly-backend.git
```

```bash
cd quizly-backend
```

**2. Create a virtual environment**

```bash
python -m venv env
```

**3. Activate the virtual environment** (choose your system)

Windows:

```bash
env\Scripts\activate
```

macOS / Linux:

```bash
source env/bin/activate
```

**4. Install the dependencies** (PyTorch is large, this takes a few minutes)

```bash
pip install -r requirements.txt
```

**5. Create the database**

```bash
python manage.py migrate
```

**6. Optional: create an admin account for `/admin/`**

```bash
python manage.py createsuperuser
```

The SQLite database (`db.sqlite3`) and the `.env` file are **not** part of
the repository.

## Gemini API key

1. Create a free key at <https://aistudio.google.com/apikey>
   ("Create API key").
2. Copy the template file to `.env`:

Windows:

```bash
copy .env.example .env
```

macOS / Linux:

```bash
cp .env.example .env
```

3. Open `.env` and replace the placeholder with your key:

```
GEMINI_API_KEY=your-gemini-api-key
```

The `.env` file is listed in `.gitignore` and is never committed.

## Run the server

```bash
python manage.py runserver
```

- API: <http://127.0.0.1:8000/api/>
- Admin panel: <http://127.0.0.1:8000/admin/>

The first quiz takes a bit longer, because Whisper downloads its model
once (about 140 MB for `base`).

### Environment variables

Locally only `GEMINI_API_KEY` is needed. All variables can be set in
`.env` or as real environment variables on a server (lists are comma
separated):

| Variable                       | Local default                                   | Example on a server                  |
|--------------------------------|-------------------------------------------------|--------------------------------------|
| `GEMINI_API_KEY`               | empty (**required**)                            | your key                             |
| `GEMINI_MODEL`                 | `gemini-3.5-flash-lite`                         | `gemini-3.5-flash-lite`              |
| `GEMINI_FALLBACK_MODELS`       | `gemini-3.5-flash,gemini-3.1-flash-lite`        | same                                 |
| `WHISPER_MODEL`                | `base`                                          | `tiny` (faster on weak CPUs)         |
| `MAX_VIDEO_MINUTES`            | `10`                                            | `5` (small CPU)                      |
| `QUIZ_TIME_LIMIT_SECONDS`      | `90`                                            | `90`                                 |
| `DJANGO_SECRET_KEY`            | development key (insecure)                      | a long random string                 |
| `DJANGO_DEBUG`                 | `True`                                          | `False`                              |
| `DJANGO_ALLOWED_HOSTS`         | `127.0.0.1,localhost`                           | `quizly-api.example.com`             |
| `DJANGO_CORS_ALLOWED_ORIGINS`  | `http://127.0.0.1:5500,http://localhost:5500`   | `https://quizly.example.com`         |
| `DJANGO_CSRF_TRUSTED_ORIGINS`  | empty                                           | `https://quizly-api.example.com`     |
| `JWT_COOKIE_SECURE`            | `False` (local http)                            | `True`                               |
| `JWT_COOKIE_SAMESITE`          | `Lax`                                           | `None` (frontend on another domain)  |

On a server also run `python manage.py collectstatic` once, so the admin
panel gets its CSS and JavaScript.

## Connect the frontend

1. Start this backend (see above). The frontend expects the API at
   `http://127.0.0.1:8000/api/` (see `shared/js/config.js` in the
   frontend).
2. Open the **frontend folder itself** in VS Code (it uses absolute paths
   like `/pages/login.html`) and start it with the Live Server extension.
3. Open it at **`http://127.0.0.1:5500`**, not `localhost:5500`.
   For the browser `localhost` and `127.0.0.1` are different sites, so
   the auth cookies of the API (`127.0.0.1:8000`) would not be sent.

## Authentication

Login works with **username and password**. On success the backend
creates a JWT **access token** (30 minutes) and a **refresh token**
(1 day) and sends both as **HttpOnly cookies** (`access_token`,
`refresh_token`). JavaScript in the browser cannot read them.

- Every protected request is authenticated by the `access_token` cookie
  (custom `CookieJWTAuthentication`).
- When the access token has expired, the frontend calls
  `/api/token/refresh/`, which sets a new `access_token` cookie.
- On logout the refresh token is put on a **blacklist** and both cookies
  are deleted. An old refresh token can never be used again.

Postman stores the cookies automatically after the login request,
no `Authorization` header is needed.

## API endpoints

All URLs start with `/api/`.

### Authentication

| Method | Endpoint           | Description                                    | Auth          |
|--------|--------------------|------------------------------------------------|---------------|
| POST   | `register/`        | Create a user (`username`, `email`, `password`, `confirmed_password`) | no |
| POST   | `login/`           | Log in, sets `access_token` and `refresh_token` cookies | no    |
| POST   | `logout/`          | Blacklist the refresh token, delete the cookies | yes          |
| POST   | `token/refresh/`   | New `access_token` cookie from the refresh cookie | refresh cookie |

### Quizzes

| Method | Endpoint           | Description                                    | Auth          |
|--------|--------------------|------------------------------------------------|---------------|
| POST   | `quizzes/`         | Create a quiz from `{"url": "<YouTube URL>"}`  | yes           |
| GET    | `quizzes/`         | All quizzes of the user, with questions        | yes           |
| GET    | `quizzes/{id}/`    | One quiz with all questions                    | owner         |
| PATCH  | `quizzes/{id}/`    | Change `title` and/or `description`            | owner         |
| DELETE | `quizzes/{id}/`    | Delete the quiz and all its questions (204)    | owner         |

Status codes follow the endpoint documentation: `400` invalid data,
`401` not logged in, `403` quiz of another user, `404` quiz does not
exist. Errors of the AI service get their own codes, see
[Error handling of the AI service](#error-handling-of-the-ai-service).

### Error handling of the AI service

| Situation                                                  | Status | `detail` code / message                 |
|------------------------------------------------------------|--------|-----------------------------------------|
| Video not available, too long or without spoken words      | `400`  | error for the `url` field               |
| Gemini overloaded (`503`), quota used up (`429`), not reachable or too slow – for **all** configured models, or no time left | `503`  | `ai_service_unavailable` |
| Gemini answered, but no model returned a usable quiz       | `502`  | `invalid_ai_response`                   |
| Gemini rejected the request (e.g. invalid API key)         | `500`  | `ai_request_rejected` (server configuration problem) |

- **Fallback models:** Gemini's free models are overloaded from time to
  time ("503 high demand"). The backend first asks `GEMINI_MODEL`; if that
  model is overloaded, unreachable or returns an unusable quiz, it
  automatically tries the models in `GEMINI_FALLBACK_MODELS`.
- **Time limit:** the whole quiz creation has to finish within
  `QUIZ_TIME_LIMIT_SECONDS` (default 90), below the 100 second limit of
  the proxy in front of the live server. Each Gemini model gets only the
  remaining time (at most 25 seconds; Gemini accepts deadlines from 10
  seconds on). If too little time is left for the next model, the API
  answers `503` right away instead of running into a gateway timeout.
- **Logging:** every Gemini error (model, status code, Gemini's message),
  every failed download and every `5xx` response is logged. On the live
  server the log is written to the Gunicorn error log.

## Admin panel

Under `/admin/` quizzes can be listed, filtered (by date and user),
searched and edited. The questions of a quiz are edited **inline** on the
quiz page; single questions also have their own admin page. Blacklisted
tokens can be seen under *Token Blacklist*.

## Special notes

Decisions where the documentation leaves room for interpretation:

- **Only title and description can be changed.** A PATCH with any other
  field (e.g. `video_url`) answers `400`, because the questions belong to
  exactly that video.
- **YouTube links are normalised.** `youtu.be/…`, `/shorts/…`,
  `/embed/…` and mobile links are accepted and saved as
  `https://www.youtube.com/watch?v=<id>`, because the frontend reads the
  `v=` parameter to embed the video.
- **A video that cannot be loaded** (private, deleted, wrong id) answers
  `400` with an error for the `url` field.
- **AI errors** answer `503`, `502` or `500` (see
  [Error handling of the AI service](#error-handling-of-the-ai-service)).
  If Gemini does not return exactly 10 questions with 4 different options,
  nothing is saved.
- **The quiz is written in the language of the video** (a German video
  gives German questions).
- **Gemini model:** `gemini-2.5-flash` is no longer available for new API
  keys. The default is `gemini-3.5-flash-lite`, the free and fastest Flash
  variant (about 3 seconds per quiz). It can be changed with
  `GEMINI_MODEL`; overloaded times are covered by
  `GEMINI_FALLBACK_MODELS`.
- **Maximum video length:** videos longer than `MAX_VIDEO_MINUTES`
  (default 10) answer `400` before anything is downloaded, because Whisper
  needs time on a CPU and the request must finish in time.
- **yt-dlp version:** the course refers to yt-dlp `2025.07.21`. Older
  yt-dlp versions regularly stop working when YouTube changes its site,
  so a current version is used.
- **Processing time:** the quiz is created during the request (the
  frontend waits for the finished quiz). Short videos (1–5 minutes) are
  recommended; a longer video means a longer Whisper run. The live server
  uses the Whisper model `tiny` to stay below the 100 second limit of the
  proxy in front of it.
- **Password rules:** the frontend requires at least 6 characters with
  upper case, lower case and a digit. The backend does not add stricter
  rules, so the frontend validation stays the single source of truth.

## Run the tests

The tests mock yt-dlp, Whisper and Gemini: they run in about one second,
offline and without a Gemini API key.

```bash
python manage.py test
```

With coverage report:

```bash
coverage run manage.py test
```

```bash
coverage report
```

Current state: **59 tests, 100 % coverage**.

PEP 8 check:

```bash
pycodestyle --exclude=env,migrations .
```

GitHub Actions runs the PEP 8 check and the tests (with at least
100 % coverage) on every push and pull request
(`.github/workflows/ci.yml`). After a push to `main` with green tests,
the live server is updated automatically: a signed request to a small
webhook on the server pulls the code, runs the migrations and restarts
Gunicorn.

## Project structure

```
quizly-backend/
├── .github/workflows/ci.yml # Tests + auto-deploy (GitHub Actions)
├── core/                    # Settings and main URL configuration
├── auth_app/
│   ├── api/
│   │   ├── authentication.py   # JWT from the HttpOnly cookie
│   │   ├── serializers.py      # Registration, login, user
│   │   ├── utils.py            # Set / delete auth cookies
│   │   ├── views.py            # Register, login, logout, refresh
│   │   └── urls.py
│   └── tests/                  # Auth tests + shared test helpers
├── quiz_app/
│   ├── api/
│   │   ├── permissions.py      # Only the owner may access a quiz
│   │   ├── serializers.py      # Quiz, question, create (URL check)
│   │   ├── views.py            # QuizViewSet
│   │   └── urls.py
│   ├── tests/                  # Quiz and pipeline tests (AI mocked)
│   ├── admin.py                # Quizzes with inline questions
│   ├── exceptions.py           # 503 / 502 / 500 errors of the AI service
│   ├── models.py               # Quiz, Question
│   └── utils.py                # yt-dlp → Whisper → Gemini pipeline
├── .env.example                # Template for the local .env file
├── manage.py
└── requirements.txt
```
