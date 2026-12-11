"""Admin panel: statistics, users, listings, reports and categories (admin role only)."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import db
from queries import PRODUCT_SELECT, product_images
from utils import admin_required, clean, delete_image_files, redirect_back

bp = Blueprint("admin", __name__, url_prefix="/admin")

TABS = ("overview", "users", "listings", "reports", "categories")


@bp.route("/")
@admin_required
def panel():
    tab = request.args.get("tab", "overview")
    if tab not in TABS:
        tab = "overview"
    stats = {
        "students": db.scalar("SELECT COUNT(*) FROM users WHERE role = 'student'"),
        "products": db.scalar("SELECT COUNT(*) FROM products"),
        "active": db.scalar("SELECT COUNT(*) FROM products WHERE status = 'active'"),
        "sold": db.scalar("SELECT COUNT(*) FROM products WHERE status = 'sold'"),
        "pending": db.scalar("SELECT COUNT(*) FROM products WHERE status = 'pending'"),
        "reported": db.scalar("SELECT COUNT(DISTINCT product_id) FROM reports WHERE status = 'open'"),
    }
    ctx = {"tab": tab, "stats": stats}
    if tab == "overview":
        ctx["pending_items"] = db.query(PRODUCT_SELECT + " WHERE p.status = 'pending' ORDER BY p.created_at ASC LIMIT 6")
        ctx["recent_users"] = db.query("SELECT * FROM users WHERE role = 'student' ORDER BY id DESC LIMIT 5")
    elif tab == "users":
        q = clean(request.args.get("q"), 80)
        if q:
            ctx["users"] = db.query("SELECT * FROM users WHERE full_name LIKE %s OR email LIKE %s OR college_id LIKE %s "
                                    "ORDER BY id DESC LIMIT 200", (f"%{q}%",) * 3)
        else:
            ctx["users"] = db.query("SELECT * FROM users ORDER BY id DESC LIMIT 200")
    elif tab == "listings":
        status = request.args.get("status", "pending")
        if status not in ("pending", "active", "rejected", "sold", "removed", "all"):
            status = "pending"
        where, params = ("", ()) if status == "all" else (" WHERE p.status = %s", (status,))
        ctx["items"] = db.query(PRODUCT_SELECT + where + " ORDER BY p.created_at DESC, p.id DESC LIMIT 200", params)
        ctx["status_filter"] = status
    elif tab == "reports":
        ctx["reports"] = db.query("""
            SELECT r.*, p.title AS product_title, p.status AS product_status, p.seller_id,
                   u.full_name AS reporter_name, s.full_name AS seller_name
            FROM reports r JOIN products p ON p.id = r.product_id
            JOIN users u ON u.id = r.reporter_id JOIN users s ON s.id = p.seller_id
            ORDER BY (r.status = 'open') DESC, r.created_at DESC, r.id DESC LIMIT 200""")
    elif tab == "categories":
        ctx["categories"] = db.query("""SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category_id = c.id) AS item_count
                                        FROM categories c ORDER BY c.id""")
    return render_template("admin.html", **ctx)


# ----------------------------------------------------------------------------- users
@bp.route("/users/<int:user_id>/<action>", methods=["POST"])
@admin_required
def user_action(user_id, action):
    user = db.query("SELECT * FROM users WHERE id = %s", (user_id,), one=True)
    if not user:
        abort(404)
    if user["id"] == g.user["id"] or user["role"] == "admin":
        flash("You cannot change an administrator account from here.", "warning")
    elif action == "suspend":
        db.execute("UPDATE users SET is_active = 0 WHERE id = %s", (user_id,))
        flash(f"{user['full_name']} was suspended.", "success")
    elif action == "activate":
        db.execute("UPDATE users SET is_active = 1 WHERE id = %s", (user_id,))
        flash(f"{user['full_name']} was re-activated.", "success")
    elif action == "verify":
        db.execute("UPDATE users SET is_verified = 1 WHERE id = %s", (user_id,))
        flash(f"{user['full_name']} was verified manually.", "success")
    else:
        abort(404)
    return redirect_back("admin.panel", tab="users")


# ----------------------------------------------------------------------------- listings
@bp.route("/products/<int:product_id>/<action>", methods=["POST"])
@admin_required
def product_action(product_id, action):
    product = db.query("SELECT * FROM products WHERE id = %s", (product_id,), one=True)
    if not product:
        abort(404)
    if action == "approve":
        db.execute("UPDATE products SET status='active', updated_at=CURRENT_TIMESTAMP WHERE id=%s", (product_id,))
        flash("Listing approved and published.", "success")
    elif action == "reject":
        db.execute("UPDATE products SET status='rejected', updated_at=CURRENT_TIMESTAMP WHERE id=%s", (product_id,))
        flash("Listing rejected. The seller can edit and resubmit it.", "info")
    elif action == "remove":
        db.execute("UPDATE products SET status='removed', updated_at=CURRENT_TIMESTAMP WHERE id=%s", (product_id,))
        db.execute("UPDATE reports SET status='resolved' WHERE product_id = %s AND status = 'open'", (product_id,))
        flash("Listing removed from the marketplace.", "success")
    elif action == "feature":
        db.execute("UPDATE products SET is_featured = %s WHERE id = %s", (0 if product["is_featured"] else 1, product_id))
        flash("Featured status updated.", "success")
    elif action == "delete":
        names = [i["filename"] for i in product_images(product_id)]
        db.execute("DELETE FROM products WHERE id = %s", (product_id,))
        delete_image_files(names)
        flash("Listing permanently deleted.", "success")
    else:
        abort(404)
    return redirect_back("admin.panel", tab="listings")


# ----------------------------------------------------------------------------- reports
@bp.route("/reports/<int:report_id>/<action>", methods=["POST"])
@admin_required
def report_action(report_id, action):
    report = db.query("SELECT * FROM reports WHERE id = %s", (report_id,), one=True)
    if not report:
        abort(404)
    if action == "dismiss":
        db.execute("UPDATE reports SET status='dismissed' WHERE id = %s", (report_id,))
        flash("Report dismissed.", "info")
    elif action == "remove":
        db.execute("UPDATE products SET status='removed', updated_at=CURRENT_TIMESTAMP WHERE id = %s", (report["product_id"],))
        db.execute("UPDATE reports SET status='resolved' WHERE product_id = %s AND status = 'open'", (report["product_id"],))
        flash("Listing removed and related reports resolved.", "success")
    else:
        abort(404)
    return redirect(url_for("admin.panel", tab="reports"))


# ----------------------------------------------------------------------------- categories
@bp.route("/categories", methods=["POST"])
@admin_required
def category_add():
    name, icon = clean(request.form.get("name"), 60), clean(request.form.get("icon"), 8) or "📦"
    if len(name) < 2:
        flash("Enter a category name.", "danger")
    elif db.query("SELECT id FROM categories WHERE name = %s", (name,), one=True):
        flash("That category already exists.", "warning")
    else:
        db.execute("INSERT INTO categories (name, icon) VALUES (%s, %s)", (name, icon))
        flash(f"Category '{name}' added.", "success")
    return redirect(url_for("admin.panel", tab="categories"))


@bp.route("/categories/<int:category_id>/<action>", methods=["POST"])
@admin_required
def category_action(category_id, action):
    cat = db.query("SELECT * FROM categories WHERE id = %s", (category_id,), one=True)
    if not cat:
        abort(404)
    if action == "toggle":
        db.execute("UPDATE categories SET is_active = %s WHERE id = %s", (0 if cat["is_active"] else 1, category_id))
        flash("Category visibility updated.", "success")
    elif action == "rename":
        name, icon = clean(request.form.get("name"), 60), clean(request.form.get("icon"), 8) or cat["icon"]
        clash = db.query("SELECT id FROM categories WHERE name = %s AND id <> %s", (name, category_id), one=True)
        if len(name) < 2 or clash:
            flash("Enter a unique category name.", "danger")
        else:
            db.execute("UPDATE categories SET name = %s, icon = %s WHERE id = %s", (name, icon, category_id))
            flash("Category updated.", "success")
    elif action == "delete":
        if db.scalar("SELECT COUNT(*) FROM products WHERE category_id = %s", (category_id,)):
            flash("This category still has listings. Hide it instead of deleting.", "warning")
        else:
            db.execute("DELETE FROM categories WHERE id = %s", (category_id,))
            flash("Category deleted.", "success")
    else:
        abort(404)
    return redirect(url_for("admin.panel", tab="categories"))
