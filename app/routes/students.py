from flask import Blueprint, render_template, request, abort, redirect, url_for, flash
from app.services import student_service, career_service
from app.forms import (
    StudentCreateForm,
    StudentEditForm,
    StudentEnrollmentWithdrawForm,
    StudentDeleteForm,
)

students_bp = Blueprint("students", __name__)

VALID_MATRICULA_ESTADOS = ("ACTIVO", "FINALIZADO", "CAMBIO_PENSUM", "RETIRADO")


@students_bp.get("")
@students_bp.get("/")
def list_students_view():
    """
    Vista de listado de estudiantes con paginación, búsqueda textual insensible
    a mayúsculas y filtros combinados por carrera y estado de matrícula.
    """
    # 1. Paginación segura
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (ValueError, TypeError):
        page = 1

    per_page = 10

    # 2. Búsqueda textual ordinaria
    search_raw = request.args.get("search", "")
    search = search_raw.strip() if search_raw else None

    # 3. Filtro por carrera/programa
    id_programa_raw = request.args.get("id_programa")
    id_programa = None
    if id_programa_raw and id_programa_raw.strip():
        try:
            id_programa = int(id_programa_raw.strip())
        except (ValueError, TypeError):
            id_programa = None

    # 4. Filtro por estado de matrícula (restringido al CHECK oficial de Oracle)
    estado_raw = request.args.get("estado_matricula", "").strip().upper()
    estado_matricula = estado_raw if estado_raw in VALID_MATRICULA_ESTADOS else None

    # 5. Consulta al servicio
    data = student_service.list_students(
        page=page,
        per_page=per_page,
        search=search,
        id_programa=id_programa,
        estado_matricula=estado_matricula
    )

    # 6. Catálogo de carreras para el selector de filtro
    carreras_catalog = career_service.list_careers(per_page=100)
    carreras = carreras_catalog.get("items", [])

    # 7. Diccionario de filtros activos para conservar en enlaces y paginación
    current_filters = {}
    if search:
        current_filters["search"] = search
    if id_programa is not None:
        current_filters["id_programa"] = id_programa
    if estado_matricula:
        current_filters["estado_matricula"] = estado_matricula

    return render_template(
        "students/index.html",
        students=data["items"],
        total=data["total"],
        page=data["page"],
        per_page=data["per_page"],
        total_pages=data["total_pages"],
        carreras=carreras,
        search=search or "",
        id_programa=id_programa,
        estado_matricula=estado_matricula or "",
        valid_estados=VALID_MATRICULA_ESTADOS,
        current_filters=current_filters
    )


@students_bp.get("/certificacion")
def student_certification_view():
    """
    Pantalla interactiva de consulta de Certificación de Estudios por Carné (Consulta SQL 1).
    GET sin parámetro 'carne': Despliega el formulario de búsqueda inicial.
    GET ?carne=...: Ejecuta la consulta SQL 1 parametrizada y proyecta resultados oficiales.
    Modo estrictamente de solo lectura.
    """
    carne_raw = request.args.get("carne")
    carne = carne_raw.strip().upper() if carne_raw and carne_raw.strip() else None

    result = None
    if carne:
        result = student_service.get_student_study_certification(carne)

    return render_template(
        "students/certification.html",
        carne=carne or "",
        result=result,
    )


@students_bp.get("/<int:id_estudiante>")
def student_detail_view(id_estudiante: int):
    """
    Ficha de detalle del estudiante organizada en cuatro secciones:
    1. Datos personales
    2. Historial de matrículas
    3. Expediente académico (actas cerradas y equivalencias)
    4. Situación financiera (solvencia)
    """
    student = student_service.get_student_by_id(id_estudiante)
    if student is None:
        abort(404)

    matriculas = student_service.get_student_enrollments(id_estudiante)
    academic_summary = student_service.get_student_academic_summary(id_estudiante)
    can_delete, delete_reasons = student_service.check_student_deletability(id_estudiante)

    withdraw_form = StudentEnrollmentWithdrawForm()
    delete_form = StudentDeleteForm()

    return render_template(
        "students/detail.html",
        student=student,
        matriculas=matriculas,
        summary=academic_summary,
        can_delete=can_delete,
        delete_reasons=delete_reasons,
        withdraw_form=withdraw_form,
        delete_form=delete_form,
    )


@students_bp.route("/nuevo", methods=["GET", "POST"])
def create_student_view():
    """
    Ruta para la creación de un nuevo estudiante y su matrícula inicial.
    GET: Renderiza formulario con catálogo de carreras y pensums vigentes.
    POST: Valida y persiste atómicamente aplicando patrón PRG.
    """
    form = StudentCreateForm()

    # Cargar carreras activas con pensums vigentes para los selectores
    carreras_activas = career_service.get_active_careers_with_valid_curricula()
    carreras_pensums_map = {}
    all_pensums = []

    for c in carreras_activas:
        vigentes = [p for p in c.pensums if p.estado == "VIGENTE"]
        carreras_pensums_map[str(c.id_programa)] = [
            {"id_pensum": p.id_pensum, "version": p.version, "anio": p.anio_vigencia}
            for p in vigentes
        ]
        for p in vigentes:
            all_pensums.append((p.id_pensum, f"{c.codigo} — Versión {p.version} ({p.anio_vigencia})"))

    form.id_programa.choices = [(c.id_programa, f"{c.codigo} — {c.nombre}") for c in carreras_activas]
    form.id_pensum.choices = all_pensums

    if form.validate_on_submit():
        try:
            student_id = student_service.create_student({
                "carne": form.carne.data,
                "dpi": form.dpi.data,
                "nombres": form.nombres.data,
                "apellidos": form.apellidos.data,
                "correo_institucional": form.correo_institucional.data,
                "telefono": form.telefono.data,
                "direccion": form.direccion.data,
                "id_programa": form.id_programa.data,
                "id_pensum": form.id_pensum.data,
            })
            flash(
                f"Estudiante '{form.carne.data}' registrado exitosamente con su matrícula inicial.",
                "success"
            )
            return redirect(url_for("students.student_detail_view", id_estudiante=student_id))
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template(
        "students/create.html",
        form=form,
        carreras_pensums_map=carreras_pensums_map
    ), status_code


@students_bp.route("/<int:id_estudiante>/editar", methods=["GET", "POST"])
def edit_student_view(id_estudiante: int):
    """
    Ruta para edición ordinaria y rectificación administrativa de un estudiante.
    GET: Carga datos actuales del estudiante.
    POST: Procesa cambios y valida confirmación de rectificación si cambió carné o DPI.
    """
    student = student_service.get_student_by_id(id_estudiante)
    if student is None:
        abort(404)

    form = StudentEditForm(
        id_estudiante=id_estudiante,
        original_carne=student.carne,
        original_dpi=student.dpi
    )

    if request.method == "GET":
        form.nombres.data = student.nombres
        form.apellidos.data = student.apellidos
        form.correo_institucional.data = student.correo_institucional
        form.telefono.data = student.telefono or ""
        form.direccion.data = student.direccion or ""
        form.carne.data = student.carne
        form.dpi.data = student.dpi
        form.confirmar_rectificacion.data = False

    if form.validate_on_submit():
        try:
            student_id = student_service.update_student(
                id_estudiante,
                {
                    "nombres": form.nombres.data,
                    "apellidos": form.apellidos.data,
                    "correo_institucional": form.correo_institucional.data,
                    "telefono": form.telefono.data,
                    "direccion": form.direccion.data,
                    "carne": form.carne.data,
                    "dpi": form.dpi.data,
                },
                allow_rectification=bool(form.confirmar_rectificacion.data)
            )
            flash(
                f"Expediente del estudiante '{form.carne.data}' actualizado exitosamente.",
                "success"
            )
            return redirect(url_for("students.student_detail_view", id_estudiante=student_id))
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template(
        "students/edit.html",
        form=form,
        student=student
    ), status_code


@students_bp.post("/<int:id_estudiante>/matriculas/<int:id_pensum>/retirar")
def withdraw_enrollment_view(id_estudiante: int, id_pensum: int):
    """
    Retira una matrícula activa de un estudiante. Protegido con CSRF.
    """
    student = student_service.get_student_by_id(id_estudiante)
    if student is None:
        abort(404)

    form = StudentEnrollmentWithdrawForm()
    if not form.validate_on_submit():
        flash("Solicitud inválida o token CSRF ausente.", "danger")
        return redirect(url_for("students.student_detail_view", id_estudiante=id_estudiante))

    try:
        student_service.withdraw_student_enrollment(id_estudiante, id_pensum)
        flash("Matrícula retirada exitosamente.", "success")
    except ValueError as err:
        flash(str(err), "danger")

    return redirect(url_for("students.student_detail_view", id_estudiante=id_estudiante))


@students_bp.post("/<int:id_estudiante>/eliminar")
def delete_student_view(id_estudiante: int):
    """
    Eliminación física excepcional de un estudiante creado por error.
    Protegido con CSRF y confirmación explícita.
    """
    student = student_service.get_student_by_id(id_estudiante)
    if student is None:
        abort(404)

    form = StudentDeleteForm()
    if not form.validate_on_submit():
        err_msg = (
            form.confirmar_eliminacion.errors[0]
            if form.confirmar_eliminacion.errors
            else "Debe marcar la confirmación para autorizar la eliminación excepcional."
        )
        flash(err_msg, "danger")
        summary = student_service.get_student_academic_summary(id_estudiante)
        can_delete, delete_reasons = student_service.check_student_deletability(id_estudiante)
        withdraw_form = StudentEnrollmentWithdrawForm()
        return render_template(
            "students/detail.html",
            student=student,
            summary=summary,
            can_delete=can_delete,
            delete_reasons=delete_reasons,
            withdraw_form=withdraw_form,
            delete_form=form,
        ), 422

    try:
        student_service.delete_student_exceptional(id_estudiante)
        flash("Estudiante eliminado exitosamente del catálogo institucional.", "success")
        return redirect(url_for("students.list_students_view"))
    except ValueError as err:
        flash(str(err), "danger")
        return redirect(url_for("students.student_detail_view", id_estudiante=id_estudiante))

