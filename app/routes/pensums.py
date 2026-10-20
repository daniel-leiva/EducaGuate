from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_wtf import FlaskForm

from app.forms import PensumCreateForm, PensumDeleteForm, PensumEditForm
from app.services import career_service
from app.services import pensum_service


pensums_bp = Blueprint("pensums", __name__)

VALID_PENSUM_ESTADOS = ("VIGENTE", "INACTIVO")


@pensums_bp.get("")
@pensums_bp.get("/")
def list_pensums_view():
    """Lista versiones de pensum con búsqueda, filtros y paginación."""
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (TypeError, ValueError):
        page = 1

    per_page = 10

    search_raw = request.args.get("search", "")
    search = search_raw.strip() if search_raw else None

    id_programa_raw = request.args.get("id_programa", "")
    try:
        id_programa = int(id_programa_raw) if id_programa_raw else None
        if id_programa is not None and id_programa <= 0:
            id_programa = None
    except (TypeError, ValueError):
        id_programa = None

    estado_raw = request.args.get("estado", "").strip().upper()
    estado = estado_raw if estado_raw in VALID_PENSUM_ESTADOS else None

    data = pensum_service.list_pensums(
        page=page,
        per_page=per_page,
        search=search,
        id_programa=id_programa,
        estado=estado,
    )

    current_filters = {}
    if search:
        current_filters["search"] = search
    if id_programa is not None:
        current_filters["id_programa"] = id_programa
    if estado:
        current_filters["estado"] = estado

    return render_template(
        "pensums/index.html",
        pensums=data["items"],
        total=data["total"],
        page=data["page"],
        per_page=data["per_page"],
        total_pages=data["total_pages"],
        search=search or "",
        id_programa=id_programa or "",
        estado=estado or "",
        valid_estados=VALID_PENSUM_ESTADOS,
        current_filters=current_filters,
    )


@pensums_bp.get("/<int:id_pensum>")
def pensum_detail_view(id_pensum: int):
    """Muestra el detalle de un pensum y su elegibilidad de eliminación."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)

    can_delete, delete_reason = pensum_service.check_pensum_deletability(id_pensum)

    return render_template(
        "pensums/detail.html",
        pensum=pensum,
        can_delete=can_delete,
        delete_reason=delete_reason,
        delete_form=PensumDeleteForm(),
    )


@pensums_bp.route("/<int:id_pensum>/edit", methods=["GET", "POST"])
def edit_pensum_view(id_pensum: int):
    """Muestra y procesa la edición de la versión y vigencia de un pensum."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)

    form = PensumEditForm()

    if request.method == "GET":
        form.version.data = pensum.version
        form.anio_vigencia.data = pensum.anio_vigencia

    if form.validate_on_submit():
        try:
            pensum_id = pensum_service.update_pensum(
                id_pensum,
                {
                    "version": form.version.data,
                    "anio_vigencia": form.anio_vigencia.data,
                },
            )
            flash(
                f"Pensum '{form.version.data}' actualizado exitosamente.",
                "success",
            )
            return redirect(
                url_for("pensums.pensum_detail_view", id_pensum=pensum_id)
            )
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template("pensums/edit.html", form=form, pensum=pensum), status_code


@pensums_bp.post("/<int:id_pensum>/activate")
def activate_pensum_view(id_pensum: int):
    """Activa un pensum existente mediante una solicitud POST protegida."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)

    form = FlaskForm()
    if not form.validate_on_submit():
        flash("Solicitud inválida o token CSRF ausente.", "danger")
        return redirect(url_for("pensums.pensum_detail_view", id_pensum=id_pensum))

    try:
        pensum_service.activate_pensum(id_pensum)
        flash("Pensum activado exitosamente.", "success")
    except ValueError as err:
        flash(str(err), "danger")

    return redirect(url_for("pensums.pensum_detail_view", id_pensum=id_pensum))


@pensums_bp.post("/<int:id_pensum>/deactivate")
def deactivate_pensum_view(id_pensum: int):
    """Desactiva un pensum existente mediante una solicitud POST protegida."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)

    form = FlaskForm()
    if not form.validate_on_submit():
        flash("Solicitud inválida o token CSRF ausente.", "danger")
        return redirect(url_for("pensums.pensum_detail_view", id_pensum=id_pensum))

    try:
        pensum_service.deactivate_pensum(id_pensum)
        flash("Pensum desactivado exitosamente.", "success")
    except ValueError as err:
        flash(str(err), "danger")

    return redirect(url_for("pensums.pensum_detail_view", id_pensum=id_pensum))


@pensums_bp.post("/<int:id_pensum>/delete")
def delete_pensum_view(id_pensum: int):
    """Elimina excepcionalmente un pensum sin dependencias y con confirmación."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)

    form = PensumDeleteForm()
    if not form.validate_on_submit():
        err_msg = (
            form.confirmar_eliminacion.errors[0]
            if form.confirmar_eliminacion.errors
            else "Debe confirmar la eliminación del pensum."
        )
        flash(err_msg, "danger")
        can_delete, delete_reason = pensum_service.check_pensum_deletability(
            id_pensum
        )
        return render_template(
            "pensums/detail.html",
            pensum=pensum,
            can_delete=can_delete,
            delete_reason=delete_reason,
            delete_form=form,
        ), 422

    can_delete, delete_reason = pensum_service.check_pensum_deletability(id_pensum)
    if not can_delete:
        flash(
            delete_reason
            or "El pensum no puede eliminarse porque posee dependencias.",
            "danger",
        )
        return redirect(url_for("pensums.pensum_detail_view", id_pensum=id_pensum))

    try:
        pensum_service.delete_pensum_exceptional(id_pensum)
        flash("Pensum eliminado exitosamente del catálogo institucional.", "success")
        return redirect(url_for("pensums.list_pensums_view"))
    except ValueError as err:
        flash(str(err), "danger")
        return redirect(url_for("pensums.pensum_detail_view", id_pensum=id_pensum))


@pensums_bp.route("/new", methods=["GET", "POST"])
def create_pensum_view():
    """Muestra y procesa el formulario de creación de un pensum."""
    form = PensumCreateForm()
    carreras = []
    page = 1
    per_page = 100

    while True:
        data = career_service.list_careers(
            page=page,
            per_page=per_page,
            include_inactive=False,
        )
        carreras.extend(data["items"])
        if page >= data["total_pages"]:
            break
        page += 1

    form.id_programa.choices = [
        (0, "Seleccione una carrera o programa académico"),
        *(
            (carrera.id_programa, f"{carrera.codigo} — {carrera.nombre}")
            for carrera in carreras
        ),
    ]
    if request.method == "GET":
        form.id_programa.data = 0

    if form.validate_on_submit():
        try:
            pensum_id = pensum_service.create_pensum(
                {
                    "id_programa": form.id_programa.data,
                    "version": form.version.data,
                    "anio_vigencia": form.anio_vigencia.data,
                }
            )
            flash(
                f"Pensum '{form.version.data}' registrado exitosamente.",
                "success",
            )
            return redirect(
                url_for("pensums.pensum_detail_view", id_pensum=pensum_id)
            )
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template("pensums/create.html", form=form), status_code
