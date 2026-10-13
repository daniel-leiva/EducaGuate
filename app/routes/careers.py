from flask import Blueprint, render_template, request, abort, redirect, url_for, flash
from app.services import career_service
from app.forms import CareerCreateForm, CareerEditForm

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


@careers_bp.route("/nueva", methods=["GET", "POST"])
def create_career_view():
    """
    Ruta para creación de una nueva carrera o programa académico.
    GET: Renderiza formulario vacío con opciones oficiales.
    POST: Valida y persiste con estado inicial 'ACTIVO' aplicando patrón PRG.
    """
    form = CareerCreateForm()

    if form.validate_on_submit():
        try:
            career_id = career_service.create_career({
                "codigo": form.codigo.data,
                "nombre": form.nombre.data,
                "tipo": form.tipo.data,
            })
            flash(
                f"Carrera '{form.codigo.data}' registrada exitosamente con estado ACTIVO.",
                "success"
            )
            return redirect(url_for("careers.career_detail_view", id_programa=career_id))
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template("careers/create.html", form=form), status_code


@careers_bp.route("/<int:id_programa>/editar", methods=["GET", "POST"])
def edit_career_view(id_programa: int):
    """
    Ruta para edición de una carrera existente (código, nombre y tipo).
    GET: Carga datos actuales en el formulario.
    POST: Valida unicidad y persiste cambios aplicando patrón PRG.
    """
    career = career_service.get_career_by_id(id_programa)
    if career is None:
        abort(404)

    form = CareerEditForm(id_programa=id_programa)

    if request.method == "GET":
        form.codigo.data = career.codigo
        form.nombre.data = career.nombre
        form.tipo.data = career.tipo

    if form.validate_on_submit():
        try:
            career_id = career_service.update_career(id_programa, {
                "codigo": form.codigo.data,
                "nombre": form.nombre.data,
                "tipo": form.tipo.data,
            })
            flash(f"Carrera '{form.codigo.data}' actualizada exitosamente.", "success")
            return redirect(url_for("careers.career_detail_view", id_programa=career_id))
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template("careers/edit.html", form=form, career=career), status_code
