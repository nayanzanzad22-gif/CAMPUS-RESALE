# CampusResale – Buy Smart. Sell Easy. Reuse More.

A campus-only marketplace where verified college students **buy, sell and rent** second-hand items.
Built with **Flask (Python)**, **MySQL**, **Bootstrap 5**, HTML5, CSS3 and JavaScript.

## What is included
- Registration with **college-email check + email verification link**, login, logout, forgot / reset password
- Home page (hero search, categories, featured, latest, how it works, about, footer)
- Browse / search / filter (name, category, price, condition, type) / sort / pagination
- Product details, seller info, **in-app messaging**, wishlist, **ratings & reviews**, report listing
- Sell **and** rent listings with **multiple image upload**, edit, delete, mark sold, rental availability
- Student dashboard (profile, listings, rental listings, purchases/inquiries, wishlist, messages, edit profile)
- **Admin panel**: stats, approve/reject listings, remove fake listings, reports, manage users, manage categories
- Security: hashed passwords, CSRF protection, input validation, safe image re-encoding, session login,
  role-based access (student / admin), owner-only edit & delete, login throttling

## 1. Requirements
- Python 3.10 or newer
- MySQL 8 (or MariaDB 10.5+) running locally

## 2. Setup (step by step)

```bash
# 1) go into the project folder
cd campusresale

# 2) create and activate a virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

# 3) install packages
pip install -r requirements.txt

# 4) create your settings file
copy .env.example .env         # Windows
# cp .env.example .env         # macOS / Linux
```

Open `.env` and set at least `SECRET_KEY` and `MYSQL_PASSWORD` (your MySQL root/user password).

```bash
# 5) create the database + tables (creates the "campusresale" database automatically)
python manage.py init-db

# 6) add the 8 categories, sample students and sample products
python manage.py seed

# 7) start the website
python app.py
```

Open **http://127.0.0.1:5000** in your browser.

> Prefer to run the SQL yourself? Import `database/schema.sql` in MySQL Workbench / phpMyAdmin, then run `python manage.py seed`.

## 3. Logins created by the seed data

| Role    | Email                  | Password      |
|---------|------------------------|---------------|
| Admin   | admin@college.edu      | Admin@12345   |
| Student | aarav@college.edu      | Student@123   |
| Student | riya@college.edu       | Student@123   |

(also kabir@, meera@ and dev@college.edu with the same student password)

## 4. Admin account setup
The seed creates a default admin. **Change it before real use**:

```bash
python manage.py create-admin --email you@college.edu --name "Your Name" --password "StrongPass123"
```
Running it with an existing email turns that account into an admin and resets its password.
Admin panel: log in, then use **Admin panel** in the account menu (or open `/admin`).

## 5. Important settings (`.env`)
| Setting | Meaning |
|---|---|
| `ALLOWED_EMAIL_DOMAINS` | Which email domains may register. Example: `mycollege.ac.in` or `.edu,.ac.in`. Leave empty to allow any email while testing. |
| `REQUIRE_LISTING_APPROVAL` | `true`: new listings wait for admin approval. `false`: they go live immediately. |
| `MAIL_SERVER`, `MAIL_USERNAME`, `MAIL_PASSWORD` | SMTP details to send real verification / reset emails (e.g. Gmail SMTP with an app password). |

**No email server yet?** That's fine. When `MAIL_SERVER` is empty, the verification / reset link is shown
on screen right after you register (and printed in the terminal), so you can finish testing.
Admins can also verify a student manually in **Admin → Users → Verify**.

## 6. Quick test without MySQL (optional)
```bash
# Windows PowerShell:  $env:DB_BACKEND="sqlite"
# macOS / Linux:       export DB_BACKEND=sqlite
python manage.py init-db
python manage.py seed
python app.py
```
SQLite is only for trying things out. Use MySQL for the real project.

## 7. Project structure
```
campusresale/
├── app.py              # starts the Flask app
├── config.py           # all settings (reads .env)
├── db.py               # database connection helpers
├── utils.py            # login/admin checks, CSRF, validation, image upload, email
├── queries.py          # shared SQL snippets
├── manage.py           # init-db, seed, create-admin commands
├── routes/             # main, auth, products, dashboard, messages, admin
├── templates/          # HTML pages (Jinja2)
├── static/             # css, js, logo, uploaded images
├── database/           # schema.sql (MySQL), schema_sqlite.sql (testing)
└── tests/smoke_test.py # automatic end-to-end test
```

## 8. Page map
| Page | URL |
|---|---|
| Home | `/` |
| Register / Login | `/register`, `/login` |
| Browse products | `/products` |
| Product details | `/product/<id>` |
| Sell an item | `/sell` |
| Rent items | `/rent` |
| Dashboard | `/dashboard` |
| Wishlist | `/wishlist` |
| Messages | `/messages` |
| Profile | `/profile` |
| Admin panel | `/admin` |

## 9. Running the automatic test
```bash
set DB_BACKEND=sqlite          # Windows (use export on macOS/Linux)
set SQLITE_PATH=test.db
python manage.py init-db --reset
python manage.py seed
python tests/smoke_test.py
```

## 10. Before going live
- Set a long random `SECRET_KEY` and `FLASK_DEBUG=0`
- Change the default admin password
- Run behind HTTPS and set `SESSION_COOKIE_SECURE=true`
- Use a production server such as `gunicorn` or `waitress` instead of `python app.py`
- Configure SMTP so verification emails are really sent

## Troubleshooting
- **`Access denied for user`** – wrong `MYSQL_USER` / `MYSQL_PASSWORD` in `.env`.
- **`Can't connect to MySQL server`** – MySQL is not running or the host/port is wrong.
- **Styles look broken** – Bootstrap loads from a CDN, so you need an internet connection.
- **"Your session expired" message** – refresh the page and submit the form again.
