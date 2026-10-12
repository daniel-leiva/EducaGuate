from flask import Blueprint, render_template, request, abort
from app.services import student_service, career_service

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

    return render_template(
        "students/detail.html",
        student=student,
        matriculas=matriculas,
        summary=academic_summary
    )
