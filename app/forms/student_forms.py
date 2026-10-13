import re
from flask_wtf import FlaskForm
from wtforms import StringField, TextAreaField, SelectField, BooleanField
from wtforms.validators import DataRequired, Length, Optional, Email, Regexp, ValidationError
from app.services import student_service


class StudentCreateForm(FlaskForm):
    """Formulario para la creación de un nuevo estudiante y su matrícula inicial."""

    carne = StringField(
        "Número de Carné",
        validators=[
            DataRequired(message="El carné es obligatorio."),
            Length(max=20, message="El carné no puede superar 20 caracteres."),
        ],
        filters=[lambda x: x.strip().upper() if x else ""],
    )
    dpi = StringField(
        "Documento Personal de Identificación (DPI)",
        validators=[
            DataRequired(message="El DPI es obligatorio."),
            Regexp(r"^[0-9]{13}$", message="El DPI debe contener exactamente 13 dígitos numéricos."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    nombres = StringField(
        "Nombres",
        validators=[
            DataRequired(message="Los nombres son obligatorios."),
            Length(max=100, message="Los nombres no pueden superar 100 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    apellidos = StringField(
        "Apellidos",
        validators=[
            DataRequired(message="Los apellidos son obligatorios."),
            Length(max=100, message="Los apellidos no pueden superar 100 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    correo_institucional = StringField(
        "Correo Institucional",
        validators=[
            DataRequired(message="El correo es obligatorio."),
            Regexp(
                r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                message="Ingrese un correo electrónico válido.",
            ),
            Length(max=150, message="El correo no puede superar 150 caracteres."),
        ],
        filters=[lambda x: x.strip().lower() if x else ""],
    )
    telefono = StringField(
        "Teléfono de Contacto",
        validators=[
            Optional(),
            Length(max=25, message="El teléfono no puede superar 25 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    direccion = TextAreaField(
        "Dirección de Residencia",
        validators=[
            Optional(),
            Length(max=250, message="La dirección no puede superar 250 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    id_programa = SelectField(
        "Carrera o Programa Académico",
        coerce=int,
        choices=[],
        validators=[DataRequired(message="Debe seleccionar una carrera activa.")],
    )
    id_pensum = SelectField(
        "Pensum Curricular Inicial",
        coerce=int,
        choices=[],
        validators=[DataRequired(message="Debe seleccionar un pensum vigente.")],
    )

    def validate_carne(self, field):
        if field.data and not student_service.is_carne_available(field.data):
            raise ValidationError(f"El número de carné '{field.data}' ya se encuentra asignado a otro estudiante.")

    def validate_dpi(self, field):
        if field.data and not student_service.is_dpi_available(field.data):
            raise ValidationError(f"El DPI '{field.data}' ya se encuentra registrado en el sistema.")

    def validate_correo_institucional(self, field):
        if field.data and not student_service.is_email_available(field.data):
            raise ValidationError(f"El correo institucional '{field.data}' ya pertenece a otro estudiante.")

    def validate_id_pensum(self, field):
        if self.id_programa.data and field.data:
            valido, motivo = student_service.validate_career_and_pensum(
                self.id_programa.data, field.data
            )
            if not valido:
                raise ValidationError(motivo)


class StudentEditForm(FlaskForm):
    """Formulario para la edición ordinaria y rectificación administrativa de un estudiante."""

    def __init__(
        self,
        *args,
        id_estudiante: int | None = None,
        original_carne: str = "",
        original_dpi: str = "",
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self.id_estudiante = id_estudiante
        self.original_carne = (original_carne or "").strip().upper()
        self.original_dpi = (original_dpi or "").strip()

    # Campos Ordinarios
    nombres = StringField(
        "Nombres",
        validators=[
            DataRequired(message="Los nombres son obligatorios."),
            Length(max=100, message="Los nombres no pueden superar 100 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    apellidos = StringField(
        "Apellidos",
        validators=[
            DataRequired(message="Los apellidos son obligatorios."),
            Length(max=100, message="Los apellidos no pueden superar 100 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    correo_institucional = StringField(
        "Correo Institucional",
        validators=[
            DataRequired(message="El correo es obligatorio."),
            Regexp(
                r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                message="Ingrese un correo electrónico válido.",
            ),
            Length(max=150, message="El correo no puede superar 150 caracteres."),
        ],
        filters=[lambda x: x.strip().lower() if x else ""],
    )
    telefono = StringField(
        "Teléfono de Contacto",
        validators=[
            Optional(),
            Length(max=25, message="El teléfono no puede superar 25 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    direccion = TextAreaField(
        "Dirección de Residencia",
        validators=[
            Optional(),
            Length(max=250, message="La dirección no puede superar 250 caracteres."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )

    # Campos de Rectificación Administrativa
    carne = StringField(
        "Número de Carné (Rectificación)",
        validators=[
            DataRequired(message="El carné es obligatorio."),
            Length(max=20, message="El carné no puede superar 20 caracteres."),
        ],
        filters=[lambda x: x.strip().upper() if x else ""],
    )
    dpi = StringField(
        "DPI (Rectificación)",
        validators=[
            DataRequired(message="El DPI es obligatorio."),
            Regexp(r"^[0-9]{13}$", message="El DPI debe contener exactamente 13 dígitos numéricos."),
        ],
        filters=[lambda x: x.strip() if x else ""],
    )
    confirmar_rectificacion = BooleanField(
        "Confirmo que deseo rectificar el Carné y/o DPI y reconozco el impacto institucional"
    )

    def validate_correo_institucional(self, field):
        if field.data and not student_service.is_email_available(
            field.data, exclude_id=self.id_estudiante
        ):
            raise ValidationError(
                f"El correo institucional '{field.data}' ya pertenece a otro estudiante."
            )

    def validate_carne(self, field):
        if not field.data:
            return
        carne_actual = field.data.strip().upper()
        if carne_actual != self.original_carne:
            if not self.confirmar_rectificacion.data:
                raise ValidationError(
                    "Para rectificar el número de carné es obligatorio marcar la casilla de confirmación."
                )
            if not student_service.is_carne_available(
                carne_actual, exclude_id=self.id_estudiante
            ):
                raise ValidationError(
                    f"El número de carné '{carne_actual}' ya se encuentra asignado a otro estudiante."
                )

    def validate_dpi(self, field):
        if not field.data:
            return
        dpi_actual = field.data.strip()
        if dpi_actual != self.original_dpi:
            if not self.confirmar_rectificacion.data:
                raise ValidationError(
                    "Para rectificar el DPI es obligatorio marcar la casilla de confirmación."
                )
            if not student_service.is_dpi_available(
                dpi_actual, exclude_id=self.id_estudiante
            ):
                raise ValidationError(
                    f"El DPI '{dpi_actual}' ya se encuentra asignado a otro estudiante."
                )


class StudentEnrollmentWithdrawForm(FlaskForm):
    """Formulario protegido por CSRF para solicitar el retiro de una matrícula específica."""
    pass


class StudentDeleteForm(FlaskForm):
    """Formulario con confirmación explícita para la eliminación excepcional de un estudiante."""

    confirmar_eliminacion = BooleanField(
        "Confirmo la eliminación física de este estudiante y su matrícula inicial",
        validators=[
            DataRequired(message="Debe marcar la casilla de confirmación para autorizar la eliminación.")
        ],
    )
