"""Registration, e-mail verification, login, logout and password reset."""
import time

from flask import (Blueprint, current_app, flash, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import db
from utils import (clean, college_email_ok, is_safe_url, make_token, password_error, read_token,
                   send_email, valid_email, COLLEGE_ID_RE, PHONE_RE)

bp = Blueprint("auth", __name__)

# very small in-memory brute-force guard: max 5 failed logins per e-mail per 10 minutes
_failed = {}
MAX_FAILS, WINDOW = 5, 600


def _too_many_attempts(email):
    now = time.time()
    attempts = [t for t in _failed.get(email, []) if now - t < WINDOW]
    _failed[email] = attempts
    return len(attempts) >= MAX_FAILS


def _notice(title, text, link=None, link_label=None):
    """Store a message for the 'check your inbox' page. In dev mode the link is shown on screen."""
    session["notice"] = {"title": title, "text": text, "link": link, "link_label": link_label}
    return redirect(url_for("auth.notice"))


def _send_verification(user):
    token = make_token({"id": user["id"], "email": user["email"]}, "verify-email")
    link = url_for("auth.verify_email", token=token, _external=True)
    sent = send_email(user["email"], "Verify your CampusResale account",
                      f"Hi {user['full_name']},\n\nConfirm your college email to activate your account:\n{link}\n\n"
                      "This link is valid for 24 hours.\n\n— CampusResale")
    return link, sent


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html", form={})
    form = {k: clean(request.form.get(k), 150) for k in
            ("full_name", "email", "college_id", "department", "study_year", "phone")}
    form["email"] = form["email"].lower()
    password, confirm = request.form.get("password", ""), request.form.get("confirm_password", "")
    errors = []
    if len(form["full_name"]) < 2:
        errors.append("Please enter your full name.")
    if not valid_email(form["email"]):
        errors.append("Enter a valid email address.")
    elif not college_email_ok(form["email"]):
        errors.append("Please use your official college email address.")
    if not COLLEGE_ID_RE.match(form["college_id"]):
        errors.append("Enter a valid college ID / roll number (3-40 letters, numbers or - / _ .).")
    if form["phone"] and not PHONE_RE.match(form["phone"]):
        errors.append("Phone number looks invalid.")
    year = None
    if form["study_year"]:
        if form["study_year"] in ("1", "2", "3", "4", "5"):
            year = int(form["study_year"])
        else:
            errors.append("Choose a valid year of study.")
    if password_error(password):
        errors.append(password_error(password))
    elif password != confirm:
        errors.append("Passwords do not match.")
    if not errors:
        if db.query("SELECT id FROM users WHERE email = %s", (form["email"],), one=True):
            errors.append("An account with this email already exists.")
        if db.query("SELECT id FROM users WHERE college_id = %s", (form["college_id"],), one=True):
            errors.append("This college ID is already registered.")
    if errors:
        for e in errors:
            flash(e, "danger")
        return render_template("register.html", form=form), 400

    user_id = db.execute(
        "INSERT INTO users (full_name, email, college_id, department, study_year, phone, password_hash) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (form["full_name"], form["email"], form["college_id"], form["department"] or None, year,
         form["phone"] or None, generate_password_hash(password)))
    user = db.query("SELECT * FROM users WHERE id = %s", (user_id,), one=True)
    link, sent = _send_verification(user)
    if sent:
        return _notice("Check your inbox", f"We sent a verification link to {user['email']}. Open it to activate your account.")
    return _notice("Verify your email",
                   "Email sending is not configured on this server, so here is your verification link (development mode).",
                   link, "Verify my email")


@bp.route("/notice")
def notice():
    data = session.pop("notice", None)
    if not data:
        return redirect(url_for("auth.login"))
    return render_template("verify_notice.html", **data)


@bp.route("/verify/<token>")
def verify_email(token):
    data = read_token(token, "verify-email", current_app.config["VERIFY_TOKEN_MAX_AGE"])
    user = db.query("SELECT * FROM users WHERE id = %s", (data["id"],), one=True) if data else None
    if not user or user["email"] != data["email"]:
        flash("This verification link is invalid or has expired. Request a new one below.", "danger")
        return redirect(url_for("auth.resend_verification"))
    db.execute("UPDATE users SET is_verified = 1 WHERE id = %s", (user["id"],))
    flash("Email verified! You can log in now.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/resend-verification", methods=["GET", "POST"])
def resend_verification():
    if request.method == "GET":
        return render_template("forgot_password.html", mode="resend")
    email = clean(request.form.get("email"), 150).lower()
    user = db.query("SELECT * FROM users WHERE email = %s AND is_verified = 0 AND is_active = 1", (email,), one=True)
    if user:
        link, sent = _send_verification(user)
        if not sent:
            return _notice("Verify your email", "Development mode: use this link to verify your email.", link, "Verify my email")
    return _notice("Check your inbox", "If that email has an unverified account, a new verification link is on its way.")


@bp.route("/login", methods=["GET", "POST"])
def login():
    next_url = request.args.get("next") or request.form.get("next") or ""
    if request.method == "GET":
        return render_template("login.html", next=next_url)
    email = clean(request.form.get("email"), 150).lower()
    password = request.form.get("password", "")
    if _too_many_attempts(email):
        flash("Too many failed attempts. Please wait 10 minutes and try again.", "danger")
        return render_template("login.html", next=next_url), 429
    user = db.query("SELECT * FROM users WHERE email = %s", (email,), one=True)
    if not user or not check_password_hash(user["password_hash"], password):
        _failed.setdefault(email, []).append(time.time())
        flash("Incorrect email or password.", "danger")
        return render_template("login.html", next=next_url), 401
    if not user["is_active"]:
        flash("This account has been suspended. Contact the CampusResale admin.", "danger")
        return render_template("login.html", next=next_url), 403
    if not user["is_verified"]:
        flash("Please verify your college email first. Need a new link? Use 'Resend verification'.", "warning")
        return render_template("login.html", next=next_url), 403
    _failed.pop(email, None)
    session.clear()                      # new session on login (prevents session fixation)
    session.permanent = True
    session["user_id"] = user["id"]
    flash(f"Welcome back, {user['full_name'].split()[0]}!", "success")
    if is_safe_url(next_url):
        return redirect(next_url)
    return redirect(url_for("admin.panel") if user["role"] == "admin" else url_for("dashboard.overview"))


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))


@bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "GET":
        return render_template("forgot_password.html", mode="forgot")
    email = clean(request.form.get("email"), 150).lower()
    user = db.query("SELECT * FROM users WHERE email = %s AND is_active = 1", (email,), one=True)
    if user:
        token = make_token({"id": user["id"], "ph": user["password_hash"][-12:]}, "reset-password")
        link = url_for("auth.reset_password", token=token, _external=True)
        sent = send_email(user["email"], "Reset your CampusResale password",
                          f"Hi {user['full_name']},\n\nReset your password using this link (valid for 1 hour):\n{link}\n\n"
                          "If you did not ask for this, ignore this email.\n\n— CampusResale")
        if not sent:
            return _notice("Reset your password", "Development mode: email sending is not configured, so use this link.",
                           link, "Choose a new password")
    return _notice("Check your inbox", "If an account exists for that email, a password reset link has been sent.")


def _user_from_reset_token(token):
    data = read_token(token, "reset-password", current_app.config["RESET_TOKEN_MAX_AGE"])
    if not data:
        return None
    user = db.query("SELECT * FROM users WHERE id = %s AND is_active = 1", (data["id"],), one=True)
    # token stops working once the password changed (hash suffix no longer matches)
    if not user or user["password_hash"][-12:] != data["ph"]:
        return None
    return user


@bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    user = _user_from_reset_token(token)
    if not user:
        flash("This reset link is invalid or has expired. Please request a new one.", "danger")
        return redirect(url_for("auth.forgot_password"))
    if request.method == "GET":
        return render_template("reset_password.html", token=token)
    password, confirm = request.form.get("password", ""), request.form.get("confirm_password", "")
    err = password_error(password) or (None if password == confirm else "Passwords do not match.")
    if err:
        flash(err, "danger")
        return render_template("reset_password.html", token=token), 400
    db.execute("UPDATE users SET password_hash = %s WHERE id = %s", (generate_password_hash(password), user["id"]))
    flash("Password updated. You can log in with your new password.", "success")
    return redirect(url_for("auth.login"))
