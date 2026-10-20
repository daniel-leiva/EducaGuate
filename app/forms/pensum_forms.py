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
