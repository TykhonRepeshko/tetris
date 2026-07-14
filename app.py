import os
import sqlite3
from functools import wraps

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


def create_app(test_config=None):
    """Create and configure the Flask application."""
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-change-this-key"),
        DATABASE=os.path.join(app.instance_path, "tetris.sqlite"),
    )

    if test_config:
        app.config.update(test_config)

    # Flask does not create the instance folder automatically.
    os.makedirs(app.instance_path, exist_ok=True)

    def get_db():
        """Open one database connection per request."""
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(_error=None):
        """Close the database connection after the request is finished."""
        database = g.pop("db", None)
        if database is not None:
            database.close()

    def init_db():
        """Create tables when they do not exist yet."""
        database = get_db()
        database.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS scores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                score INTEGER NOT NULL,
                lines INTEGER NOT NULL,
                level INTEGER NOT NULL,
                created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id)
            );
            """
        )
        database.commit()

    with app.app_context():
        init_db()

    @app.before_request
    def load_logged_in_user():
        """Make the current user available as g.user in every view."""
        user_id = session.get("user_id")
        if user_id is None:
            g.user = None
        else:
            g.user = get_db().execute(
                "SELECT id, username, created_at FROM users WHERE id = ?", (user_id,)
            ).fetchone()

    def login_required(view):
        """Redirect anonymous visitors to the login page."""
        @wraps(view)
        def wrapped_view(**kwargs):
            if g.user is None:
                flash("Please sign in first.", "error")
                return redirect(url_for("login"))
            return view(**kwargs)

        return wrapped_view

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        """Lightweight container and reverse-proxy health check."""
        get_db().execute("SELECT 1").fetchone()
        return jsonify(status="ok")

    @app.route("/register", methods=("GET", "POST"))
    def register():
        if g.user is not None:
            return redirect(url_for("game"))

        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm", "")
            error = None

            if len(username) < 3 or len(username) > 24:
                error = "Username must be between 3 and 24 characters."
            elif not username.replace("_", "").isalnum():
                error = "Use only letters, numbers, and underscores in your username."
            elif len(password) < 6:
                error = "Password must be at least 6 characters long."
            elif password != confirm:
                error = "Passwords do not match."

            if error is None:
                try:
                    database = get_db()
                    database.execute(
                        "INSERT INTO users (username, password_hash) VALUES (?, ?)",
                        (username, generate_password_hash(password)),
                    )
                    database.commit()
                except sqlite3.IntegrityError:
                    error = "That username is already taken."
                else:
                    flash("Account created. You can now sign in.", "success")
                    return redirect(url_for("login"))

            flash(error, "error")

        return render_template("register.html")

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if g.user is not None:
            return redirect(url_for("game"))

        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = get_db().execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()

            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Incorrect username or password.", "error")
            else:
                # Clear old session data before starting a new login session.
                session.clear()
                session["user_id"] = user["id"]
                return redirect(url_for("game"))

        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.route("/game")
    @login_required
    def game():
        return render_template("game.html")

    @app.post("/api/scores")
    @login_required
    def save_score():
        """Validate and store the score sent after a finished game."""
        data = request.get_json(silent=True) or {}
        try:
            score = int(data["score"])
            lines = int(data["lines"])
            level = int(data["level"])
        except (KeyError, TypeError, ValueError):
            return jsonify(error="Invalid score data."), 400

        # These limits reject broken or obviously forged requests.
        if not (0 <= score <= 10_000_000 and 0 <= lines <= 10_000 and 1 <= level <= 1_000):
            return jsonify(error="The score is outside the allowed range."), 400

        database = get_db()
        database.execute(
            "INSERT INTO scores (user_id, score, lines, level) VALUES (?, ?, ?, ?)",
            (g.user["id"], score, lines, level),
        )
        database.commit()
        return jsonify(ok=True)

    @app.route("/leaderboard")
    def leaderboard():
        scores = get_db().execute(
            """
            SELECT users.username, MAX(scores.score) AS score,
                   MAX(scores.lines) AS lines, MAX(scores.level) AS level
            FROM scores JOIN users ON users.id = scores.user_id
            GROUP BY users.id, users.username
            ORDER BY score DESC, lines DESC
            LIMIT 20
            """
        ).fetchall()
        return render_template("leaderboard.html", scores=scores)

    @app.route("/profile")
    @login_required
    def profile():
        scores = get_db().execute(
            """
            SELECT score, lines, level, created_at FROM scores
            WHERE user_id = ? ORDER BY score DESC, created_at DESC LIMIT 20
            """,
            (g.user["id"],),
        ).fetchall()
        return render_template("profile.html", scores=scores)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
