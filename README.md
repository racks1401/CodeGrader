# CodeGrader

A self-hosted portal for programming assignments. Students submit code, CodeGrader runs it against every test, and instructors review the results, comment on lines and keep the grades.

Built with FastAPI, SQLAlchemy, SQLite, React and TypeScript.

![Instructor reviewing a submission with a comment on line 7](docs/screenshots/review.jpg)

## What it does

**For students**

- Write code in the browser or open a file. Drafts are saved per assignment and language.
- Run the public tests or your own input before submitting. Neither uses an attempt.
- See which output line is wrong, how long each test took and how much memory it used.
- Join a course with a code and follow your grades in one place.

**For instructors**

- Create assignments with public and hidden tests, starter code, an attempt limit, a grace period, a late penalty and a closing time.
- Import tests from a ZIP file.
- Comment on single lines, add or remove points, or set the final score with a reason.
- Re-grade every submission after fixing a test. CodeGrader tells you when grades are out of date and records what changed.
- Compare submissions side by side. Renamed variables, comments and starter code do not hide or cause a match.
- See score distribution and pass rate per test, and export the gradebook as CSV or JSON.

| Solving an assignment | Gradebook |
| --- | --- |
| ![Code editor with a failed test run](docs/screenshots/workspace.jpg) | ![Gradebook with one box per test](docs/screenshots/gradebook.jpg) |

| Similar submissions | Sign in |
| --- | --- |
| ![Two submissions with matching lines marked](docs/screenshots/similarity.jpg) | ![Sign-in page](docs/screenshots/sign-in.jpg) |

## Run it

You need Python 3.11 or newer and Node.js 22 or newer. Java, C++ and C assignments also need `javac`, `g++` and `gcc` on the `PATH`. Languages that are not installed cannot be picked for an assignment.

Build the frontend:

```bash
cd frontend
npm install
npm run build
```

Start the server:

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app
```

Open http://localhost:8000. The first start creates a demo course with these accounts:

| Role | Email | Password |
| --- | --- | --- |
| Instructor | instructor@codegrader.edu | instructor123 |
| Student | alice@codegrader.edu | student123 |
| Student | bob@codegrader.edu | student123 |
| Student | charlie@codegrader.edu | student123 |

To work on the frontend, run `npm run dev` in `frontend` next to the server and open http://localhost:5173.

### Docker

The image contains all five languages and runs student code as a separate user.

```bash
docker build -t codegrader .
docker run -p 8000:8000 -v codegrader-data:/data --memory 4g --pids-limit 1024 codegrader
```

## Settings

Set these as environment variables or in `backend/.env`.

| Variable | Default | Meaning |
| --- | --- | --- |
| `CODEGRADER_AUTO_SEED` | `true` | Creates the demo course and accounts in an empty database. Set it to `false` for real use. |
| `CODEGRADER_INSTRUCTOR_SIGNUP_CODE` | empty | When set, people need this code to register as an instructor |
| `CODEGRADER_DATABASE_URL` | `backend/codegrader.db` | SQLAlchemy database URL |
| `CODEGRADER_JWT_SECRET` | generated | Signs sessions. Without it, a random key is created in `backend/.jwt_secret`. |
| `CODEGRADER_JWT_EXPIRE_MINUTES` | `720` | How long a session lasts |
| `CODEGRADER_MAX_CONCURRENT_RUNS` | half the CPU cores | Submissions graded at the same time |
| `CODEGRADER_MAX_MEMORY_MB` | `256` | Memory limit for a program |
| `CODEGRADER_SANDBOX_USER` | empty | Linux user that runs student code. The server must run as root to switch to it. |

## Importing tests

Put input and output files in a ZIP. Both naming styles work, and tests in a folder named `hidden` are hidden from students:

```
1.in   1.out   hidden/2.in   hidden/2.out
input_1.txt   output_1.txt
```

Add a `manifest.json` to set names and points:

```json
{
  "replace": false,
  "test_cases": [
    { "name": "Empty list", "input_file": "1.in", "output_file": "1.out", "is_hidden": true, "points": 15 }
  ]
}
```

## Security

Student code runs in its own process with a time limit, an output limit, a memory limit and an empty working folder for every test. Server secrets are not passed to it, and child processes are stopped when a test ends.

This is not a full sandbox. Programs can still reach the network, and without `CODEGRADER_SANDBOX_USER` they can read files that the server can read, including the database. Use the Docker image for a real class and do not expose a plain install to people you do not trust. Programs of different students share one user, so run the container on a machine that holds nothing else.

Before real use, turn off the demo accounts and set an instructor code.

## Tests

```bash
cd backend
pytest
```

The API documentation is at http://localhost:8000/docs while the server runs.

## Layout

```
backend/app/routers    API endpoints
backend/app/services   grading, late penalty, re-grading, similarity, reports
backend/app/runner     one runner per language and the process limits
frontend/src/pages     one file per page
frontend/src/components
```
