"""Reusable SQL snippets and small data helpers shared by several routes."""
from flask import g

import db

# Base SELECT used for every product card / list. Add your own WHERE / ORDER BY after it.
PRODUCT_SELECT = """
SELECT p.*, c.name AS category_name, c.icon AS category_icon,
       u.full_name AS seller_name, u.department AS seller_department,
       (SELECT i.filename FROM product_images i WHERE i.product_id = p.id
         ORDER BY i.position, i.id LIMIT 1) AS cover
FROM products p
JOIN categories c ON c.id = p.category_id
JOIN users u ON u.id = p.seller_id
"""


def wishlist_ids():
    """Set of product ids saved by the logged-in user (empty set for guests)."""
    if not g.get("user"):
        return set()
    rows = db.query("SELECT product_id FROM wishlist WHERE user_id = %s", (g.user["id"],))
    return {r["product_id"] for r in rows}


def seller_rating(seller_id):
    """Returns (average rating, number of reviews) for a seller."""
    row = db.query("SELECT AVG(rating) AS avg_rating, COUNT(*) AS total FROM reviews WHERE seller_id = %s",
                   (seller_id,), one=True)
    avg = float(row["avg_rating"]) if row and row["avg_rating"] is not None else 0.0
    return round(avg, 1), int(row["total"] if row else 0)


def product_images(product_id):
    return db.query("SELECT * FROM product_images WHERE product_id = %s ORDER BY position, id", (product_id,))
