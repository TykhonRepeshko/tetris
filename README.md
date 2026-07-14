# Tetris on Flask

Browser Tetris with registration, personal score history, and a leaderboard.

## Run on Windows

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000 in a browser. The SQLite database is created automatically in `instance/tetris.sqlite`.

## Tests

```powershell
python -m unittest -v
```

The Python server handles accounts and saved scores. The JavaScript file contains the game engine because it runs directly in the browser.

## Docker

Copy `.env.example` to `.env`, replace `SECRET_KEY`, and run:

```bash
docker compose up -d --build
```

The production compose file serves the app through Caddy at
`https://tetris.alltrack.app`. Application data and TLS certificates are kept
in named Docker volumes.
