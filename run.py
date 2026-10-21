from app import create_app

app = create_app()

if __name__ == "__main__":
    # Depuración desactivada por defecto, controlada exclusivamente por FLASK_DEBUG.
    # Se respeta el entorno: Config.DEBUG ya fuerza False en producción, por lo
    # que el depurador interactivo nunca queda accesible en despliegues remotos.
    app.run(debug=app.config["DEBUG"])
