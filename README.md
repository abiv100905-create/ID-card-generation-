# AIGONIC Employee ID Generator

An employee self service portal with individual employee accounts, photo backed digital ID cards, a restricted administrator dashboard, and Excel roster export.

## Requirements

- Python 3.10 or newer
- PostgreSQL database
- Browser with modern HTML canvas support

## Setup

1. Create a PostgreSQL database and copy `backend/.env.example` to `backend/.env`.
2. Set `DATABASE_URL`, a random `SECRET_KEY`, and the authorized admin username, password, and email in `backend/.env`. Use a unique admin password with at least 12 characters.
3. Install backend dependencies from the project root:

   ```powershell
   cd backend
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python setup_admin.py
   uvicorn main:app --host 127.0.0.1 --port 8001
   ```

4. In another terminal, serve the frontend:

   ```powershell
   cd frontend
   python -m http.server 8000 --bind 127.0.0.1
   ```

5. Open <http://127.0.0.1:8000/home.html>. An administrator provisions employee accounts; employees sign in with those credentials.

The setup utility provisions the configured administrator and disables any additional admin-role accounts. There is no public admin registration or password reset endpoint. For admin account recovery, update the protected environment values and rerun `python setup_admin.py` from the backend directory.

## Data and access

- PostgreSQL is the live source of truth. The backend also maintains `backend/employees.xlsx` as a formatted workbook snapshot after employee creation, edits, and deletion; the admin download endpoint regenerates it from the latest database records.
- Photos are stored under `backend/uploads` and are only returned through an authenticated endpoint. Uploads are signature checked and limited to 5 MB.
- Employee records are bound to the signed in employee account. Admin routes require the configured admin username as well as the admin role.
- Passwords use a memory hard password hash. Access tokens expire and logout revokes the current token in the database.
- Never commit `backend/.env`, employee exports, or uploaded photos.

## Main features

- Admin-provisioned employee accounts; each employee can create and edit their own profile.
- Employee name/photo, blood group, personal and emergency phone numbers, and other profile details; ID card PNG download and print-to-PDF with three selectable templates.
- Admin search and department filter, overview counts, record viewing/editing/deletion, profile password change, and formatted Excel export.
- Excel contains employee details, blood group, emergency number, registration date, and photo path; it never contains credentials.
