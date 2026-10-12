from flask import Blueprint, render_template, request, abort
from app.services import career_service

careers_bp = Blueprint("careers", __name__)

VALID_PROGRAMA_TIPOS = ("CARRERA_TECNICA", "DIPLOMADO", "CURSO_LIBRE")
VALID_PROGRAMA_ESTADOS = ("ACTIVO", "INACTIVO")


@careers_bp.get("")
@careers_bp.get("/")
def list_careers_view():
    """
    Vista de listado de carreras y programas con paginación, búsqueda
    y filtros por tipo de programa y estado.
    """
    # 1. Paginación segura
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (ValueError, TypeError):
        page = 1

    per_page = 10

    # 2. Búsqueda textual
    search_raw = request.args.get("search", "")
    search = search_raw.strip() if search_raw else None

    # 3. Filtro por tipo de programa
    tipo_raw = request.args.get("tipo", "").strip().upper()
    tipo = tipo_raw if tipo_raw in VALID_PROGRAMA_TIPOS else None

    # 4. Filtro por estado
    estado_raw = request.args.get("estado", "").strip().upper()
    estado = estado_raw if estado_raw in VALID_PROGRAMA_ESTADOS else None

    # 5. Consulta al servicio
    data = career_service.list_careers(
        page=page,
        per_page=per_page,
        search=search,
        tipo=tipo,
        estado=estado,
        include_inactive=True
    )

    # 6. Diccionario de filtros activos para enlaces de paginación
    current_filters = {}
    if search:
        current_filters["search"] = search
    if tipo:
        current_filters["tipo"] = tipo
    if estado:
        current_filters["estado"] = estado

    return render_template(
        "careers/index.html",
        careers=data["items"],
        total=data["total"],
        page=data["page"],
        per_page=data["per_page"],
        total_pages=data["total_pages"],
        search=search or "",
        tipo=tipo or "",
        estado=estado or "",
        valid_tipos=VALID_PROGRAMA_TIPOS,
        valid_estados=VALID_PROGRAMA_ESTADOS,
        current_filters=current_filters
    )


@careers_bp.get("/<int:id_programa>")
def career_detail_view(id_programa: int):
    """
    Ficha de detalle de una carrera o programa con su catálogo completo
    de versiones de pensum (vigentes e históricas).
    """
    career = career_service.get_career_by_id(id_programa)
    if career is None:
        abort(404)

    pensums = career_service.get_career_curricula(id_programa, include_inactive=True)

    return render_template(
        "careers/detail.html",
        career=career,
        pensums=pensums
    )
