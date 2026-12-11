"""Tiny database helper.

Works with MySQL (PyMySQL) by default, and with SQLite for quick local testing.
All SQL in the project is written with %s placeholders; for SQLite they are converted to ?.
"""
import os
import sqlite3
from flask import g, current_app


def _is_sqlite():
    return current_app.config["DB_BACKEND"] == "sqlite"


def get_db():
    if "db" not in g:
        cfg = current_app.config
        if _is_sqlite():
            conn = sqlite3.connect(cfg["SQLITE_PATH"], isolation_level=None)   # autocommit
            conn.row_factory = lambda cur, row: {d[0]: row[i] for i, d in enumerate(cur.description)}
            conn.execute("PRAGMA foreign_keys = ON")
        else:
            import pymysql
            conn = pymysql.connect(
                host=cfg["MYSQL_HOST"], port=cfg["MYSQL_PORT"], user=cfg["MYSQL_USER"],
                password=cfg["MYSQL_PASSWORD"], database=cfg["MYSQL_DB"], charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor, autocommit=True,
            )
        g.db = conn
    return g.db


def close_db(_exc=None):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def _prep(sql):
    return sql.replace("%s", "?") if _is_sqlite() else sql


def query(sql, args=(), one=False):
    """Run a SELECT. Returns a list of dicts, or one dict/None when one=True."""
    cur = get_db().cursor()
    cur.execute(_prep(sql), tuple(args))
    rows = cur.fetchone() if one else cur.fetchall()
    cur.close()
    return rows if one else list(rows)


def execute(sql, args=()):
    """Run INSERT / UPDATE / DELETE. Returns the new row id (for inserts)."""
    cur = get_db().cursor()
    cur.execute(_prep(sql), tuple(args))
    last_id = cur.lastrowid
    cur.close()
    return last_id


def scalar(sql, args=(), default=0):
    row = query(sql, args, one=True)
    if not row:
        return default
    value = next(iter(row.values()))
    return default if value is None else value


def run_script(path):
    """Execute a .sql file (used by manage.py init-db)."""
    with open(path, encoding="utf-8") as fh:
        script = fh.read()
    conn = get_db()
    if _is_sqlite():
        conn.executescript(script)
    else:
        cur = conn.cursor()
        for statement in script.split(";"):
            if statement.strip():
                cur.execute(statement)
        cur.close()


def init_app(app):
    app.teardown_appcontext(close_db)
    if app.config["DB_BACKEND"] == "sqlite":
        os.makedirs(os.path.dirname(app.config["SQLITE_PATH"]), exist_ok=True)
