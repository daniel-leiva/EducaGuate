from flask_wtf import FlaskForm
from wtforms import StringField, SelectField, BooleanField
from wtforms.validators import DataRequired, Length, AnyOf
from app.services import career_service

VALID_TIPOS_CHOICES = [
    ("CARRERA_TECNICA", "Carrera Técnica"),
    ("DIPLOMADO", "Diplomado"),
    ("CURSO_LIBRE", "Curso Libre"),
]


class CareerCreateForm(FlaskForm):
    """Formulario para creación de carreras y programas académicos."""

    codigo = StringField(
        "Código Oficial",
        validators=[
            DataRequired(message="El código de carrera es obligatorio."),
            Length(max=20, message="El código no puede superar 20 caracteres."),
        ],
        filters=[lambda x: x.strip().upper() if x else ""],
    )
    nombre = StringField(
        "Nombre de la Carrera / Programa",
        validators=[
            DataRequired(message="El nombre de la carrera es obligatorio."),
            Length(max=120, message="El nombre no puede superar 120 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    tipo = SelectField(
        "Tipo de Programa",
        choices=VALID_TIPOS_CHOICES,
        validators=[
            DataRequired(message="Debe seleccionar un tipo de programa."),
            AnyOf(
                [c[0] for c in VALID_TIPOS_CHOICES],
                message="El tipo de programa seleccionado no es válido.",
            ),
        ],
    )

    def validate_codigo(self, field):
        if field.data and not career_service.is_career_code_available(field.data):
            from wtforms.validators import ValidationError
            raise ValidationError(
                f"El código de carrera '{field.data}' ya existe en el catálogo institucional."
            )


class CareerEditForm(FlaskForm):
    """Formulario para edición de carreras y programas académicos."""

    def __init__(self, *args, id_programa: int | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.id_programa = id_programa

    codigo = StringField(
        "Código Oficial",
        validators=[
            DataRequired(message="El código de carrera es obligatorio."),
            Length(max=20, message="El código no puede superar 20 caracteres."),
        ],
        filters=[lambda x: x.strip().upper() if x else ""],
    )
    nombre = StringField(
        "Nombre de la Carrera / Programa",
        validators=[
            DataRequired(message="El nombre de la carrera es obligatorio."),
            Length(max=120, message="El nombre no puede superar 120 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    tipo = SelectField(
        "Tipo de Programa",
        choices=VALID_TIPOS_CHOICES,
        validators=[
            DataRequired(message="Debe seleccionar un tipo de programa."),
            AnyOf(
                [c[0] for c in VALID_TIPOS_CHOICES],
                message="El tipo de programa seleccionado no es válido.",
            ),
        ],
    )

    def validate_codigo(self, field):
        if field.data and not career_service.is_career_code_available(
            field.data, exclude_id=self.id_programa
        ):
            from wtforms.validators import ValidationError
            raise ValidationError(
                f"El código de carrera '{field.data}' ya pertenece a otra carrera registrada."
            )


class CareerStatusForm(FlaskForm):
    """Formulario protegido por CSRF para cambiar el estado de una carrera (inactivar/reactivar)."""
    pass


class CareerDeleteForm(FlaskForm):
    """Formulario con confirmación explícita para eliminación excepcional de una carrera sin pensums."""

    confirmar_eliminacion = BooleanField(
        "Confirmo la eliminación física de esta carrera",
        validators=[
            DataRequired(message="Debe marcar la casilla de confirmación para autorizar la eliminación.")
        ],
    )
