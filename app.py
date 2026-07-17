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
            g.db = sqlite3.connect(app.config["DATABASE"], timeout=10)
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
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

            CREATE INDEX IF NOT EXISTS idx_scores_user_score
            ON scores (user_id, score DESC, created_at DESC);

            CREATE INDEX IF NOT EXISTS idx_scores_score
            ON scores (score DESC, lines DESC);
            """
        )
        # Gunicorn workers initialize together, so serialize schema migrations.
        database.execute("BEGIN IMMEDIATE")
        try:
            score_columns = {
                row["name"] for row in database.execute("PRAGMA table_info(scores)")
            }
            if "ghost_enabled" not in score_columns:
                database.execute(
                    "ALTER TABLE scores ADD COLUMN ghost_enabled INTEGER NOT NULL DEFAULT 0"
                )
            database.commit()
        except Exception:
            database.rollback()
            raise
        database.execute("PRAGMA journal_mode = WAL")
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

    def parse_score(data):
        """Return validated game statistics or None."""
        try:
            score = int(data["score"])
            lines = int(data["lines"])
            level = int(data["level"])
        except (KeyError, TypeError, ValueError):
            return None

        if not (
            0 <= score <= 10_000_000
            and 0 <= lines <= 10_000
            and 1 <= level <= 1_000
        ):
            return None
        ghost_enabled = data.get("ghost_enabled", False)
        if not isinstance(ghost_enabled, bool):
            return None
        return score, lines, level, int(ghost_enabled)

    def save_pending_score(database, user_id, pending_score):
        """Attach a guest game's result to a newly authenticated account."""
        validated = parse_score(pending_score or {})
        if validated is not None:
            database.execute(
                """INSERT INTO scores
                   (user_id, score, lines, level, ghost_enabled)
                   VALUES (?, ?, ?, ?, ?)""",
                (user_id, *validated),
            )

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
                    user_id = database.execute(
                        "SELECT id FROM users WHERE username = ?", (username,)
                    ).fetchone()["id"]
                    pending_score = session.get("pending_score")
                    save_pending_score(database, user_id, pending_score)
                    database.commit()
                    session.clear()
                    session["user_id"] = user_id
                    flash("Account created. You are now signed in.", "success")
                    return redirect(url_for("game"))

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
                pending_score = session.get("pending_score")
                database = get_db()
                save_pending_score(database, user["id"], pending_score)
                database.commit()
                session.clear()
                session["user_id"] = user["id"]
                return redirect(url_for("game"))

        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("index"))

    @app.route("/game")
    def game():
        if g.user is None and session.get("guest_game_claimed"):
            flash(
                "Your free game is finished. Sign in or create an account to keep playing.",
                "error",
            )
            return redirect(url_for("register"))
        return render_template("game.html")

    @app.post("/api/game/start")
    def start_game():
        """Claim the single game available to an anonymous browser session."""
        if g.user is not None:
            return jsonify(ok=True)
        if session.get("guest_game_claimed"):
            return jsonify(
                error="Sign in or create an account to keep playing.",
                auth_required=True,
            ), 401
        session["guest_game_claimed"] = True
        return jsonify(ok=True, guest=True)

    @app.post("/api/scores")
    def save_score():
        """Validate and store the score sent after a finished game."""
        data = request.get_json(silent=True) or {}
        validated = parse_score(data)
        if validated is None:
            return jsonify(error="The score is outside the allowed range."), 400
        score, lines, level, ghost_enabled = validated

        if g.user is None:
            if not session.get("guest_game_claimed"):
                return jsonify(error="Start a game first."), 403
            session["pending_score"] = {
                "score": score,
                "lines": lines,
                "level": level,
                "ghost_enabled": bool(ghost_enabled),
            }
            return jsonify(
                ok=True,
                auth_required=True,
                message="Sign in or create an account to keep playing.",
            ), 401

        database = get_db()
        database.execute(
            """INSERT INTO scores
               (user_id, score, lines, level, ghost_enabled)
               VALUES (?, ?, ?, ?, ?)""",
            (g.user["id"], score, lines, level, ghost_enabled),
        )
        database.commit()
        return jsonify(ok=True)

    @app.route("/leaderboard")
    def leaderboard():
        scores = get_db().execute(
            """
            WITH ranked_scores AS (
                SELECT users.username, scores.score, scores.lines, scores.level,
                       scores.ghost_enabled,
                       ROW_NUMBER() OVER (
                           PARTITION BY users.id
                           ORDER BY scores.score DESC, scores.lines DESC,
                                    scores.created_at DESC
                       ) AS position
                FROM scores JOIN users ON users.id = scores.user_id
            )
            SELECT username, score, lines, level, ghost_enabled
            FROM ranked_scores WHERE position = 1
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
            SELECT score, lines, level, ghost_enabled, created_at FROM scores
            WHERE user_id = ? ORDER BY score DESC, created_at DESC LIMIT 20
            """,
            (g.user["id"],),
        ).fetchall()
        return render_template("profile.html", scores=scores)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
