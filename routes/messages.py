"""Simple in-app messaging. A conversation = two students talking about one product."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import db
from utils import clean, login_required

bp = Blueprint("messages", __name__)


def _conversations(uid):
    rows = db.query("""
        SELECT m.*, p.title AS product_title, s.full_name AS sender_name, r.full_name AS receiver_name
        FROM messages m
        JOIN products p ON p.id = m.product_id
        JOIN users s ON s.id = m.sender_id
        JOIN users r ON r.id = m.receiver_id
        WHERE m.sender_id = %s OR m.receiver_id = %s
        ORDER BY m.id DESC""", (uid, uid))
    seen, convos = {}, []
    for m in rows:                               # newest first, so first hit per thread = latest message
        other_id = m["receiver_id"] if m["sender_id"] == uid else m["sender_id"]
        key = (other_id, m["product_id"])
        if key not in seen:
            seen[key] = {"other_id": other_id,
                         "other_name": m["receiver_name"] if m["sender_id"] == uid else m["sender_name"],
                         "product_id": m["product_id"], "product_title": m["product_title"],
                         "last": m, "unread": 0}
            convos.append(seen[key])
        if m["receiver_id"] == uid and not m["is_read"]:
            seen[key]["unread"] += 1
    return convos


@bp.route("/messages")
@login_required
def inbox():
    return render_template("messages.html", convos=_conversations(g.user["id"]), active=None, thread=[])


@bp.route("/messages/<int:other_id>/<int:product_id>")
@login_required
def thread(other_id, product_id):
    uid = g.user["id"]
    other = db.query("SELECT id, full_name, department FROM users WHERE id = %s AND is_active = 1", (other_id,), one=True)
    product = db.query("SELECT id, title, seller_id, status, price, listing_type FROM products WHERE id = %s", (product_id,), one=True)
    if not other or not product or other_id == uid:
        abort(404)
    if uid != product["seller_id"] and other_id != product["seller_id"]:
        abort(404)                                # a thread must involve the product's seller
    msgs = db.query("""SELECT m.*, u.full_name AS sender_name FROM messages m JOIN users u ON u.id = m.sender_id
                       WHERE m.product_id = %s AND ((m.sender_id = %s AND m.receiver_id = %s)
                          OR (m.sender_id = %s AND m.receiver_id = %s)) ORDER BY m.id ASC""",
                    (product_id, uid, other_id, other_id, uid))
    if not msgs and uid == product["seller_id"]:
        abort(404)                                # sellers cannot start threads with random students
    db.execute("UPDATE messages SET is_read = 1 WHERE receiver_id = %s AND sender_id = %s AND product_id = %s AND is_read = 0",
               (uid, other_id, product_id))
    convos = _conversations(uid)
    for c in convos:
        if c["other_id"] == other_id and c["product_id"] == product_id:
            c["unread"] = 0
    return render_template("messages.html", convos=convos, thread=msgs,
                           active={"other": other, "product": product})


@bp.route("/messages/<int:other_id>/<int:product_id>/send", methods=["POST"])
@login_required
def send(other_id, product_id):
    uid = g.user["id"]
    product = db.query("SELECT id, seller_id FROM products WHERE id = %s", (product_id,), one=True)
    other = db.query("SELECT id FROM users WHERE id = %s AND is_active = 1", (other_id,), one=True)
    if not product or not other or other_id == uid or (uid != product["seller_id"] and other_id != product["seller_id"]):
        abort(404)
    body = clean(request.form.get("body"), 1000)
    if not body:
        flash("Type a message first.", "warning")
    else:
        db.execute("INSERT INTO messages (sender_id, receiver_id, product_id, body) VALUES (%s,%s,%s,%s)",
                   (uid, other_id, product_id, body))
    return redirect(url_for("messages.thread", other_id=other_id, product_id=product_id) + "#end")
