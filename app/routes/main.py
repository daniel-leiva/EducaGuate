from flask import Blueprint, jsonify, current_app, render_template, request
from app.database import verificar_conexion

main_bp = Blueprint('main', __name__)

@main_bp.get("/")
def inicio():
    # Si el cliente es un navegador web o solicita expresamente HTML, renderizar plantilla Jinja2 con Tailwind v4
    if "text/html" in request.headers.get("Accept", "") and request.args.get("format") != "json":
        return render_template("index.html")

    # Respuesta JSON para pruebas automatizadas y clientes de API
    return jsonify({
        "proyecto": "EducaGuate",
        "aplicacion": "Sistema Academico y Campus Virtual",
        "estado": "Flask funcionando"
    })

@main_bp.get("/health/db")
def health_db():
    try:
        tablas = verificar_conexion()
        return jsonify({
            "estado": "ok",
            "base_de_datos": "Oracle",
            "tablas": tablas
        })
    except Exception as e:
        current_app.logger.exception("Error de conexion a Oracle")
        return jsonify({
            "estado": "error",
            "mensaje": "No se pudo consultar Oracle"
        }), 503
