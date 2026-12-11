"""End-to-end smoke test. Run with a fresh SQLite DB:

    DB_BACKEND=sqlite SQLITE_PATH=/tmp/cr_test.db python manage.py init-db --reset
    DB_BACKEND=sqlite SQLITE_PATH=/tmp/cr_test.db python manage.py seed
    DB_BACKEND=sqlite SQLITE_PATH=/tmp/cr_test.db python tests/smoke_test.py
"""
import io
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image

import db
from app import app

app.config["TESTING"] = False
fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if not cond else ""))
    if not cond:
        fails.append(name)


def client():
    c = app.test_client()
    with c.session_transaction() as s:
        s["csrf_token"] = "tok"
    return c


def post(c, url, data=None, **kw):
    with c.session_transaction() as s:        # login() clears the session, so set the CSRF token again
        s["csrf_token"] = "tok"
    data = dict(data or {})
    data["csrf_token"] = "tok"
    return c.post(url, data=data, **kw)


def login(email, pw):
    c = client()
    r = post(c, "/login", {"email": email, "password": pw})
    return c, r


def png_bytes():
    buf = io.BytesIO()
    Image.new("RGB", (50, 40), "red").save(buf, "PNG")
    buf.seek(0)
    return buf


# ---- public pages
c = client()
for url in ["/", "/products", "/rent", "/login", "/register", "/forgot-password", "/product/1", "/seller/1",
            "/products?q=calc&category=2&min_price=100&max_price=900&condition=Good&sort=price_low",
            "/rent?available=1"]:
    r = c.get(url)
    check(f"GET {url}", r.status_code == 200, r.status_code)
check("search finds calculator", b"Casio" in c.get("/products?q=Casio").data)
check("rent page lists rentals only", b"Arduino" not in c.get("/rent").data and b"Lab Kit" in c.get("/rent").data)
check("protected /dashboard redirects", c.get("/dashboard").status_code == 302)
check("/admin blocked for guests", c.get("/admin/").status_code == 302)
check("404 page", c.get("/nope").status_code == 404)
check("POST without csrf rejected", app.test_client().post("/login", data={"email": "a", "password": "b"}).status_code == 400)

# ---- registration + verification
c = client()
r = post(c, "/register", {"full_name": "Test Student", "email": "test@gmail.com", "college_id": "T1", "password": "abc12345", "confirm_password": "abc12345"})
check("non-college email rejected", r.status_code == 400)
r = post(c, "/register", {"full_name": "Test Student", "email": "tester@college.edu", "college_id": "TST001", "password": "abc12345", "confirm_password": "abc12345"})
check("register ok -> notice", r.status_code == 302)
page = c.get("/notice").data.decode()
m = re.search(r'href="(http[^"]+/verify/[^"]+)"', page)
check("dev verification link shown", bool(m))
r = post(c, "/login", {"email": "tester@college.edu", "password": "abc12345"})
check("unverified login blocked", r.status_code == 403)
c.get(m.group(1).replace("http://localhost", ""))
c2, r = login("tester@college.edu", "abc12345")
check("verified login works", r.status_code == 302)
check("wrong password rejected", login("tester@college.edu", "wrongpass1")[1].status_code == 401)

# ---- sell (needs approval)
r = c2.get("/sell")
check("sell page", r.status_code == 200)
form = {"title": "Test Calculator", "category_id": "2", "listing_type": "sell", "price": "400", "condition_type": "Good",
        "contact_phone": "9999999999", "pickup_location": "Library", "description": "nice"}
r = post(c2, "/sell", {**form, "images": [(png_bytes(), "a.png"), (png_bytes(), "b.png")]}, content_type="multipart/form-data")
check("create listing", r.status_code == 302, r.status_code)
pid = int(r.headers["Location"].rsplit("/", 1)[1])
check("pending listing hidden from public", client().get(f"/product/{pid}").status_code == 404)
check("owner sees pending listing", c2.get(f"/product/{pid}").status_code == 200)
with app.app_context():
    n = db.scalar("SELECT COUNT(*) FROM product_images WHERE product_id = %s", (pid,))
    check("image rows = 2", n == 2, n)
r = post(c2, "/sell", {**form, "images": [(io.BytesIO(b"<?php evil ?>"), "x.png")]}, content_type="multipart/form-data")
check("fake image rejected", r.status_code == 400)
r = post(c2, "/sell", {**form, "price": "-5"}, content_type="multipart/form-data")
check("negative price rejected", r.status_code == 400)

# ---- admin approves
adm, r = login("admin@college.edu", "Admin@12345")
check("admin login", r.status_code == 302)
for tab in ["overview", "listings", "reports", "users", "categories"]:
    check(f"admin tab {tab}", adm.get(f"/admin/?tab={tab}").status_code == 200)
check("student blocked from admin", c2.get("/admin/").status_code == 403)
r = post(adm, f"/admin/products/{pid}/approve")
check("admin approve", r.status_code == 302)
check("approved listing public", client().get(f"/product/{pid}").status_code == 200)

# ---- buyer flow
buyer, _ = login("riya@college.edu", "Student@123")
check("buyer sees listing", b"Test Calculator" in buyer.get("/products").data)
r = post(buyer, f"/wishlist/toggle/{pid}")
check("wishlist add", r.status_code == 302 and b"Test Calculator" in buyer.get("/wishlist").data)
post(buyer, f"/wishlist/toggle/{pid}")
check("wishlist remove", b"Test Calculator" not in buyer.get("/wishlist").data)
r = post(buyer, f"/product/{pid}/contact", {"message": "Is it available?"})
check("contact seller", r.status_code == 302)
with app.app_context():
    rid = db.scalar("SELECT id FROM users WHERE email='riya@college.edu'")
    tid = db.scalar("SELECT id FROM users WHERE email='tester@college.edu'")
check("seller opens thread", b"Is it available?" in c2.get(f"/messages/{rid}/{pid}").data)
r = post(c2, f"/messages/{rid}/{pid}/send", {"body": "Yes, still available"})
check("seller replies", r.status_code == 302)
check("buyer sees reply", b"still available" in buyer.get(f"/messages/{tid}/{pid}").data)
check("third party cannot read thread", login("kabir@college.edu", "Student@123")[0].get(f"/messages/{rid}/{pid}").status_code == 404)
r = post(buyer, f"/seller/{tid}/review", {"rating": "5", "comment": "Great"})
check("review seller", r.status_code == 302)
check("rating shown", b"Great" in client().get(f"/product/{pid}").data)
r = post(buyer, f"/product/{pid}/report", {"reason": "Suspicious seller", "details": "test"})
check("report listing", r.status_code == 302)
check("report visible to admin", b"Suspicious seller" in adm.get("/admin/?tab=reports").data)
check("dashboard tabs", all(c2.get(f"/dashboard?tab={t}").status_code == 200 for t in ["overview", "listings", "rentals", "inquiries"]))
check("buyer inquiries tab", b"Test Calculator" in buyer.get("/dashboard?tab=inquiries").data)
check("profile page", c2.get("/profile").status_code == 200)
r = post(c2, "/profile", {"action": "profile", "full_name": "Test Student", "department": "CSE", "study_year": "2", "phone": "9999999999", "bio": "hi"})
check("profile edit", r.status_code == 302)

# ---- authorization
check("buyer cannot edit other's listing", buyer.get(f"/product/{pid}/edit").status_code == 403)
check("buyer cannot delete other's listing", post(buyer, f"/product/{pid}/delete").status_code == 403)
check("owner edit page", c2.get(f"/product/{pid}/edit").status_code == 200)
r = post(c2, f"/product/{pid}/edit", {**form, "title": "Test Calculator v2", "price": "350"}, content_type="multipart/form-data")
check("owner edit save", r.status_code == 302 and b"v2" in c2.get(f"/product/{pid}").data)
r = post(c2, f"/product/{pid}/status", {"action": "sold"})
check("mark sold", r.status_code == 302)

# ---- rent listing + availability
r = post(c2, "/sell", {**form, "title": "Rent Drill", "listing_type": "rent", "rent_period": "day", "price": "50", "available_from": "2026-12-20"}, content_type="multipart/form-data")
rid2 = int(r.headers["Location"].rsplit("/", 1)[1])
post(adm, f"/admin/products/{rid2}/approve")
check("rental visible", b"Rent Drill" in client().get("/rent").data)
post(c2, f"/product/{rid2}/status", {"action": "toggle_available"})
check("rental availability toggled", b"Currently rented" in client().get("/rent").data)

# ---- admin actions
post(adm, "/admin/categories", {"name": "Sports Gear", "icon": "⚽"})
check("category added", b"Sports Gear" in adm.get("/admin/?tab=categories").data)
post(adm, f"/admin/products/{rid2}/remove")
check("removed listing hidden", client().get(f"/product/{rid2}").status_code == 404)
with app.app_context():
    cid = db.scalar("SELECT id FROM categories WHERE name='Sports Gear'")
post(adm, f"/admin/categories/{cid}/delete")
check("category deleted", b"Sports Gear" not in adm.get("/admin/?tab=categories").data)
with app.app_context():
    kid = db.scalar("SELECT id FROM users WHERE email='kabir@college.edu'")
post(adm, f"/admin/users/{kid}/suspend")
check("suspended user cannot log in", login("kabir@college.edu", "Student@123")[1].status_code == 403)
post(adm, f"/admin/users/{kid}/activate")

# ---- password reset
c3 = client()
post(c3, "/forgot-password", {"email": "tester@college.edu"})
m = re.search(r'href="(http[^"]+/reset-password/[^"]+)"', c3.get("/notice").data.decode())
check("reset link shown", bool(m))
path = m.group(1).replace("http://localhost", "")
check("reset form", c3.get(path).status_code == 200)
r = post(c3, path, {"password": "newpass123", "confirm_password": "newpass123"})
check("reset ok", r.status_code == 302)
check("login with new password", login("tester@college.edu", "newpass123")[1].status_code == 302)
check("reset token one-time", c3.get(path).status_code == 302)

# ---- logout, delete
r = post(c2, "/logout")
check("logout", r.status_code == 302 and c2.get("/dashboard").status_code == 302)
c4, _ = login("tester@college.edu", "newpass123")
r = post(c4, f"/product/{pid}/delete")
check("owner delete", r.status_code == 302 and client().get(f"/product/{pid}").status_code == 404)
check("safe redirect (no open redirect)", "evil.com" not in (login("riya@college.edu", "Student@123")[1].headers.get("Location", "")) )
c5 = client()
r = post(c5, "/login", {"email": "riya@college.edu", "password": "Student@123", "next": "//evil.com"})
check("open redirect blocked", "evil.com" not in r.headers["Location"])

print("\nFAILED:", fails if fails else "none")
sys.exit(1 if fails else 0)
