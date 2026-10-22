import logging

from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.forms import (
    AsignacionForm,
    AulaForm,
    DocenteForm,
    HorarioSeccionForm,
    SeccionDocenteForm,
    SeccionForm,
    ActividadForm,
    NotaForm,
    SesionClaseForm,
    AsistenciaForm,
    ActaCierreForm,
    ActaDetalleForm,
)
from app.services import acta_service, evaluation_service, operations_service, report_service
from app.services import course_service, career_service, risk_service


logger = logging.getLogger(__name__)


def _populate_section_form(form):
    cursos = course_service.list_courses(per_page=100)["items"]
    periodos = operations_service.list_periodos()
    form.id_curso.choices = [(c.id_curso, f"{c.codigo} - {c.nombre}") for c in cursos]
    form.id_periodo.choices = [
        (p.id_periodo, f"{p.anio} - {p.ciclo} ({p.estado})") for p in periodos
    ]

operations_bp = Blueprint("operations", __name__)


@operations_bp.get("/reportes/promedios")
@operations_bp.get("/reportes/consulta-2")
def top_students_report():
    career = request.args.get("carrera", "").strip()
    try:
        rows = report_service.top_students_by_career(career or None)
    except Exception:
        logger.exception(
            "Fallo al ejecutar la Consulta 2 (promedios por carrera); "
            "el filtro de carrera no se registra por privacidad."
        )
        flash("No fue posible consultar el reporte de promedios.", "danger")
        rows = []
    return render_template("operations/top_students.html", rows=rows, career=career)


@operations_bp.get("/reportes/ocupacion")
@operations_bp.get("/reportes/consulta-3")
def occupancy_report():
    try:
        rows = report_service.sections_over_90_percent()
    except Exception:
        logger.exception("Fallo al ejecutar la Consulta 3 (ocupación de secciones).")
        flash("No fue posible consultar el reporte de ocupación.", "danger")
        rows = []
    return render_template("operations/occupancy.html", rows=rows)


@operations_bp.get("/reportes/insolvencia")
@operations_bp.get("/reportes/consulta-7")
def high_average_insolvent_report():
    search = request.args.get("buscar", "").strip()
    try:
        rows = report_service.high_average_insolvent_students(search or None)
    except Exception:
        logger.exception(
            "Fallo al ejecutar la Consulta 7 (promedio alto con insolvencia); "
            "el término de búsqueda no se registra por privacidad."
        )
        flash("No fue posible consultar el reporte de solvencia.", "danger")
        rows = []
    return render_template(
        "operations/high_average_insolvent.html", rows=rows, search=search
    )


@operations_bp.get("/reportes/reprobados")
@operations_bp.get("/reportes/consulta-9")
def top_reprobados_report():
    try:
        rows = report_service.top_reproved_courses()
    except Exception:
        logger.exception("Fallo al ejecutar la Consulta 9 (cursos reprobados).")
        flash("No fue posible consultar el reporte de reprobaciones.", "danger")
        rows = []
    return render_template("operations/top_reprobados.html", rows=rows)


@operations_bp.get("/reportes/riesgo")
def risk_report():
    """Reporte de inasistencias y zona de riesgo de la primera mitad del ciclo."""
    id_periodo = request.args.get("id_periodo", type=int)
    id_carrera = request.args.get("id_carrera", type=int)
    id_seccion = request.args.get("id_seccion", type=int)
    solo_riesgo = request.args.get("solo_riesgo", "1") != "0"
    try:
        payload = risk_service.reporte_riesgo(
            id_periodo=id_periodo,
            id_carrera=id_carrera,
            id_seccion=id_seccion,
            solo_riesgo=solo_riesgo,
        )
    except Exception:
        logger.exception("Fallo al construir el reporte de zona de riesgo.")
        flash("No fue posible consultar el reporte de zona de riesgo.", "danger")
        payload = {
            "periodo": None,
            "punto_medio": None,
            "umbral": risk_service.UMBRAL_ZONA_RIESGO,
            "filas": [],
            "mensaje": "",
            "solo_riesgo": solo_riesgo,
        }
    periodos = operations_service.list_periodos()
    carreras = career_service.list_careers(per_page=100)["items"]
    secciones = operations_service.list_secciones()
    return render_template(
        "operations/risk.html",
        periodos=periodos,
        carreras=carreras,
        secciones=secciones,
        id_periodo=id_periodo,
        id_carrera=id_carrera,
        id_seccion=id_seccion,
        **payload,
    )


@operations_bp.route("/docentes/nuevo", methods=["GET", "POST"])
def create_docente():
    form = DocenteForm()
    if form.validate_on_submit():
        try:
            docente_id = operations_service.create_docente({
                "codigo": form.codigo.data,
                "nombres": form.nombres.data,
                "apellidos": form.apellidos.data,
                "correo": form.correo.data,
            })
            flash("Docente registrado correctamente.", "success")
            return redirect(url_for("operations.docentes"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Registrar docente")


@operations_bp.get("/docentes")
def docentes():
    return render_template(
        "operations/docentes.html",
        docentes=operations_service.list_docentes(),
    )


@operations_bp.route("/docentes/<int:id_docente>/editar", methods=["GET", "POST"])
def edit_docente(id_docente: int):
    docente = next(
        (item for item in operations_service.list_docentes() if item.id_docente == id_docente),
        None,
    )
    if docente is None:
        return "Docente no encontrado", 404
    form = DocenteForm()
    if request.method == "GET":
        form.codigo.data = docente.codigo
        form.nombres.data = docente.nombres
        form.apellidos.data = docente.apellidos
        form.correo.data = docente.correo
    if form.validate_on_submit():
        try:
            operations_service.update_docente(id_docente, {
                "codigo": form.codigo.data, "nombres": form.nombres.data,
                "apellidos": form.apellidos.data, "correo": form.correo.data,
            })
            flash("Docente actualizado correctamente.", "success")
            return redirect(url_for("operations.docentes"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Editar docente")


@operations_bp.post("/docentes/<int:id_docente>/eliminar")
def delete_docente(id_docente: int):
    try:
        operations_service.delete_docente(id_docente)
        flash("Docente eliminado correctamente.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("operations.docentes"))


@operations_bp.route("/aulas/nueva", methods=["GET", "POST"])
def create_aula():
    form = AulaForm()
    if form.validate_on_submit():
        try:
            operations_service.create_aula({
                "codigo": form.codigo.data,
                "nombre": form.nombre.data,
                "tipo": form.tipo.data,
                "capacidad": form.capacidad.data,
            })
            flash("Aula registrada correctamente.", "success")
            return redirect(url_for("operations.aulas"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Registrar aula")


@operations_bp.get("/aulas")
def aulas():
    return render_template("operations/aulas.html", aulas=operations_service.list_aulas())


@operations_bp.route("/aulas/<int:id_aula>/editar", methods=["GET", "POST"])
def edit_aula(id_aula: int):
    aula = next(
        (item for item in operations_service.list_aulas() if item.id_aula == id_aula),
        None,
    )
    if aula is None:
        return "Aula no encontrada", 404
    form = AulaForm()
    if request.method == "GET":
        form.codigo.data = aula.codigo
        form.nombre.data = aula.nombre
        form.tipo.data = aula.tipo
        form.capacidad.data = aula.capacidad
    if form.validate_on_submit():
        try:
            operations_service.update_aula(id_aula, {
                "codigo": form.codigo.data, "nombre": form.nombre.data,
                "tipo": form.tipo.data, "capacidad": form.capacidad.data,
            })
            flash("Aula actualizada correctamente.", "success")
            return redirect(url_for("operations.aulas"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Editar aula")


@operations_bp.post("/aulas/<int:id_aula>/eliminar")
def delete_aula(id_aula: int):
    try:
        operations_service.delete_aula(id_aula)
        flash("Aula eliminada correctamente.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("operations.aulas"))


@operations_bp.route("/secciones/nueva", methods=["GET", "POST"])
def create_seccion():
    form = SeccionForm()
    _populate_section_form(form)
    if form.validate_on_submit():
        try:
            operations_service.create_seccion({
                "id_curso": form.id_curso.data,
                "id_periodo": form.id_periodo.data,
                "codigo": form.codigo.data,
                "modalidad": form.modalidad.data,
                "cupo_maximo": form.cupo_maximo.data,
                "enlace_virtual": form.enlace_virtual.data,
            })
            flash("Sección registrada correctamente.", "success")
            return redirect(url_for("operations.secciones"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Registrar sección")


@operations_bp.route("/secciones/<int:id_seccion>/editar", methods=["GET", "POST"])
def edit_seccion(id_seccion: int):
    seccion = operations_service.get_seccion(id_seccion)
    if seccion is None:
        return "Sección no encontrada", 404
    form = SeccionForm()
    _populate_section_form(form)
    if request.method == "GET":
        form.id_curso.data = seccion.id_curso
        form.id_periodo.data = seccion.id_periodo
        form.codigo.data = seccion.codigo
        form.modalidad.data = seccion.modalidad
        form.cupo_maximo.data = seccion.cupo_maximo
        form.enlace_virtual.data = seccion.enlace_virtual
    if form.validate_on_submit():
        try:
            operations_service.update_seccion(id_seccion, {
                "id_curso": form.id_curso.data,
                "id_periodo": form.id_periodo.data,
                "codigo": form.codigo.data,
                "modalidad": form.modalidad.data,
                "cupo_maximo": form.cupo_maximo.data,
                "enlace_virtual": form.enlace_virtual.data,
            })
            flash("Sección actualizada correctamente.", "success")
            return redirect(url_for("operations.section_detail", id_seccion=id_seccion))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Editar sección")


@operations_bp.get("/secciones/<int:id_seccion>")
def section_detail(id_seccion: int):
    seccion = operations_service.get_seccion(id_seccion)
    if seccion is None:
        return "Sección no encontrada", 404
    return render_template("operations/seccion_detail.html", seccion=seccion)


@operations_bp.post("/secciones/<int:id_seccion>/eliminar")
def delete_seccion(id_seccion: int):
    try:
        operations_service.delete_seccion(id_seccion)
        flash("Sección eliminada correctamente.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("operations.secciones"))


@operations_bp.get("/secciones")
def secciones():
    return render_template(
        "operations/secciones.html",
        secciones=operations_service.list_secciones(),
        docentes=operations_service.list_docentes(),
    )


@operations_bp.post("/secciones/<int:id_seccion>/docentes")
def assign_docente(id_seccion: int):
    form = SeccionDocenteForm()
    form.id_docente.choices = [
        (docente.id_docente, f"{docente.codigo} - {docente.nombres} {docente.apellidos}")
        for docente in operations_service.list_docentes()
    ]
    if form.validate_on_submit():
        try:
            operations_service.add_docente_to_seccion(
                id_seccion, form.id_docente.data, form.rol.data
            )
            flash("Docente asociado a la sección.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    else:
        flash("Los datos del docente no son válidos.", "danger")
    return redirect(url_for("operations.secciones"))


@operations_bp.post("/secciones/<int:id_seccion>/docentes/<int:id_docente>/editar")
def edit_section_docente(id_seccion: int, id_docente: int):
    form = SeccionDocenteForm()
    form.id_docente.choices = [(id_docente, str(id_docente))]
    form.id_docente.data = id_docente
    if form.validate_on_submit():
        try:
            operations_service.update_docente_in_seccion(
                id_seccion, id_docente, form.rol.data
            )
            flash("Rol docente actualizado correctamente.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    else:
        flash("El rol docente no es válido.", "danger")
    return redirect(url_for("operations.section_detail", id_seccion=id_seccion))


@operations_bp.post("/secciones/<int:id_seccion>/docentes/<int:id_docente>/eliminar")
def remove_section_docente(id_seccion: int, id_docente: int):
    try:
        operations_service.remove_docente_from_seccion(id_seccion, id_docente)
        flash("Docente retirado de la sección.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("operations.section_detail", id_seccion=id_seccion))


@operations_bp.route("/secciones/<int:id_seccion>/horarios/nuevo", methods=["GET", "POST"])
def create_horario(id_seccion: int):
    form = HorarioSeccionForm()
    form.id_aula.choices = [(0, "Sin aula")] + [
        (a.id_aula, f"{a.codigo} - {a.nombre}") for a in operations_service.list_aulas()
    ]
    if form.validate_on_submit():
        try:
            operations_service.add_horario(id_seccion, {
                "id_aula": form.id_aula.data,
                "dia_semana": form.dia_semana.data,
                "hora_inicio": form.hora_inicio.data,
                "hora_fin": form.hora_fin.data,
            })
            flash("Horario agregado correctamente.", "success")
            return redirect(url_for("operations.secciones"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Agregar horario")


@operations_bp.route("/horarios/<int:id_horario>/editar", methods=["GET", "POST"])
def edit_horario(id_horario: int):
    horario = operations_service.get_horario(id_horario)
    if horario is None:
        return "Horario no encontrado", 404
    form = HorarioSeccionForm()
    form.id_aula.choices = [(0, "Sin aula")] + [
        (a.id_aula, f"{a.codigo} - {a.nombre}") for a in operations_service.list_aulas()
    ]
    if request.method == "GET":
        form.id_aula.data = horario.id_aula or 0
        form.dia_semana.data = horario.dia_semana
        form.hora_inicio.data = horario.hora_inicio
        form.hora_fin.data = horario.hora_fin
    if form.validate_on_submit():
        try:
            operations_service.update_horario(id_horario, {
                "id_aula": form.id_aula.data,
                "dia_semana": form.dia_semana.data,
                "hora_inicio": form.hora_inicio.data,
                "hora_fin": form.hora_fin.data,
            })
            flash("Horario actualizado correctamente.", "success")
            return redirect(url_for("operations.section_detail", id_seccion=horario.id_seccion))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Editar horario")


@operations_bp.post("/horarios/<int:id_horario>/eliminar")
def delete_horario(id_horario: int):
    try:
        operations_service.delete_horario(id_horario)
        flash("Horario eliminado correctamente.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(request.referrer or url_for("operations.secciones"))


@operations_bp.get("/secciones/<int:id_seccion>/actividades")
def activities(id_seccion: int):
    return render_template(
        "operations/activities.html",
        id_seccion=id_seccion,
        activities=evaluation_service.list_activities(id_seccion),
    )


@operations_bp.route("/secciones/<int:id_seccion>/actividades/nueva", methods=["GET", "POST"])
def create_activity(id_seccion: int):
    form = ActividadForm()
    if form.validate_on_submit():
        try:
            evaluation_service.create_activity(id_seccion, {
                "tipo": form.tipo.data,
                "nombre": form.nombre.data,
                "ponderacion": form.ponderacion.data,
                "fecha_entrega": form.fecha_entrega.data,
            })
            flash("Actividad registrada correctamente.", "success")
            return redirect(url_for("operations.activities", id_seccion=id_seccion))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Nueva actividad")


@operations_bp.route("/actividades/<int:id_actividad>/editar", methods=["GET", "POST"])
def edit_activity(id_actividad: int):
    activity = evaluation_service.get_activity(id_actividad)
    if activity is None:
        return "Actividad no encontrada", 404
    form = ActividadForm()
    if request.method == "GET":
        form.tipo.data = activity.tipo
        form.nombre.data = activity.nombre
        form.ponderacion.data = activity.ponderacion
        form.fecha_entrega.data = activity.fecha_entrega.strftime("%Y-%m-%dT%H:%M")
    if form.validate_on_submit():
        try:
            evaluation_service.update_activity(id_actividad, {
                "tipo": form.tipo.data,
                "nombre": form.nombre.data,
                "ponderacion": form.ponderacion.data,
                "fecha_entrega": form.fecha_entrega.data,
            })
            flash("Actividad actualizada correctamente.", "success")
            return redirect(url_for("operations.activities", id_seccion=activity.id_seccion))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Editar actividad")


@operations_bp.post("/actividades/<int:id_actividad>/eliminar")
def delete_activity(id_actividad: int):
    activity = evaluation_service.get_activity(id_actividad)
    if activity is None:
        return "Actividad no encontrada", 404
    try:
        evaluation_service.delete_activity(id_actividad)
        flash("Actividad eliminada correctamente.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("operations.activities", id_seccion=activity.id_seccion))


@operations_bp.get("/secciones/<int:id_seccion>/notas")
def grades(id_seccion: int):
    return render_template(
        "operations/grades.html",
        id_seccion=id_seccion,
        rows=evaluation_service.section_grade_rows(id_seccion),
        summary=evaluation_service.grade_summary(id_seccion),
    )


@operations_bp.post("/asignaciones/<int:id_asignacion>/actividades/<int:id_actividad>/nota")
def save_grade(id_asignacion: int, id_actividad: int):
    form = NotaForm()
    if form.validate_on_submit():
        try:
            evaluation_service.save_grade(id_asignacion, id_actividad, form.nota_obtenida.data)
            flash("Nota registrada correctamente.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    else:
        flash("La nota no es válida.", "danger")
    return redirect(request.referrer or url_for("operations.secciones"))


@operations_bp.route("/secciones/<int:id_seccion>/sesiones/nueva", methods=["GET", "POST"])
def create_class_session(id_seccion: int):
    form = SesionClaseForm()
    if form.validate_on_submit():
        try:
            evaluation_service.create_class_session(id_seccion, {
                "fecha": form.fecha.data, "tema": form.tema.data,
            })
            flash("Sesión de clase registrada.", "success")
            return redirect(url_for("operations.section_detail", id_seccion=id_seccion))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/form.html", form=form, title="Nueva sesión de clase")


@operations_bp.get("/secciones/<int:id_seccion>/asistencia")
def attendance(id_seccion: int):
    return render_template(
        "operations/attendance.html",
        id_seccion=id_seccion,
        sessions=evaluation_service.list_class_sessions(id_seccion),
        summary=evaluation_service.attendance_summary(id_seccion),
        entries=evaluation_service.attendance_entries(id_seccion),
    )


@operations_bp.post("/asignaciones/<int:id_asignacion>/sesiones/<int:id_sesion>/asistencia")
def save_attendance(id_asignacion: int, id_sesion: int):
    form = AsistenciaForm()
    if form.validate_on_submit():
        try:
            evaluation_service.save_attendance(
                id_asignacion, id_sesion, form.estado.data
            )
            flash("Asistencia registrada correctamente.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    else:
        flash("El estado de asistencia no es válido.", "danger")
    return redirect(request.referrer or url_for("operations.secciones"))


@operations_bp.get("/secciones/<int:id_seccion>/acta")
def acta_view(id_seccion: int):
    try:
        payload = acta_service.consultar_acta(id_seccion)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("operations.secciones"))
    return render_template("operations/acta.html", **payload)


@operations_bp.post("/secciones/<int:id_seccion>/acta/crear")
def create_acta(id_seccion: int):
    try:
        acta_service.preparar_acta(id_seccion)
        flash("Acta creada en estado ABIERTA.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("operations.acta_view", id_seccion=id_seccion))


@operations_bp.post("/secciones/<int:id_seccion>/acta/detalle")
def save_acta_detail(id_seccion: int):
    form = ActaDetalleForm()
    if form.validate_on_submit():
        try:
            acta_service.guardar_detalle(
                form.id_asignacion.data,
                form.nota_final.data,
                form.porcentaje_asistencia.data,
            )
            flash("Detalle del acta registrado correctamente.", "success")
        except ValueError as exc:
            flash(str(exc), "danger")
    else:
        flash("Los datos del detalle no son válidos.", "danger")
    return redirect(url_for("operations.acta_view", id_seccion=id_seccion))


@operations_bp.route("/secciones/<int:id_seccion>/acta/cerrar", methods=["GET", "POST"])
def close_acta(id_seccion: int):
    form = ActaCierreForm()
    try:
        payload = acta_service.consultar_acta(id_seccion)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("operations.secciones"))
    if form.validate_on_submit():
        try:
            acta_service.cerrar_acta(id_seccion)
            flash("Acta cerrada definitivamente.", "success")
            return redirect(url_for("operations.acta_view", id_seccion=id_seccion))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template("operations/acta_cerrar.html", form=form, **payload)


@operations_bp.route("/asignaciones/nueva", methods=["GET", "POST"])
def create_assignment():
    form = AsignacionForm()
    if form.validate_on_submit():
        try:
            result = operations_service.assign_student(
                form.carne.data, form.codigo_seccion.data, form.anio.data, form.ciclo.data
            )
            if result == "EXITO":
                flash("Asignación procesada correctamente.", "success")
            else:
                flash(f"Asignación rechazada: {result}", "warning")
            return redirect(url_for("operations.create_assignment"))
        except Exception:
            flash("No fue posible procesar la asignación.", "danger")
    return render_template("operations/form.html", form=form, title="Asignar estudiante")
