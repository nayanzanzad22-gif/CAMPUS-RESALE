"""Browse / search / filter products, product details, sell & rent listings, wishlist, reviews, reports."""
from datetime import date

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for)

import db
from queries import PRODUCT_SELECT, product_images, seller_rating, wishlist_ids
from utils import (clean, delete_image_files, login_required, redirect_back, save_product_images,
                   to_decimal, PHONE_RE)

bp = Blueprint("products", __name__)

SORTS = {
    "newest": "p.created_at DESC, p.id DESC",
    "price_low": "p.price ASC, p.id DESC",
    "price_high": "p.price DESC, p.id DESC",
    "popular": "p.views DESC, p.id DESC",
}


# ----------------------------------------------------------------------------- browse
def _listing_page(template, force_type=None):
    args = request.args
    where, params = ["p.status = 'active'"], []
    q = clean(args.get("q"), 80)
    if q:
        where.append("(p.title LIKE %s OR p.description LIKE %s)")
        params += [f"%{q}%", f"%{q}%"]
    category = args.get("category", type=int)
    if category:
        where.append("p.category_id = %s")
        params.append(category)
    min_price, max_price = to_decimal(args.get("min_price")), to_decimal(args.get("max_price"))
    if args.get("min_price") and min_price is not None:
        where.append("p.price >= %s")
        params.append(min_price)
    if args.get("max_price") and max_price is not None:
        where.append("p.price <= %s")
        params.append(max_price)
    condition = args.get("condition", "")
    if condition in current_app.config["CONDITIONS"]:
        where.append("p.condition_type = %s")
        params.append(condition)
    listing_type = force_type or args.get("type", "")
    if listing_type in ("sell", "rent"):
        where.append("p.listing_type = %s")
        params.append(listing_type)
    if force_type == "rent" and args.get("available") == "1":
        where.append("p.is_available = 1")
    sort = args.get("sort", "newest")
    order = SORTS.get(sort, SORTS["newest"])

    where_sql = " WHERE " + " AND ".join(where)
    total = db.scalar("SELECT COUNT(*) FROM products p" + where_sql, params)
    per_page = current_app.config["ITEMS_PER_PAGE"]
    pages = max(1, -(-total // per_page))
    page = min(max(args.get("page", 1, type=int), 1), pages)
    items = db.query(PRODUCT_SELECT + where_sql + f" ORDER BY {order} LIMIT %s OFFSET %s",
                     (*params, per_page, (page - 1) * per_page))
    categories = db.query("SELECT * FROM categories WHERE is_active = 1 ORDER BY id")
    # keep filters when moving between pages
    keep = {k: v for k, v in args.items() if k != "page" and v}
    return render_template(template, items=items, total=total, page=page, pages=pages, categories=categories,
                           filters=args, keep=keep, wish_ids=wishlist_ids(), sort=sort)


@bp.route("/products")
def browse():
    return _listing_page("products.html")


@bp.route("/rent")
def rent():
    return _listing_page("rent.html", force_type="rent")


# ----------------------------------------------------------------------------- details
def _get_visible_product(product_id):
    product = db.query(PRODUCT_SELECT + " WHERE p.id = %s", (product_id,), one=True)
    if not product:
        abort(404)
    is_owner = g.user and g.user["id"] == product["seller_id"]
    is_admin = g.user and g.user["role"] == "admin"
    if product["status"] not in ("active", "sold") and not (is_owner or is_admin):
        abort(404)
    return product


@bp.route("/product/<int:product_id>")
def details(product_id):
    product = _get_visible_product(product_id)
    is_owner = bool(g.user and g.user["id"] == product["seller_id"])
    if not is_owner:
        db.execute("UPDATE products SET views = views + 1 WHERE id = %s", (product_id,))
    seller = db.query("SELECT id, full_name, department, study_year, created_at FROM users WHERE id = %s",
                      (product["seller_id"],), one=True)
    avg, count = seller_rating(seller["id"])
    reviews = db.query("""SELECT r.*, u.full_name AS reviewer_name FROM reviews r
                          JOIN users u ON u.id = r.reviewer_id WHERE r.seller_id = %s
                          ORDER BY r.created_at DESC, r.id DESC LIMIT 5""", (seller["id"],))
    seller_items = db.scalar("SELECT COUNT(*) FROM products WHERE seller_id = %s AND status = 'active'", (seller["id"],))
    related = db.query(PRODUCT_SELECT + " WHERE p.status = 'active' AND p.category_id = %s AND p.id <> %s "
                                        "ORDER BY p.created_at DESC LIMIT 4", (product["category_id"], product_id))
    can_review = bool(g.user and not is_owner and db.query(
        "SELECT id FROM inquiries WHERE buyer_id = %s AND seller_id = %s", (g.user["id"], seller["id"]), one=True))
    my_review = db.query("SELECT * FROM reviews WHERE seller_id = %s AND reviewer_id = %s",
                         (seller["id"], g.user["id"]), one=True) if g.user else None
    return render_template("product_details.html", p=product, images=product_images(product_id), seller=seller,
                           avg_rating=avg, review_count=count, reviews=reviews, seller_items=seller_items,
                           related=related, is_owner=is_owner, can_review=can_review, my_review=my_review,
                           wish_ids=wishlist_ids())


# ----------------------------------------------------------------------------- create / edit
def _read_listing_form():
    """Validate listing form data. Returns (data, errors)."""
    f, cfg = request.form, current_app.config
    errors = []
    data = {
        "title": clean(f.get("title"), 120),
        "description": clean(f.get("description"), 2000),
        "condition_type": f.get("condition_type", ""),
        "listing_type": f.get("listing_type", "sell"),
        "contact_phone": clean(f.get("contact_phone"), 20),
        "pickup_location": clean(f.get("pickup_location"), 150),
        "rent_period": f.get("rent_period") or None,
        "available_from": f.get("available_from") or None,
    }
    if len(data["title"]) < 3:
        errors.append("Item name must be at least 3 characters.")
    category_id = f.get("category_id", type=int)
    if not category_id or not db.query("SELECT id FROM categories WHERE id = %s AND is_active = 1", (category_id,), one=True):
        errors.append("Choose a valid category.")
    data["category_id"] = category_id
    data["price"] = to_decimal(f.get("price"))
    if data["price"] is None:
        errors.append("Enter a valid price (0 to 10,00,000).")
    if data["condition_type"] not in cfg["CONDITIONS"]:
        errors.append("Choose the item's condition.")
    if data["listing_type"] not in ("sell", "rent"):
        errors.append("Choose whether you want to sell or rent this item.")
    if data["listing_type"] == "rent":
        if data["rent_period"] not in cfg["RENT_PERIODS"]:
            errors.append("Choose the rental period (day / week / month).")
        if data["available_from"]:
            try:
                date.fromisoformat(data["available_from"])
            except ValueError:
                errors.append("Enter a valid 'available from' date.")
    else:
        data["rent_period"], data["available_from"] = None, None
    if not PHONE_RE.match(data["contact_phone"]):
        errors.append("Enter a valid contact phone number.")
    if len(data["pickup_location"]) < 3:
        errors.append("Enter a pickup location on campus.")
    return data, errors


@bp.route("/sell", methods=["GET", "POST"])
@login_required
def sell():
    categories = db.query("SELECT * FROM categories WHERE is_active = 1 ORDER BY id")
    default_type = "rent" if request.args.get("type") == "rent" else "sell"
    if request.method == "GET":
        return render_template("sell.html", p=None, categories=categories, images=[],
                               form={"listing_type": default_type, "contact_phone": g.user["phone"] or ""})
    data, errors = _read_listing_form()
    files = [f for f in request.files.getlist("images") if f and f.filename]
    if len(files) > current_app.config["MAX_IMAGES_PER_PRODUCT"]:
        errors.append(f"You can upload at most {current_app.config['MAX_IMAGES_PER_PRODUCT']} images.")
    saved = []
    if not errors:
        try:
            saved = save_product_images(files)
        except ValueError as exc:
            errors.append(str(exc))
    if errors:
        for e in errors:
            flash(e, "danger")
        return render_template("sell.html", p=None, categories=categories, images=[], form=request.form), 400

    status = "pending" if current_app.config["REQUIRE_LISTING_APPROVAL"] else "active"
    product_id = db.execute(
        """INSERT INTO products (seller_id, category_id, title, description, price, condition_type, listing_type,
                                 rent_period, available_from, contact_phone, pickup_location, status)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (g.user["id"], data["category_id"], data["title"], data["description"], data["price"],
         data["condition_type"], data["listing_type"], data["rent_period"], data["available_from"],
         data["contact_phone"], data["pickup_location"], status))
    for position, name in enumerate(saved):
        db.execute("INSERT INTO product_images (product_id, filename, position) VALUES (%s,%s,%s)",
                   (product_id, name, position))
    if status == "pending":
        flash("Listing submitted! It will appear on the marketplace after admin approval.", "success")
    else:
        flash("Your listing is live!", "success")
    return redirect(url_for("products.details", product_id=product_id))


def _owned_product_or_404(product_id):
    product = db.query("SELECT * FROM products WHERE id = %s", (product_id,), one=True)
    if not product:
        abort(404)
    if product["seller_id"] != g.user["id"] and g.user["role"] != "admin":
        abort(403)                                    # nobody else may edit / delete
    return product


@bp.route("/product/<int:product_id>/edit", methods=["GET", "POST"])
@login_required
def edit(product_id):
    product = _owned_product_or_404(product_id)
    categories = db.query("SELECT * FROM categories WHERE is_active = 1 ORDER BY id")
    images = product_images(product_id)
    if request.method == "GET":
        form = dict(product)
        form["category_id"] = product["category_id"]
        form["available_from"] = str(product["available_from"] or "")
        return render_template("sell.html", p=product, categories=categories, images=images, form=form)

    data, errors = _read_listing_form()
    remove_ids = {int(i) for i in request.form.getlist("remove_images") if i.isdigit()}
    keep = [i for i in images if i["id"] not in remove_ids]
    files = [f for f in request.files.getlist("images") if f and f.filename]
    if len(keep) + len(files) > current_app.config["MAX_IMAGES_PER_PRODUCT"]:
        errors.append(f"A listing can have at most {current_app.config['MAX_IMAGES_PER_PRODUCT']} images.")
    saved = []
    if not errors:
        try:
            saved = save_product_images(files)
        except ValueError as exc:
            errors.append(str(exc))
    if errors:
        for e in errors:
            flash(e, "danger")
        return render_template("sell.html", p=product, categories=categories, images=images, form=request.form), 400

    status = product["status"]
    if status == "rejected":                          # edited after rejection = resubmitted for review
        status = "pending" if current_app.config["REQUIRE_LISTING_APPROVAL"] else "active"
    db.execute(
        """UPDATE products SET category_id=%s, title=%s, description=%s, price=%s, condition_type=%s,
                  listing_type=%s, rent_period=%s, available_from=%s, contact_phone=%s, pickup_location=%s,
                  status=%s, updated_at=CURRENT_TIMESTAMP WHERE id=%s""",
        (data["category_id"], data["title"], data["description"], data["price"], data["condition_type"],
         data["listing_type"], data["rent_period"], data["available_from"], data["contact_phone"],
         data["pickup_location"], status, product_id))
    removed = [i["filename"] for i in images if i["id"] in remove_ids]
    for image in images:
        if image["id"] in remove_ids:
            db.execute("DELETE FROM product_images WHERE id = %s", (image["id"],))
    delete_image_files(removed)
    start = len(keep)
    for offset, name in enumerate(saved):
        db.execute("INSERT INTO product_images (product_id, filename, position) VALUES (%s,%s,%s)",
                   (product_id, name, start + offset))
    flash("Listing updated.", "success")
    return redirect(url_for("products.details", product_id=product_id))


@bp.route("/product/<int:product_id>/delete", methods=["POST"])
@login_required
def delete(product_id):
    product = _owned_product_or_404(product_id)
    names = [i["filename"] for i in product_images(product_id)]
    db.execute("DELETE FROM products WHERE id = %s", (product_id,))   # images, wishlist, messages cascade
    delete_image_files(names)
    flash(f"'{product['title']}' was deleted.", "info")
    return redirect(url_for("dashboard.overview", tab="listings"))


@bp.route("/product/<int:product_id>/status", methods=["POST"])
@login_required
def change_status(product_id):
    product = _owned_product_or_404(product_id)
    action = request.form.get("action")
    if action == "sold" and product["status"] == "active":
        db.execute("UPDATE products SET status='sold', updated_at=CURRENT_TIMESTAMP WHERE id=%s", (product_id,))
        flash("Marked as sold. Congratulations!", "success")
    elif action == "relist" and product["status"] == "sold":
        db.execute("UPDATE products SET status='active', updated_at=CURRENT_TIMESTAMP WHERE id=%s", (product_id,))
        flash("Listing is active again.", "success")
    elif action == "toggle_available" and product["listing_type"] == "rent":
        db.execute("UPDATE products SET is_available = %s WHERE id = %s", (0 if product["is_available"] else 1, product_id))
        flash("Rental availability updated.", "success")
    else:
        flash("That action is not possible for this listing right now.", "warning")
    return redirect_back("dashboard.overview")


# ----------------------------------------------------------------------------- wishlist
@bp.route("/wishlist")
@login_required
def wishlist():
    items = db.query(PRODUCT_SELECT + " JOIN wishlist w ON w.product_id = p.id WHERE w.user_id = %s "
                                      "AND p.status IN ('active','sold') ORDER BY w.created_at DESC, w.id DESC",
                     (g.user["id"],))
    return render_template("wishlist.html", items=items, wish_ids={i["id"] for i in items})


@bp.route("/wishlist/toggle/<int:product_id>", methods=["POST"])
@login_required
def toggle_wishlist(product_id):
    product = db.query("SELECT id, seller_id, status FROM products WHERE id = %s", (product_id,), one=True)
    if not product or product["status"] not in ("active", "sold"):
        abort(404)
    exists = db.query("SELECT id FROM wishlist WHERE user_id = %s AND product_id = %s", (g.user["id"], product_id), one=True)
    if exists:
        db.execute("DELETE FROM wishlist WHERE id = %s", (exists["id"],))
        flash("Removed from your wishlist.", "info")
    else:
        db.execute("INSERT INTO wishlist (user_id, product_id) VALUES (%s, %s)", (g.user["id"], product_id))
        flash("Saved to your wishlist.", "success")
    return redirect_back("products.browse")


# ----------------------------------------------------------------------------- contact / review / report
@bp.route("/product/<int:product_id>/contact", methods=["POST"])
@login_required
def contact_seller(product_id):
    product = db.query("SELECT * FROM products WHERE id = %s AND status = 'active'", (product_id,), one=True)
    if not product:
        abort(404)
    if product["seller_id"] == g.user["id"]:
        flash("This is your own listing.", "warning")
        return redirect(url_for("products.details", product_id=product_id))
    body = clean(request.form.get("message"), 1000)
    if len(body) < 2:
        flash("Write a short message to the seller.", "danger")
        return redirect(url_for("products.details", product_id=product_id))
    if not db.query("SELECT id FROM inquiries WHERE product_id = %s AND buyer_id = %s", (product_id, g.user["id"]), one=True):
        db.execute("INSERT INTO inquiries (product_id, buyer_id, seller_id, message) VALUES (%s,%s,%s,%s)",
                   (product_id, g.user["id"], product["seller_id"], body))
    db.execute("INSERT INTO messages (sender_id, receiver_id, product_id, body) VALUES (%s,%s,%s,%s)",
               (g.user["id"], product["seller_id"], product_id, body))
    flash("Message sent to the seller.", "success")
    return redirect(url_for("messages.thread", other_id=product["seller_id"], product_id=product_id))


@bp.route("/seller/<int:seller_id>/review", methods=["POST"])
@login_required
def review_seller(seller_id):
    if seller_id == g.user["id"]:
        abort(403)
    if not db.query("SELECT id FROM users WHERE id = %s AND is_active = 1", (seller_id,), one=True):
        abort(404)
    if not db.query("SELECT id FROM inquiries WHERE buyer_id = %s AND seller_id = %s", (g.user["id"], seller_id), one=True):
        flash("You can review a seller after contacting them about an item.", "warning")
        return redirect_back("main.index")
    rating = request.form.get("rating", type=int)
    if rating not in (1, 2, 3, 4, 5):
        flash("Choose a rating from 1 to 5 stars.", "danger")
        return redirect_back("main.index")
    comment = clean(request.form.get("comment"), 500) or None
    existing = db.query("SELECT id FROM reviews WHERE seller_id = %s AND reviewer_id = %s", (seller_id, g.user["id"]), one=True)
    if existing:
        db.execute("UPDATE reviews SET rating=%s, comment=%s, created_at=CURRENT_TIMESTAMP WHERE id=%s",
                   (rating, comment, existing["id"]))
        flash("Your review was updated.", "success")
    else:
        db.execute("INSERT INTO reviews (seller_id, reviewer_id, rating, comment) VALUES (%s,%s,%s,%s)",
                   (seller_id, g.user["id"], rating, comment))
        flash("Thanks for reviewing this seller.", "success")
    return redirect_back("main.index")


@bp.route("/product/<int:product_id>/report", methods=["POST"])
@login_required
def report(product_id):
    product = db.query("SELECT id, seller_id FROM products WHERE id = %s", (product_id,), one=True)
    if not product:
        abort(404)
    if product["seller_id"] == g.user["id"]:
        flash("You cannot report your own listing.", "warning")
        return redirect(url_for("products.details", product_id=product_id))
    reason = request.form.get("reason", "")
    if reason not in current_app.config["REPORT_REASONS"]:
        flash("Choose a reason for the report.", "danger")
        return redirect(url_for("products.details", product_id=product_id))
    if db.query("SELECT id FROM reports WHERE product_id = %s AND reporter_id = %s AND status = 'open'",
                (product_id, g.user["id"]), one=True):
        flash("You already reported this listing. Our admins will review it.", "info")
    else:
        db.execute("INSERT INTO reports (product_id, reporter_id, reason, details) VALUES (%s,%s,%s,%s)",
                   (product_id, g.user["id"], reason, clean(request.form.get("details"), 500) or None))
        flash("Thanks. The listing was reported and will be reviewed by an admin.", "success")
    return redirect(url_for("products.details", product_id=product_id))
