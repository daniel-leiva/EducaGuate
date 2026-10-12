import os
from app import create_app

app = create_app()

if __name__ == "__main__":
    # Depuración desactivada por defecto, controlada exclusivamente por FLASK_DEBUG
    debug_mode = os.getenv("FLASK_DEBUG", "0") in ("1", "true", "True")
    app.run(debug=debug_mode)
