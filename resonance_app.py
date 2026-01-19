import os

from resonance_director import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("RESONANCE_PORT", "8061"))
    app.run(debug=True, use_reloader=False, port=port)
