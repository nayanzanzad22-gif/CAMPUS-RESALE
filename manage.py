"""Command line helper.

    python manage.py init-db            create the database tables
    python manage.py seed               add categories, sample students and sample products
    python manage.py create-admin       create (or reset) an administrator account
    python manage.py init-db --reset    DROP everything and start fresh
"""
import argparse
import getpass
import os
import sys

from werkzeug.security import generate_password_hash

import db
from app import app

SCHEMA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database")

CATEGORIES = [
    ("Books", "📚"), ("Calculators", "🧮"), ("Lab Equipment", "🔬"), ("Project Materials", "🧰"),
    ("Electronics", "🎧"), ("Hostel Items", "🛏️"), ("Stationery", "✏️"), ("Other Items", "📦"),
]

# (full_name, email, college_id, department, year, phone)
STUDENTS = [
    ("Aarav Sharma", "aarav@college.edu", "CS21B001", "Computer Science", 3, "9876500001"),
    ("Riya Patel", "riya@college.edu", "EC21B014", "Electronics", 3, "9876500002"),
    ("Kabir Singh", "kabir@college.edu", "ME22B027", "Mechanical", 2, "9876500003"),
    ("Meera Nair", "meera@college.edu", "CE22B031", "Civil", 2, "9876500004"),
    ("Dev Malhotra", "dev@college.edu", "EE23B009", "Electrical", 1, "9876500005"),
]

# (seller index, category, title, description, price, condition, type, rent_period, location, featured)
PRODUCTS = [
    (0, "Books", "Engineering Mathematics Textbook", "B.S. Grewal, 44th edition. Clean pages, no tearing. Good for semester prep.", 280, "Good", "sell", None, "Central Library gate", 1),
    (1, "Calculators", "Casio fx-991EX Scientific Calculator", "Works perfectly, cover included. Allowed in all university exams.", 650, "Like New", "sell", None, "Main canteen", 1),
    (2, "Lab Equipment", "Basic Electronics Lab Kit", "Breadboard, resistors, capacitors, LEDs and jumper wires. Rent for your lab week.", 120, "Good", "rent", "week", "Electronics block entrance", 1),
    (3, "Electronics", "Wired Headphones", "Tested and working. 3.5mm jack, mic works.", 180, "Good", "sell", None, "Hostel B common room", 0),
    (4, "Hostel Items", "Study Table Lamp", "LED lamp with 3 brightness levels, USB powered.", 220, "Like New", "sell", None, "Hostel A lobby", 0),
    (2, "Lab Equipment", "Engineering Drawing Instruments Set", "Mini drafter, set squares, compass and protractor. Short term rental.", 40, "Used", "rent", "week", "Mechanical workshop", 0),
    (0, "Books", "Data Structures Handwritten Notes", "Neat handwritten notes covering the whole syllabus, with solved examples.", 100, "Good", "sell", None, "CS department corridor", 1),
    (3, "Electronics", "USB Desk Fan", "Small USB fan for a study desk. Two speeds.", 250, "Good", "sell", None, "Hostel C gate", 0),
    (1, "Project Materials", "Arduino Uno Starter Bundle", "Arduino Uno clone, sensors, servo and jumper wires. Great for mini-projects.", 900, "Like New", "sell", None, "Innovation lab", 1),
    (4, "Stationery", "Graph Paper Pads (5 pack)", "Unused graph paper pads, A4 size.", 150, "New", "sell", None, "Hostel A lobby", 0),
    (0, "Electronics", "Raspberry Pi 4 (4GB)", "Rent it for a week for your IoT project. Charger and SD card included.", 150, "Good", "rent", "week", "Library gate", 0),
    (2, "Hostel Items", "Electric Kettle 1.2L", "Works fine, handy for hostel rooms.", 350, "Used", "sell", None, "Hostel B common room", 0),
    (3, "Books", "Fluid Mechanics by R.K. Bansal", "Some highlighting inside. Cover slightly worn.", 220, "Used", "sell", None, "Civil department", 0),
    (4, "Other Items", "Folding Cycle Lock", "Heavy duty lock with two keys.", 200, "Good", "sell", None, "Cycle stand", 0),
    (1, "Lab Equipment", "Digital Multimeter", "Auto-ranging multimeter. Rent per day for lab sessions.", 30, "Good", "rent", "day", "Electronics block entrance", 0),
    (0, "Stationery", "Complete Lab Record Notebook Set", "Brand new set of 4 record books, wrong size bought.", 180, "New", "sell", None, "Main canteen", 0),
]


def create_tables(reset=False):
    cfg = app.config
    if cfg["DB_BACKEND"] == "mysql":
        import pymysql
        conn = pymysql.connect(host=cfg["MYSQL_HOST"], port=cfg["MYSQL_PORT"], user=cfg["MYSQL_USER"],
                               password=cfg["MYSQL_PASSWORD"], charset="utf8mb4", autocommit=True)
        cur = conn.cursor()
        if reset:
            cur.execute(f"DROP DATABASE IF EXISTS `{cfg['MYSQL_DB']}`")
        with open(os.path.join(SCHEMA_DIR, "schema.sql"), encoding="utf-8") as fh:
            script = fh.read().replace("campusresale", cfg["MYSQL_DB"])     # honour MYSQL_DB from .env
            statements = [s for s in script.split(";") if s.strip()]
        for statement in statements:
            cur.execute(statement)
        cur.close()
        conn.close()
    else:
        if reset and os.path.exists(cfg["SQLITE_PATH"]):
            os.remove(cfg["SQLITE_PATH"])
        with app.app_context():
            db.run_script(os.path.join(SCHEMA_DIR, "schema_sqlite.sql"))
    print("✔ Database tables are ready.")


def seed():
    with app.app_context():
        for name, icon in CATEGORIES:
            if not db.query("SELECT id FROM categories WHERE name = %s", (name,), one=True):
                db.execute("INSERT INTO categories (name, icon) VALUES (%s, %s)", (name, icon))
        cat = {c["name"]: c["id"] for c in db.query("SELECT * FROM categories")}

        ids = []
        pw = generate_password_hash("Student@123")
        for name, email, cid, dept, year, phone in STUDENTS:
            row = db.query("SELECT id FROM users WHERE email = %s", (email,), one=True)
            ids.append(row["id"] if row else db.execute(
                "INSERT INTO users (full_name, email, college_id, department, study_year, phone, password_hash, is_verified) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,1)", (name, email, cid, dept, year, phone, pw)))

        if db.scalar("SELECT COUNT(*) FROM products") == 0:
            for si, cname, title, desc, price, cond, ltype, period, loc, feat in PRODUCTS:
                db.execute(
                    """INSERT INTO products (seller_id, category_id, title, description, price, condition_type, listing_type,
                                             rent_period, contact_phone, pickup_location, status, is_featured, views)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'active',%s,%s)""",
                    (ids[si], cat[cname], title, desc, price, cond, ltype, period, STUDENTS[si][5], loc, feat, 5 + price % 37))
            # a few reviews / wishlist items so the demo looks alive
            for seller, reviewer, rating, text in [(0, 1, 5, "Smooth handover, book was exactly as described."),
                                                   (0, 2, 4, "Friendly and on time."),
                                                   (1, 0, 5, "Great calculator and fair price."),
                                                   (2, 3, 4, "Kit was complete. Quick response.")]:
                db.execute("INSERT INTO inquiries (product_id, buyer_id, seller_id, message, status) "
                           "SELECT MIN(id), %s, %s, 'Is this still available?', 'closed' FROM products WHERE seller_id = %s",
                           (ids[reviewer], ids[seller], ids[seller]))
                db.execute("INSERT INTO reviews (seller_id, reviewer_id, rating, comment) VALUES (%s,%s,%s,%s)",
                           (ids[seller], ids[reviewer], rating, text))
            first = db.query("SELECT id FROM products ORDER BY id LIMIT 3")
            for p in first:
                if p["id"]:
                    db.execute("INSERT INTO wishlist (user_id, product_id) VALUES (%s,%s)", (ids[4], p["id"]))

        if not db.query("SELECT id FROM users WHERE role = 'admin'", one=True):
            db.execute("INSERT INTO users (full_name, email, college_id, password_hash, role, is_verified) "
                       "VALUES ('Campus Admin', 'admin@college.edu', 'ADMIN001', %s, 'admin', 1)",
                       (generate_password_hash("Admin@12345"),))
            print("✔ Default admin created: admin@college.edu / Admin@12345  (CHANGE THIS PASSWORD!)")
    print("✔ Sample data added. Student demo logins: aarav@college.edu / Student@123")


def create_admin(args):
    email = (args.email or input("Admin email: ")).strip().lower()
    name = args.name or input("Full name: ").strip() or "Campus Admin"
    password = args.password or getpass.getpass("Password (min 8 chars, letters + numbers): ")
    from utils import password_error
    err = password_error(password)
    if err:
        sys.exit("✘ " + err)
    with app.app_context():
        existing = db.query("SELECT id FROM users WHERE email = %s", (email,), one=True)
        if existing:
            db.execute("UPDATE users SET role='admin', is_verified=1, is_active=1, password_hash=%s WHERE id=%s",
                       (generate_password_hash(password), existing["id"]))
            print(f"✔ {email} is now an administrator (password updated).")
        else:
            db.execute("INSERT INTO users (full_name, email, college_id, password_hash, role, is_verified) "
                       "VALUES (%s,%s,%s,%s,'admin',1)",
                       (name, email, "ADMIN-" + email.split("@")[0][:25], generate_password_hash(password)))
            print(f"✔ Administrator {email} created.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CampusResale management commands")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_init = sub.add_parser("init-db")
    p_init.add_argument("--reset", action="store_true", help="delete existing data first")
    sub.add_parser("seed")
    p_admin = sub.add_parser("create-admin")
    p_admin.add_argument("--email")
    p_admin.add_argument("--name")
    p_admin.add_argument("--password")
    args = parser.parse_args()
    if args.cmd == "init-db":
        create_tables(args.reset)
    elif args.cmd == "seed":
        seed()
    elif args.cmd == "create-admin":
        create_admin(args)
