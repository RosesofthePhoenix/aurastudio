import os

from aura_studio import create_app

app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("AURA_PORT", "8062"))
    app.run(debug=False, use_reloader=False, port=port)
