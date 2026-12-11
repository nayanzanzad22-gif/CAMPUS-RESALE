"""Home page and static information pages."""
from flask import Blueprint, render_template

import db
from queries import PRODUCT_SELECT, wishlist_ids

bp = Blueprint("main", __name__)


@bp.route("/")
def index():
    categories = db.query("""
        SELECT c.*, (SELECT COUNT(*) FROM products p WHERE p.category_id = c.id AND p.status = 'active') AS item_count
        FROM categories c WHERE c.is_active = 1 ORDER BY c.id""")
    featured = db.query(PRODUCT_SELECT + " WHERE p.status = 'active' AND p.is_featured = 1 "
                                         "ORDER BY p.created_at DESC, p.id DESC LIMIT 4")
    if len(featured) < 4:   # not enough hand-picked items: top up with the most viewed ones
        seen = [p["id"] for p in featured] or [0]
        marks = ",".join(["%s"] * len(seen))
        featured += db.query(PRODUCT_SELECT + f" WHERE p.status = 'active' AND p.id NOT IN ({marks}) "
                                              "ORDER BY p.views DESC, p.id DESC LIMIT %s", (*seen, 4 - len(featured)))
    latest = db.query(PRODUCT_SELECT + " WHERE p.status = 'active' ORDER BY p.created_at DESC, p.id DESC LIMIT 8")
    stats = {
        "students": db.scalar("SELECT COUNT(*) FROM users WHERE role = 'student' AND is_verified = 1"),
        "listings": db.scalar("SELECT COUNT(*) FROM products WHERE status = 'active'"),
        "rentals": db.scalar("SELECT COUNT(*) FROM products WHERE status = 'active' AND listing_type = 'rent'"),
    }
    return render_template("index.html", categories=categories, featured=featured, latest=latest,
                           stats=stats, wish_ids=wishlist_ids())
