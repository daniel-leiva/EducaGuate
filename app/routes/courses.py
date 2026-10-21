from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.forms import CourseCreateForm, CourseDeleteForm, CourseEditForm
from app.services import course_service


courses_bp = Blueprint("courses", __name__)


@courses_bp.get("")
@courses_bp.get("/")
def list_courses_view():
    """Lista cursos con búsqueda por código o nombre y paginación."""
    try:
        page = max(1, int(request.args.get("page", 1)))
    except (ValueError, TypeError):
        page = 1

    per_page = 10
    search_raw = request.args.get("search", "")
    search = search_raw.strip() if search_raw else None

    data = course_service.list_courses(
        page=page,
        per_page=per_page,
        search=search,
    )

    current_filters = {}
    if search:
        current_filters["search"] = search

    return render_template(
        "courses/index.html",
        courses=data["items"],
        total=data["total"],
        page=data["page"],
        per_page=data["per_page"],
        total_pages=data["total_pages"],
        search=search or "",
        current_filters=current_filters,
    )


@courses_bp.get("/<int:id_curso>")
def course_detail_view(id_curso: int):
    """Muestra el detalle del curso, sus dependencias y su elegibilidad de eliminación."""
    course = course_service.get_course_by_id(id_curso)
    if course is None:
        abort(404)

    dependencies = course_service.get_course_dependencies(id_curso)
    can_delete, delete_reason = course_service.check_course_deletability(id_curso)

    return render_template(
        "courses/detail.html",
        course=course,
        dependencies=dependencies,
        can_delete=can_delete,
        delete_reason=delete_reason,
    )


@courses_bp.route("/nuevo", methods=["GET", "POST"])
def create_course_view():
    """Muestra y procesa el formulario de creación de un curso."""
    form = CourseCreateForm()

    if form.validate_on_submit():
        try:
            course_id = course_service.create_course({
                "codigo": form.codigo.data,
                "nombre": form.nombre.data,
                "creditos": form.creditos.data,
                "horas_teoricas": form.horas_teoricas.data,
                "horas_practicas": form.horas_practicas.data,
            })
            flash(f"Curso '{form.codigo.data}' registrado exitosamente.", "success")
            return redirect(url_for("courses.course_detail_view", id_curso=course_id))
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template("courses/create.html", form=form), status_code


@courses_bp.route("/<int:id_curso>/editar", methods=["GET", "POST"])
def edit_course_view(id_curso: int):
    """Muestra y procesa la edición de un curso existente."""
    course = course_service.get_course_by_id(id_curso)
    if course is None:
        abort(404)

    form = CourseEditForm(id_curso=id_curso)

    if request.method == "GET":
        form.codigo.data = course.codigo
        form.nombre.data = course.nombre
        form.creditos.data = course.creditos
        form.horas_teoricas.data = course.horas_teoricas
        form.horas_practicas.data = course.horas_practicas

    if form.validate_on_submit():
        try:
            course_id = course_service.update_course(id_curso, {
                "codigo": form.codigo.data,
                "nombre": form.nombre.data,
                "creditos": form.creditos.data,
                "horas_teoricas": form.horas_teoricas.data,
                "horas_practicas": form.horas_practicas.data,
            })
            flash(f"Curso '{form.codigo.data}' actualizado exitosamente.", "success")
            return redirect(url_for("courses.course_detail_view", id_curso=course_id))
        except ValueError as err:
            flash(str(err), "danger")

    status_code = 422 if request.method == "POST" and form.errors else 200
    return render_template("courses/edit.html", form=form, course=course), status_code


@courses_bp.post("/<int:id_curso>/eliminar")
def delete_course_view(id_curso: int):
    """Elimina excepcionalmente un curso sin dependencias y con confirmación explícita."""
    course = course_service.get_course_by_id(id_curso)
    if course is None:
        abort(404)

    form = CourseDeleteForm()
    if not form.validate_on_submit():
        err_msg = (
            form.confirmar_eliminacion.errors[0]
            if form.confirmar_eliminacion.errors
            else "Debe confirmar la eliminación del curso."
        )
        flash(err_msg, "danger")
        dependencies = course_service.get_course_dependencies(id_curso)
        can_delete, delete_reason = course_service.check_course_deletability(id_curso)
        return render_template(
            "courses/detail.html",
            course=course,
            dependencies=dependencies,
            can_delete=can_delete,
            delete_reason=delete_reason,
        ), 422

    can_delete, delete_reason = course_service.check_course_deletability(id_curso)
    if not can_delete:
        flash(delete_reason or "El curso no puede eliminarse porque posee dependencias.", "danger")
        return redirect(url_for("courses.course_detail_view", id_curso=id_curso))

    try:
        course_service.delete_course_exceptional(id_curso)
        flash("Curso eliminado exitosamente del catálogo institucional.", "success")
        return redirect(url_for("courses.list_courses_view"))
    except ValueError as err:
        flash(str(err), "danger")
        return redirect(url_for("courses.course_detail_view", id_curso=id_curso))