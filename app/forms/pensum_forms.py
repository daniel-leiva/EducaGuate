from flask_wtf import FlaskForm
from wtforms import BooleanField, IntegerField, SelectField, StringField
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange


class _PensumVersionYearFields:
    """Campos compartidos por los formularios de creación y edición."""

    version = StringField(
        "Versión",
        validators=[
            DataRequired(message="La versión del pensum es obligatoria."),
            Length(
                max=30,
                message="La versión del pensum no puede superar 30 caracteres.",
            ),
        ],
        filters=[lambda value: value.strip() if value else ""],
    )
    anio_vigencia = IntegerField(
        "Año de vigencia",
        validators=[
            InputRequired(message="El año de vigencia es obligatorio."),
            NumberRange(
                min=2000,
                max=2100,
                message="El año de vigencia debe estar entre 2000 y 2100.",
            ),
        ],
    )


class PensumCreateForm(_PensumVersionYearFields, FlaskForm):
    """Formulario para crear una versión de pensum."""

    id_programa = SelectField(
        "Carrera o programa académico",
        choices=[],
        coerce=int,
        validators=[
            DataRequired(
                message="Debe seleccionar una carrera o programa académico."
            )
        ],
    )


class PensumEditForm(_PensumVersionYearFields, FlaskForm):
    """Formulario para editar versión y año sin cambiar la carrera asociada."""


class PensumDeleteForm(FlaskForm):
    """Formulario con confirmación explícita para eliminar un pensum sin dependencias."""

    confirmar_eliminacion = BooleanField(
        "Confirmo la eliminación física de este pensum",
        validators=[
            DataRequired(
                message="Debe marcar la casilla de confirmación para autorizar la eliminación."
            )
        ],
    )


class PensumCursoCreateForm(FlaskForm):
    """Formulario para asignar un curso a una malla curricular."""

    id_curso = SelectField(
        "Curso",
        choices=[],
        coerce=int,
        validators=[DataRequired(message="Debe seleccionar un curso.")],
    )
    nivel_ciclo_sugerido = IntegerField(
        "Ciclo sugerido",
        validators=[
            InputRequired(message="El ciclo sugerido es obligatorio."),
            NumberRange(
                min=1,
                max=99,
                message="El ciclo sugerido debe estar entre 1 y 99.",
            ),
        ],
    )
    obligatorio = SelectField(
        "Obligatorio",
        choices=[("S", "Sí"), ("N", "No")],
        validators=[DataRequired(message="Debe indicar si el curso es obligatorio.")],
    )


class PensumCursoEditForm(FlaskForm):
    """Formulario para editar ciclo y obligatoriedad de una asignación."""

    nivel_ciclo_sugerido = IntegerField(
        "Ciclo sugerido",
        validators=[
            InputRequired(message="El ciclo sugerido es obligatorio."),
            NumberRange(
                min=1,
                max=99,
                message="El ciclo sugerido debe estar entre 1 y 99.",
            ),
        ],
    )
    obligatorio = SelectField(
        "Obligatorio",
        choices=[("S", "Sí"), ("N", "No")],
        validators=[DataRequired(message="Debe indicar si el curso es obligatorio.")],
    )


class PensumCursoDeleteForm(FlaskForm):
    """Confirmación explícita para retirar un curso de una malla."""

    confirmar_retiro = BooleanField(
        "Confirmo el retiro del curso de esta malla curricular",
        validators=[
            DataRequired(
                message="Debe marcar la casilla de confirmación para retirar el curso."
            )
        ],
    )


class PrerrequisitoCreateForm(FlaskForm):
    """Formulario para agregar un prerrequisito dentro de una malla."""

    id_curso_objetivo = SelectField(
        "Curso objetivo",
        choices=[],
        coerce=int,
        validators=[DataRequired(message="Debe seleccionar el curso objetivo.")],
    )
    id_curso_requerido = SelectField(
        "Curso requerido",
        choices=[],
        coerce=int,
        validators=[DataRequired(message="Debe seleccionar el curso requerido.")],
    )


class PrerrequisitoEditForm(FlaskForm):
    """Formulario para cambiar el curso requerido de una relación."""

    id_curso_requerido = SelectField(
        "Curso requerido",
        choices=[],
        coerce=int,
        validators=[DataRequired(message="Debe seleccionar el curso requerido.")],
    )


class PrerrequisitoDeleteForm(FlaskForm):
    """Confirmación explícita para eliminar una relación."""

    confirmar_eliminacion = BooleanField(
        "Confirmo la eliminación del prerrequisito",
        validators=[
            DataRequired(
                message="Debe marcar la casilla de confirmación para eliminar el prerrequisito."
            )
        ],
    )
