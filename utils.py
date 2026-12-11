"""Shared helpers: login/admin decorators, CSRF, validation, secure uploads, tokens, e-mail."""
import os
import re
import secrets
import smtplib
import uuid
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps
from urllib.parse import urlparse

from flask import abort, current_app, flash, g, redirect, request, session, url_for
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from markupsafe import Markup, escape
from PIL import Image, UnidentifiedImageError

import db

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
PHONE_RE = re.compile(r"^\+?[0-9][0-9\s\-]{6,14}$")
COLLEGE_ID_RE = re.compile(r"^[A-Za-z0-9\-/_.]{3,40}$")


# ----------------------------------------------------------------------------- validation
def clean(value, max_len=None):
    """Trim whitespace and optionally cut to max_len."""
    value = (value or "").strip()
    return value[:max_len] if max_len else value


def valid_email(email):
    return bool(EMAIL_RE.match(email or "")) and len(email) <= 150


def college_email_ok(email):
    """True if the e-mail domain is allowed by ALLOWED_EMAIL_DOMAINS (empty list = allow all)."""
    allowed = current_app.config["ALLOWED_EMAIL_DOMAINS"]
    if not allowed:
        return True
    domain = email.rsplit("@", 1)[-1].lower()
    for rule in allowed:
        if rule.startswith("."):
            if domain.endswith(rule):
                return True
        elif domain == rule or domain.endswith("." + rule):
            return True
    return False


def password_error(password):
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"[0-9]", password):
        return "Password must contain at least one letter and one number."
    return None


def to_decimal(value, minimum=0, maximum=1_000_000):
    try:
        number = round(float(value), 2)
    except (TypeError, ValueError):
        return None
    if number < minimum or number > maximum:
        return None
    return number


# ----------------------------------------------------------------------------- auth
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))
        if g.user["role"] != "admin":
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def is_safe_url(target):
    """Only allow redirects to paths on this site."""
    if not target:
        return False
    parsed = urlparse(target)
    return not parsed.netloc and not parsed.scheme and target.startswith("/") and not target.startswith("//")


def redirect_back(default_endpoint="main.index", **values):
    ref = request.referrer
    if ref:
        parsed = urlparse(ref)
        if parsed.netloc == request.host:
            return redirect(ref)
    return redirect(url_for(default_endpoint, **values))


# ----------------------------------------------------------------------------- tokens & e-mail
def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"])


def make_token(payload, salt):
    return _serializer().dumps(payload, salt=salt)


def read_token(token, salt, max_age):
    try:
        return _serializer().loads(token, salt=salt, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def send_email(to, subject, body):
    """Send via SMTP when configured. Returns True if really sent, False if only logged."""
    cfg = current_app.config
    if not cfg["MAIL_SERVER"]:
        current_app.logger.warning("MAIL NOT CONFIGURED – e-mail to %s\nSubject: %s\n%s", to, subject, body)
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = cfg["MAIL_FROM"], to, subject
    msg.set_content(body)
    try:
        with smtplib.SMTP(cfg["MAIL_SERVER"], cfg["MAIL_PORT"], timeout=15) as server:
            server.starttls()
            if cfg["MAIL_USERNAME"]:
                server.login(cfg["MAIL_USERNAME"], cfg["MAIL_PASSWORD"])
            server.send_message(msg)
        return True
    except Exception as exc:                         # network / auth problems should not crash the page
        current_app.logger.error("Could not send e-mail: %s", exc)
        return False


# ----------------------------------------------------------------------------- uploads
def save_product_images(files):
    """Validate, re-encode and store uploaded images. Returns a list of saved file names.

    Re-encoding with Pillow removes hidden payloads/metadata, so only real images are stored.
    """
    cfg = current_app.config
    saved = []
    try:
        for storage in files:
            if not storage or not storage.filename:
                continue
            ext = storage.filename.rsplit(".", 1)[-1].lower() if "." in storage.filename else ""
            if ext not in cfg["ALLOWED_IMAGE_EXTENSIONS"]:
                raise ValueError("Only JPG, PNG, WEBP or GIF images are allowed.")
            try:
                Image.open(storage.stream).verify()
                storage.stream.seek(0)
                image = Image.open(storage.stream)
                image = image.convert("RGB")
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
                raise ValueError(f"'{storage.filename}' is not a valid image file.")
            image.thumbnail((1200, 1200))
            name = uuid.uuid4().hex + ".jpg"
            image.save(os.path.join(cfg["UPLOAD_FOLDER"], name), "JPEG", quality=85, optimize=True)
            saved.append(name)
    except ValueError:
        delete_image_files(saved)                     # do not leave half-uploaded files behind
        raise
    return saved


def delete_image_files(names):
    for name in names:
        path = os.path.join(current_app.config["UPLOAD_FOLDER"], os.path.basename(name))
        if os.path.isfile(path):
            os.remove(path)


# ----------------------------------------------------------------------------- app wiring
def init_app(app):
    app.jinja_env.globals["csrf_input"] = csrf_input      # global, so it also works inside imported macros

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        user_id = session.get("user_id")
        if user_id:
            user = db.query("SELECT * FROM users WHERE id = %s AND is_active = 1", (user_id,), one=True)
            if user:
                g.user = user
            else:
                session.clear()
        # CSRF protection for every state-changing request
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token")
            if not sent or not secrets.compare_digest(sent, session.get("csrf_token", "")):
                abort(400, "Your session expired. Please go back, refresh the page and try again.")

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return resp

    @app.context_processor
    def inject_globals():
        unread = 0
        if g.get("user"):
            unread = db.scalar("SELECT COUNT(*) FROM messages WHERE receiver_id = %s AND is_read = 0", (g.user["id"],))
        return {
            "nav_categories": db.query("SELECT * FROM categories WHERE is_active = 1 ORDER BY id"),
            "unread_count": unread,
            "site": app.config,
            "now_year": datetime.now().year,
        }

    @app.template_filter("money")
    def money(value):
        try:
            value = float(value)
        except (TypeError, ValueError):
            return "₹0"
        whole = f"{int(round(value)):d}" if value == int(value) else f"{value:.2f}"
        head, _, tail = whole.partition(".")
        if len(head) > 3:                              # Indian digit grouping: 12,34,567
            last3, rest = head[-3:], head[:-3]
            rest = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", rest)
            head = rest + "," + last3
        return "₹" + head + ("." + tail if tail else "")

    @app.template_filter("datefmt")
    def datefmt(value, fmt="%d %b %Y"):
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value)
            except ValueError:
                return value
        return value.strftime(fmt) if value else ""

    @app.template_filter("timeago")
    def timeago(value):
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value)
            except ValueError:
                return value
        if not value:
            return ""
        now = datetime.utcnow() if current_app.config["DB_BACKEND"] == "sqlite" else datetime.now()
        seconds = int((now - value).total_seconds())
        if seconds < 60:
            return "just now"
        if seconds < 3600:
            return f"{seconds // 60} min ago"
        if seconds < 86400:
            return f"{seconds // 3600} hr ago"
        if seconds < 86400 * 7:
            return f"{seconds // 86400} d ago"
        return value.strftime("%d %b %Y")

    @app.template_filter("stars")
    def stars(value):
        value = int(round(float(value or 0)))
        return Markup("★" * value + "☆" * (5 - value))


def csrf_input():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return Markup('<input type="hidden" name="csrf_token" value="%s">' % escape(session["csrf_token"]))
