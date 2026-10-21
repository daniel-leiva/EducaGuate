from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_wtf import FlaskForm

from app.forms import (
    PensumCreateForm,
    PensumCursoCreateForm,
    PensumCursoDeleteForm,
    PensumCursoEditForm,
    PensumDeleteForm,
    PensumEditForm,
    PrerrequisitoCreateForm,
    PrerrequisitoDeleteForm,
    PrerrequisitoEditForm,
)
from app.services import career_service
from app.services import course_service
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


def _load_course_choices(
    form: PensumCursoCreateForm, id_pensum: int, curriculum=None
) -> list:
    if curriculum is None:
        curriculum = pensum_service.list_pensum_courses(id_pensum)
    assigned_ids = {item.id_curso for item in curriculum}
    courses = []
    page = 1
    per_page = 100
    while True:
        data = course_service.list_courses(page=page, per_page=per_page)
        courses.extend(data["items"])
        if page >= data["total_pages"]:
            break
        page += 1
    available_courses = [
        course for course in courses if course.id_curso not in assigned_ids
    ]
    submitted_id = form.id_curso.data if request.method == "POST" else None
    if submitted_id and all(course.id_curso != submitted_id for course in available_courses):
        submitted_course = next(
            (course for course in courses if course.id_curso == submitted_id),
            None,
        )
        if submitted_course is not None:
            available_courses.append(submitted_course)
    form.id_curso.choices = [
        (0, "Seleccione un curso")
    ] + [
        (course.id_curso, f"{course.codigo} — {course.nombre}")
        for course in available_courses
    ]
    return available_courses


def _load_prerequisite_choices(form, curriculum) -> None:
    choices = [
        (item.id_curso, f"{item.curso.codigo} — {item.curso.nombre}")
        for item in curriculum
    ]
    placeholder = [(0, "Seleccione un curso")]
    form.id_curso_objetivo.choices = placeholder + choices
    form.id_curso_requerido.choices = placeholder + choices


def _load_prerequisite_edit_choices(form, curriculum) -> None:
    form.id_curso_requerido.choices = [(0, "Seleccione un curso")] + [
        (item.id_curso, f"{item.curso.codigo} — {item.curso.nombre}")
        for item in curriculum
    ]


def _blocked_course_ids(prerequisites) -> set[int]:
    return {
        course_id
        for relation in prerequisites
        for course_id in (
            relation.id_curso_objetivo,
            relation.id_curso_requerido,
        )
    }


@pensums_bp.get("/<int:id_pensum>/curriculum")
def pensum_curriculum_view(id_pensum: int):
    """Muestra la malla curricular de un Pensum."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)
    assign_form = PensumCursoCreateForm()
    curriculum = pensum_service.list_pensum_courses(id_pensum)
    available_courses = _load_course_choices(assign_form, id_pensum, curriculum)
    prerequisite_form = PrerrequisitoCreateForm()
    _load_prerequisite_choices(prerequisite_form, curriculum)
    prerequisites = pensum_service.list_prerequisites(id_pensum)
    return render_template(
        "pensums/curriculum.html",
        pensum=pensum,
        curriculum=curriculum,
        assign_form=assign_form,
        prerequisite_form=prerequisite_form,
        prerequisites=prerequisites,
        available_courses=available_courses,
        blocked_course_ids=_blocked_course_ids(prerequisites),
    )


@pensums_bp.route("/<int:id_pensum>/curriculum/add", methods=["GET", "POST"])
def add_pensum_course_view(id_pensum: int):
    """Asigna un curso existente a la malla curricular."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)
    form = PensumCursoCreateForm()
    curriculum = pensum_service.list_pensum_courses(id_pensum)
    available_courses = _load_course_choices(form, id_pensum, curriculum)

    if form.validate_on_submit():
        try:
            pensum_service.add_pensum_course(
                id_pensum,
                {
                    "id_curso": form.id_curso.data,
                    "nivel_ciclo_sugerido": form.nivel_ciclo_sugerido.data,
                    "obligatorio": form.obligatorio.data,
                },
            )
            flash("Curso asignado exitosamente a la malla curricular.", "success")
            return redirect(
                url_for("pensums.pensum_curriculum_view", id_pensum=id_pensum)
            )
        except ValueError as err:
            flash(str(err), "danger")

    curriculum = pensum_service.list_pensum_courses(id_pensum)
    available_courses = _load_course_choices(form, id_pensum, curriculum)
    prerequisite_form = PrerrequisitoCreateForm()
    _load_prerequisite_choices(prerequisite_form, curriculum)
    prerequisites = pensum_service.list_prerequisites(id_pensum)
    status_code = 422 if request.method == "POST" else 200
    return render_template(
        "pensums/curriculum.html",
        pensum=pensum,
        curriculum=curriculum,
        assign_form=form,
        prerequisite_form=prerequisite_form,
        prerequisites=prerequisites,
        available_courses=available_courses,
        blocked_course_ids=_blocked_course_ids(prerequisites),
    ), status_code


@pensums_bp.route(
    "/<int:id_pensum>/curriculum/prerequisites/add",
    methods=["GET", "POST"],
)
def add_prerequisite_view(id_pensum: int):
    """Agrega un prerrequisito entre dos cursos de la malla."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)
    curriculum = pensum_service.list_pensum_courses(id_pensum)
    form = PrerrequisitoCreateForm()
    _load_prerequisite_choices(form, curriculum)
    if form.validate_on_submit():
        try:
            pensum_service.add_prerequisite(
                id_pensum,
                {
                    "id_curso_objetivo": form.id_curso_objetivo.data,
                    "id_curso_requerido": form.id_curso_requerido.data,
                },
            )
            flash("Prerrequisito agregado exitosamente.", "success")
            return redirect(
                url_for("pensums.pensum_curriculum_view", id_pensum=id_pensum)
            )
        except ValueError as err:
            form.form_errors = [str(err)]
            flash(str(err), "danger")
    assign_form = PensumCursoCreateForm()
    available_courses = _load_course_choices(assign_form, id_pensum, curriculum)
    prerequisites = pensum_service.list_prerequisites(id_pensum)
    return render_template(
        "pensums/curriculum.html",
        pensum=pensum,
        curriculum=curriculum,
        assign_form=assign_form,
        prerequisite_form=form,
        prerequisites=prerequisites,
        available_courses=available_courses,
        blocked_course_ids=_blocked_course_ids(prerequisites),
    ), 422 if request.method == "POST" else 200


@pensums_bp.route(
    "/<int:id_pensum>/curriculum/prerequisites/<int:id_curso_objetivo>/<int:id_curso_requerido>/edit",
    methods=["GET", "POST"],
)
def edit_prerequisite_view(
    id_pensum: int, id_curso_objetivo: int, id_curso_requerido: int
):
    """Edita el curso requerido de una relación existente."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)
    relations = pensum_service.list_prerequisites(id_pensum)
    relation = next(
        (
            item
            for item in relations
            if item.id_curso_objetivo == id_curso_objetivo
            and item.id_curso_requerido == id_curso_requerido
        ),
        None,
    )
    if relation is None:
        abort(404)
    curriculum = pensum_service.list_pensum_courses(id_pensum)
    form = PrerrequisitoEditForm()
    _load_prerequisite_edit_choices(form, curriculum)
    if request.method == "GET":
        form.id_curso_requerido.data = id_curso_requerido
    if form.validate_on_submit():
        try:
            pensum_service.update_prerequisite(
                id_pensum,
                id_curso_objetivo,
                id_curso_requerido,
                {"id_curso_requerido": form.id_curso_requerido.data},
            )
            flash("Prerrequisito actualizado exitosamente.", "success")
            return redirect(
                url_for("pensums.pensum_curriculum_view", id_pensum=id_pensum)
            )
        except ValueError as err:
            flash(str(err), "danger")
    return render_template(
        "pensums/prerequisite_edit.html",
        pensum=pensum,
        relation=relation,
        form=form,
    ), 422 if request.method == "POST" else 200


@pensums_bp.post(
    "/<int:id_pensum>/curriculum/prerequisites/<int:id_curso_objetivo>/<int:id_curso_requerido>/delete"
)
def delete_prerequisite_view(
    id_pensum: int, id_curso_objetivo: int, id_curso_requerido: int
):
    """Elimina una relación de prerrequisito con confirmación explícita."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)
    form = PrerrequisitoDeleteForm()
    if not form.validate_on_submit():
        flash(
            form.confirmar_eliminacion.errors[0]
            if form.confirmar_eliminacion.errors
            else "Debe confirmar la eliminación del prerrequisito.",
            "danger",
        )
        return redirect(
            url_for("pensums.pensum_curriculum_view", id_pensum=id_pensum)
        )
    try:
        pensum_service.delete_prerequisite(
            id_pensum, id_curso_objetivo, id_curso_requerido
        )
        flash("Prerrequisito eliminado exitosamente.", "success")
    except ValueError as err:
        flash(str(err), "danger")
    return redirect(url_for("pensums.pensum_curriculum_view", id_pensum=id_pensum))


@pensums_bp.route(
    "/<int:id_pensum>/curriculum/<int:id_curso>/edit",
    methods=["GET", "POST"],
)
def edit_pensum_course_view(id_pensum: int, id_curso: int):
    """Edita el ciclo y obligatoriedad de un curso asignado."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)
    assignments = pensum_service.list_pensum_courses(id_pensum)
    assignment = next(
        (item for item in assignments if item.id_curso == id_curso), None
    )
    if assignment is None:
        abort(404)
    form = PensumCursoEditForm()
    if request.method == "GET":
        form.nivel_ciclo_sugerido.data = assignment.nivel_ciclo_sugerido
        form.obligatorio.data = assignment.obligatorio

    if form.validate_on_submit():
        try:
            pensum_service.update_pensum_course(
                id_pensum,
                id_curso,
                {
                    "nivel_ciclo_sugerido": form.nivel_ciclo_sugerido.data,
                    "obligatorio": form.obligatorio.data,
                },
            )
            flash("Asignación curricular actualizada exitosamente.", "success")
            return redirect(
                url_for("pensums.pensum_curriculum_view", id_pensum=id_pensum)
            )
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template(
        "pensums/curriculum_edit.html",
        pensum=pensum,
        assignment=assignment,
        form=form,
    ), status_code


@pensums_bp.post("/<int:id_pensum>/curriculum/<int:id_curso>/remove")
def remove_pensum_course_view(id_pensum: int, id_curso: int):
    """Retira un curso de la malla con confirmación y protección CSRF."""
    pensum = pensum_service.get_pensum_by_id(id_pensum)
    if pensum is None:
        abort(404)
    form = PensumCursoDeleteForm()
    if not form.validate_on_submit():
        flash(
            form.confirmar_retiro.errors[0]
            if form.confirmar_retiro.errors
            else "Debe confirmar el retiro del curso.",
            "danger",
        )
        return redirect(
            url_for("pensums.pensum_curriculum_view", id_pensum=id_pensum)
        )
    try:
        pensum_service.delete_pensum_course(id_pensum, id_curso)
        flash("Curso retirado exitosamente de la malla curricular.", "success")
    except ValueError as err:
        flash(str(err), "danger")
    return redirect(url_for("pensums.pensum_curriculum_view", id_pensum=id_pensum))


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
