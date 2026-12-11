"""Student dashboard, profile editing and public seller profiles."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import db
from queries import PRODUCT_SELECT, seller_rating, wishlist_ids
from utils import PHONE_RE, clean, login_required, password_error

bp = Blueprint("dashboard", __name__)

TABS = ("overview", "listings", "rentals", "inquiries")


@bp.route("/dashboard")
@login_required
def overview():
    tab = request.args.get("tab", "overview")
    if tab not in TABS:
        tab = "overview"
    uid = g.user["id"]
    avg, count = seller_rating(uid)
    stats = {
        "active": db.scalar("SELECT COUNT(*) FROM products WHERE seller_id = %s AND status = 'active'", (uid,)),
        "pending": db.scalar("SELECT COUNT(*) FROM products WHERE seller_id = %s AND status = 'pending'", (uid,)),
        "sold": db.scalar("SELECT COUNT(*) FROM products WHERE seller_id = %s AND status = 'sold'", (uid,)),
        "wishlist": db.scalar("SELECT COUNT(*) FROM wishlist WHERE user_id = %s", (uid,)),
        "views": db.scalar("SELECT COALESCE(SUM(views), 0) FROM products WHERE seller_id = %s", (uid,)),
        "rating": avg, "reviews": count,
    }
    listings = db.query(PRODUCT_SELECT + " WHERE p.seller_id = %s AND p.listing_type = 'sell' "
                                         "AND p.status <> 'removed' ORDER BY p.created_at DESC, p.id DESC", (uid,))
    rentals = db.query(PRODUCT_SELECT + " WHERE p.seller_id = %s AND p.listing_type = 'rent' "
                                        "AND p.status <> 'removed' ORDER BY p.created_at DESC, p.id DESC", (uid,))
    sent = db.query("""SELECT i.*, p.title, p.price, p.listing_type, p.status AS product_status, u.full_name AS seller_name
                       FROM inquiries i JOIN products p ON p.id = i.product_id JOIN users u ON u.id = i.seller_id
                       WHERE i.buyer_id = %s ORDER BY i.created_at DESC, i.id DESC""", (uid,))
    received = db.query("""SELECT i.*, p.title, u.full_name AS buyer_name
                           FROM inquiries i JOIN products p ON p.id = i.product_id JOIN users u ON u.id = i.buyer_id
                           WHERE i.seller_id = %s ORDER BY i.created_at DESC, i.id DESC""", (uid,))
    return render_template("dashboard.html", tab=tab, stats=stats, listings=listings, rentals=rentals,
                           sent=sent, received=received, wish_ids=wishlist_ids())


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "GET":
        avg, count = seller_rating(g.user["id"])
        return render_template("profile.html", person=g.user, is_self=True, avg_rating=avg, review_count=count,
                               reviews=[], items=[], wish_ids=set())
    action = request.form.get("action")
    if action == "password":
        current, new, confirm = (request.form.get(k, "") for k in ("current_password", "new_password", "confirm_password"))
        err = None
        if not check_password_hash(g.user["password_hash"], current):
            err = "Your current password is incorrect."
        else:
            err = password_error(new) or (None if new == confirm else "New passwords do not match.")
        if err:
            flash(err, "danger")
        else:
            db.execute("UPDATE users SET password_hash = %s WHERE id = %s", (generate_password_hash(new), g.user["id"]))
            flash("Password changed.", "success")
        return redirect(url_for("dashboard.profile"))

    name = clean(request.form.get("full_name"), 100)
    phone = clean(request.form.get("phone"), 20)
    year = request.form.get("study_year", "")
    errors = []
    if len(name) < 2:
        errors.append("Please enter your full name.")
    if phone and not PHONE_RE.match(phone):
        errors.append("Phone number looks invalid.")
    if year and year not in ("1", "2", "3", "4", "5"):
        errors.append("Choose a valid year of study.")
    if errors:
        for e in errors:
            flash(e, "danger")
        return redirect(url_for("dashboard.profile"))
    db.execute("UPDATE users SET full_name=%s, department=%s, study_year=%s, phone=%s, bio=%s WHERE id=%s",
               (name, clean(request.form.get("department"), 100) or None, int(year) if year else None,
                phone or None, clean(request.form.get("bio"), 300) or None, g.user["id"]))
    flash("Profile updated.", "success")
    return redirect(url_for("dashboard.profile"))


@bp.route("/seller/<int:user_id>")
def seller_profile(user_id):
    """Public profile: only non-private fields (no e-mail, phone or college ID)."""
    person = db.query("SELECT id, full_name, department, study_year, bio, created_at FROM users "
                      "WHERE id = %s AND is_active = 1 AND is_verified = 1", (user_id,), one=True)
    if not person:
        abort(404)
    avg, count = seller_rating(user_id)
    reviews = db.query("""SELECT r.*, u.full_name AS reviewer_name FROM reviews r JOIN users u ON u.id = r.reviewer_id
                          WHERE r.seller_id = %s ORDER BY r.created_at DESC, r.id DESC LIMIT 20""", (user_id,))
    items = db.query(PRODUCT_SELECT + " WHERE p.seller_id = %s AND p.status = 'active' "
                                      "ORDER BY p.created_at DESC, p.id DESC", (user_id,))
    return render_template("profile.html", person=person, is_self=bool(g.user and g.user["id"] == user_id),
                           avg_rating=avg, review_count=count, reviews=reviews, items=items, wish_ids=wishlist_ids())
