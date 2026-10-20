from decimal import Decimal

from flask_wtf import FlaskForm
from wtforms import BooleanField, DecimalField, IntegerField, StringField
from wtforms.validators import (
    DataRequired,
    InputRequired,
    Length,
    NumberRange,
    ValidationError,
)

from app.services import course_service


def _validate_two_decimal_places(field, label: str) -> None:
    if field.data is not None and field.data.as_tuple().exponent < -2:
        raise ValidationError(f"{label} no puede tener más de dos decimales.")


class CourseCreateForm(FlaskForm):
    """Formulario para creación de cursos."""

    codigo = StringField(
        "Código",
        validators=[
            DataRequired(message="El código del curso es obligatorio."),
            Length(max=20, message="El código no puede superar 20 caracteres."),
        ],
        filters=[lambda value: value.strip().upper() if value else ""],
    )
    nombre = StringField(
        "Nombre",
        validators=[
            DataRequired(message="El nombre del curso es obligatorio."),
            Length(max=120, message="El nombre no puede superar 120 caracteres."),
        ],
        filters=[lambda value: value.strip() if value else ""],
    )
    creditos = IntegerField(
        "Créditos",
        validators=[
            InputRequired(message="La cantidad de créditos es obligatoria."),
            NumberRange(
                min=1,
                max=999,
                message="La cantidad de créditos debe estar entre 1 y 999.",
            ),
        ],
    )
    horas_teoricas = DecimalField(
        "Horas teóricas",
        places=None,
        validators=[
            InputRequired(message="Las horas teóricas son obligatorias."),
            NumberRange(
                min=Decimal("0"),
                max=Decimal("999.99"),
                message="Las horas teóricas deben estar entre 0 y 999.99.",
            ),
        ],
    )
    horas_practicas = DecimalField(
        "Horas prácticas",
        places=None,
        validators=[
            InputRequired(message="Las horas prácticas son obligatorias."),
            NumberRange(
                min=Decimal("0"),
                max=Decimal("999.99"),
                message="Las horas prácticas deben estar entre 0 y 999.99.",
            ),
        ],
    )

    def validate_codigo(self, field):
        if field.data and not course_service.is_course_code_available(field.data):
            raise ValidationError(
                f"El código del curso '{field.data}' ya existe en el catálogo institucional."
            )

    def validate_horas_teoricas(self, field):
        _validate_two_decimal_places(field, "Las horas teóricas")

    def validate_horas_practicas(self, field):
        _validate_two_decimal_places(field, "Las horas prácticas")

    def validate(self, extra_validators=None):
        valid = super().validate(extra_validators=extra_validators)
        if (
            self.horas_teoricas.data is not None
            and self.horas_practicas.data is not None
            and self.horas_teoricas.data + self.horas_practicas.data <= 0
        ):
            self.horas_practicas.errors.append(
                "La suma de las horas teóricas y prácticas debe ser mayor a cero."
            )
            valid = False
        return valid


class CourseEditForm(CourseCreateForm):
    """Formulario para edición de cursos."""

    def __init__(self, *args, id_curso: int | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.id_curso = id_curso

    def validate_codigo(self, field):
        if field.data and not course_service.is_course_code_available(
            field.data, exclude_id=self.id_curso
        ):
            raise ValidationError(
                f"El código del curso '{field.data}' ya está asignado a otro curso."
            )


class CourseDeleteForm(FlaskForm):
    """Formulario con confirmación explícita para eliminar un curso."""

    confirmar_eliminacion = BooleanField(
        "Confirmo la eliminación de este curso",
        validators=[
            DataRequired(
                message="Debe marcar la casilla de confirmación para autorizar la eliminación."
            )
        ],
    )