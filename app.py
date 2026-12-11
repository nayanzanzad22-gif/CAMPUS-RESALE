"""CampusResale – application entry point.

Run with:   python app.py
"""
import os
from datetime import timedelta

from flask import Flask, render_template, request

import db
import utils
from config import Config


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.permanent_session_lifetime = timedelta(days=app.config["PERMANENT_SESSION_LIFETIME_DAYS"])
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    utils.init_app(app)

    from routes import admin, auth, dashboard, main, messages, products
    for module in (main, auth, products, dashboard, messages, admin):
        app.register_blueprint(module.bp)

    @app.errorhandler(400)
    def bad_request(err):
        return render_template("error.html", code=400, title="Something went wrong",
                               message=getattr(err, "description", "Bad request.")), 400

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("error.html", code=403, title="Access denied",
                               message="You do not have permission to view this page."), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("error.html", code=404, title="Page not found",
                               message="The page you are looking for does not exist or was removed."), 404

    @app.errorhandler(413)
    def too_large(_err):
        return render_template("error.html", code=413, title="Upload too large",
                               message="Your files are too large. Keep the total under 16 MB."), 413

    @app.errorhandler(500)
    def server_error(_err):
        return render_template("error.html", code=500, title="Server error",
                               message="Something broke on our side. Please try again in a moment."), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=app.config["DEBUG"], host="127.0.0.1", port=5000)
