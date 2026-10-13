import re
from flask import render_template, request, jsonify, current_app, flash
from flask_wtf.csrf import CSRFError
from sqlalchemy.exc import IntegrityError, DBAPIError

# Mapeo de restricciones UNIQUE conocidas a mensajes comprensibles
UNIQUE_CONSTRAINT_MESSAGES = {
    "UQ_ESTUDIANTE_CARNE": "El número de carné ya se encuentra asignado a otro estudiante.",
    "UQ_ESTUDIANTE_DPI": "El DPI ingresado ya se encuentra registrado en el sistema.",
    "UQ_ESTUDIANTE_CORREO": "El correo institucional ya pertenece a otro estudiante.",
    "UQ_CARRERA_CODIGO": "El código de carrera ya existe en el catálogo institucional.",
    "UQ_PAGO_REFERENCIA": "La referencia del comprobante de pago ya fue registrada anteriormente.",
    "UQ_CUOTA_EST_PERIODO": "Ya existe una cuota programada para este estudiante en el período indicado.",
    "UQ_SECCION_PERIODO_CODIGO": "Ya existe una sección con este código en el período académico.",
    "UQ_PENSUM_PROG_VERSION": "Ya existe esa versión de pensum para la carrera seleccionada.",
    "UQ_DOCENTE_CODIGO": "El código de docente ya se encuentra registrado.",
    "UQ_DOCENTE_CORREO": "El correo del docente ya se encuentra registrado.",
    "UQ_AULA_CODIGO": "El código del aula ya se encuentra registrado.",
    "UQ_CURSO_CODIGO": "El código del curso ya existe en el catálogo.",
    "UQ_PERIODO_ANIO_CICLO": "El período académico (año y ciclo) ya se encuentra registrado.",
}

# Mapeo de restricciones CHECK conocidas a mensajes comprensibles
CHECK_CONSTRAINT_MESSAGES = {
    "CK_ESTUDIANTE_DPI": "El DPI debe contener exactamente 13 dígitos numéricos.",
    "CK_CARRERA_TIPO": "El tipo de programa debe ser CARRERA_TECNICA, DIPLOMADO o CURSO_LIBRE.",
    "CK_CARRERA_ESTADO": "El estado del programa académico debe ser ACTIVO o INACTIVO.",
    "CK_EP_ESTADO": "El estado de matrícula debe ser ACTIVO, FINALIZADO, CAMBIO_PENSUM o RETIRADO.",
    "CK_CUOTA_PERIODO": "El período de cobro debe tener el formato YYYY-MM (ej. 2026-02).",
    "CK_CUOTA_MONTO": "El monto de la cuota debe ser un valor mayor a cero.",
    "CK_PAGO_MONTO": "El monto del pago debe ser mayor a cero.",
    "CK_PAGO_MEDIO": "El medio de pago seleccionado no es válido.",
    "CK_HORARIO_ORDEN": "La hora de inicio debe ser anterior a la hora de fin.",
    "CK_HORARIO_INICIO_FMT": "El formato de hora de inicio debe ser HH24:MI (ej. 07:00).",
    "CK_HORARIO_FIN_FMT": "El formato de hora de fin debe ser HH24:MI (ej. 08:30).",
    "CK_CURSO_CREDITOS": "La cantidad de créditos del curso debe ser mayor a cero.",
    "CK_SECCION_CUPO": "El cupo máximo debe ser mayor a cero y el disponible no puede excederlo.",
}

# Mapeo de restricciones FOREIGN KEY conocidas a mensajes comprensibles (ORA-02292)
FK_CONSTRAINT_MESSAGES = {
    "FK_ESTUDIANTE_PENSUM_ESTUDIANTE": "No se puede eliminar el estudiante porque posee matrículas académicas registradas.",
    "FK_EQUIV_ESTUDIANTE": "No se puede eliminar el estudiante porque posee cursos reconocidos por equivalencia.",
    "FK_INTENTO_ESTUDIANTE": "No se puede eliminar el estudiante porque posee intentos de asignación registrados.",
    "FK_ASIGNACION_ESTUDIANTE": "No se puede eliminar el estudiante porque posee asignaciones académicas vinculadas.",
    "FK_CUOTA_ESTUDIANTE": "No se puede eliminar el estudiante porque posee cuotas o movimientos financieros vinculados.",
    "FK_CERTIFICACION_ESTUDIANTE": "No se puede eliminar el estudiante porque posee certificaciones oficiales emitidas.",
    "FK_PENSUM_PROGRAMA": "No se puede eliminar la carrera porque posee versiones de pensum asociadas.",
    "FK_ESTUDIANTE_PENSUM_PENSUM": "No se puede eliminar el pensum porque posee estudiantes adscritos.",
    "FK_PENSUM_CURSO_PENSUM": "No se puede eliminar el pensum porque posee cursos en su malla curricular.",
}

# Mapeo de errores de negocio ORA-20xxx generados por triggers PL/SQL oficiales
TRIGGER_BUSINESS_MESSAGES = {
    "20001": "La asignación debe corresponder a un intento ACEPTADO del mismo estudiante y sección.",
    "20002": "El intento de asignación indicado no existe.",
    "20003": "La actividad y la asignación deben pertenecer a la misma sección.",
    "20004": "La nota obtenida no puede superar la ponderación máxima de la actividad.",
    "20005": "La sesión de clase y la asignación deben pertenecer a la misma sección.",
    "20006": "La asignación debe pertenecer a la misma sección del acta.",
    "20007": "Operación bloqueada: No se pueden modificar notas después del cierre definitivo del acta.",
    "20008": "Operación bloqueada: No se puede modificar el detalle de un acta cerrada.",
    "20009": "El acta debe crearse en estado ABIERTA.",
    "20010": "Operación bloqueada: Un acta cerrada no puede eliminarse.",
    "20011": "Operación bloqueada: Un acta cerrada es definitiva y no puede modificarse.",
    "20012": "No se puede cerrar el acta: las ponderaciones de actividades deben sumar exactamente 100 puntos.",
    "20013": "No se puede cerrar el acta: debe existir un detalle por cada asignación no anulada.",
    "20014": "La suma de ponderaciones de actividades de una sección no puede superar 100 puntos.",
}


def register_error_handlers(app):
    """
    Registra manejadores de error centralizados respetando la jerarquía de excepciones:
    1. CSRFError (Seguridad en formularios) -> HTTP 400
    2. IntegrityError (Restricciones UNIQUE, CHECK, FK) -> HTTP 409
    3. DBAPIError (Triggers ORA-20xxx y fallos de conexión Oracle) -> HTTP 422 / 503 / 500
    4. HTTP 400, 404, 500 y excepciones generales
    """

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        """Maneja tokens CSRF ausentes, inválidos o expirados de forma segura."""
        current_app.logger.warning("Fallo de validacion CSRF: %s", error.description)
        mensaje = "Token CSRF inválido o ausente. La sesión del formulario puede haber expirado."

        if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
            return jsonify({"estado": "error", "codigo": 400, "mensaje": mensaje}), 400

        flash(mensaje, "danger")
        return render_template("errors/400.html", mensaje=mensaje), 400

    @app.errorhandler(IntegrityError)
    def handle_integrity_error(error):
        """Maneja violaciones de integridad referencial, UNIQUE, CHECK y FK."""
        current_app.logger.warning("Violacion de integridad en base de datos: %s", error)
        error_text = str(error.orig).upper() if hasattr(error, "orig") and error.orig else str(error).upper()
        mensaje = "Se produjo un conflicto de integridad con las restricciones de la base de datos."

        # 1. Comprobar restricciones UNIQUE
        for constr, desc in UNIQUE_CONSTRAINT_MESSAGES.items():
            if constr in error_text:
                mensaje = desc
                break
        else:
            # 2. Comprobar restricciones CHECK
            for constr, desc in CHECK_CONSTRAINT_MESSAGES.items():
                if constr in error_text:
                    mensaje = desc
                    break
            else:
                # 3. Comprobar Foreign Keys específicas (ORA-02292)
                if "ORA-02292" in error_text:
                    mensaje = "No es posible eliminar o alterar este registro porque cuenta con operaciones o historial asociado en el sistema."
                    for fk_name, fk_desc in FK_CONSTRAINT_MESSAGES.items():
                        if fk_name in error_text:
                            mensaje = f"No es posible eliminar o alterar este registro. {fk_desc}"
                            break
                elif "ORA-02291" in error_text:
                    mensaje = "El registro padre referenciado no existe en el sistema."

        if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
            return jsonify({"estado": "error", "codigo": 409, "mensaje": mensaje}), 409

        flash(mensaje, "danger")
        return render_template("errors/500.html", mensaje=mensaje), 409

    @app.errorhandler(DBAPIError)
    def handle_dbapi_error(error):
        """Maneja errores de triggers Oracle ORA-20xxx y fallos de conexión."""
        current_app.logger.warning("Error de base de datos Oracle (DBAPI): %s", error)
        error_text = str(error.orig).upper() if hasattr(error, "orig") and error.orig else str(error).upper()

        # 1. Detectar errores de triggers oficiales ORA-20xxx
        ora_match = re.search(r"ORA-(20\d{3})", error_text)
        if ora_match:
            ora_code = ora_match.group(1)
            mensaje = TRIGGER_BUSINESS_MESSAGES.get(
                ora_code, f"Regla de negocio no satisfecha en Oracle (Código ORA-{ora_code})."
            )
            if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
                return jsonify({"estado": "error", "codigo": 422, "mensaje": mensaje}), 422
            flash(mensaje, "danger")
            return render_template("errors/500.html", mensaje=mensaje), 422

        # 2. Detectar fallos de conectividad con Oracle
        if any(code in error_text for code in ["ORA-12154", "ORA-12541", "ORA-01017", "DPY-4000", "DPY-6005", "CONNECTION REFUSED"]):
            mensaje = "El servicio de base de datos Oracle no se encuentra disponible temporalmente."
            if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
                return jsonify({"estado": "error", "codigo": 503, "mensaje": mensaje}), 503
            flash(mensaje, "danger")
            return render_template("errors/500.html", mensaje=mensaje), 503

        # 3. Error de base de datos no reconocido: no exponer SQL ni detalles internos
        mensaje_seguro = "Ocurrió un error inesperado al consultar la base de datos."
        if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
            return jsonify({"estado": "error", "codigo": 500, "mensaje": mensaje_seguro}), 500
        return render_template("errors/500.html", mensaje=mensaje_seguro), 500

    @app.errorhandler(400)
    def bad_request(error):
        if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
            return jsonify({"estado": "error", "codigo": 400, "mensaje": "Solicitud incorrecta"}), 400
        return render_template("errors/400.html"), 400

    @app.errorhandler(404)
    def not_found(error):
        if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
            return jsonify({"estado": "error", "codigo": 404, "mensaje": "Recurso no encontrado"}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        current_app.logger.exception("Error interno del servidor no controlado")
        if request.accept_mimetypes.accept_json and not request.accept_mimetypes.accept_html:
            return jsonify({"estado": "error", "codigo": 500, "mensaje": "Error interno del servidor"}), 500
        return render_template("errors/500.html", mensaje="Error interno del servidor"), 500
