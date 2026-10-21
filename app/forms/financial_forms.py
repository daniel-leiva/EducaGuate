from flask_wtf import FlaskForm
from wtforms import DateField, DecimalField, SelectField, StringField, SubmitField
from wtforms.validators import (
    DataRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
)


class CuotaForm(FlaskForm):
    """Alta y edición de cuotas (monto, periodo YYYY-MM y fecha de vencimiento)."""

    id_estudiante = SelectField("Estudiante", validators=[DataRequired()], coerce=int)
    periodo_cobro = StringField(
        "Periodo de cobro",
        [
            DataRequired(),
            Length(min=7, max=7),
            Regexp(r"^[0-9]{4}-(0[1-9]|1[0-2])$", message="Use el formato YYYY-MM."),
        ],
    )
    monto = DecimalField(
        "Monto", validators=[DataRequired(), NumberRange(min=0.01)], places=2
    )
    fecha_vencimiento = DateField(
        "Fecha de vencimiento",
        format="%Y-%m-%d",
        validators=[DataRequired()],
    )


class CuotaAnularForm(FlaskForm):
    submit = SubmitField("Anular cuota")


class CuotaEliminarForm(FlaskForm):
    submit = SubmitField("Eliminar cuota")


class PagoForm(FlaskForm):
    """Registro de pagos asociados a una cuota (parciales admitidos por el modelo)."""

    id_cuota = SelectField("Cuota", validators=[DataRequired()], coerce=int)
    monto = DecimalField(
        "Monto del pago",
        validators=[DataRequired(), NumberRange(min=0.01)],
        places=2,
    )
    referencia = StringField(
        "Referencia", validators=[DataRequired(), Length(max=100)]
    )
    medio = SelectField(
        "Medio de pago",
        choices=[
            ("EFECTIVO", "Efectivo"),
            ("TARJETA", "Tarjeta"),
            ("TRANSFERENCIA", "Transferencia"),
            ("DEPOSITO", "Depósito"),
            ("OTRO", "Otro"),
        ],
        validators=[DataRequired()],
    )


class CertificacionForm(FlaskForm):
    """Solicitud de certificación (el DDL no exige solvencia para emitir)."""

    id_estudiante = SelectField("Estudiante", validators=[DataRequired()], coerce=int)
    tipo = StringField("Tipo", validators=[DataRequired(), Length(max=50)])


class CertificacionAnularForm(FlaskForm):
    submit = SubmitField("Anular certificación")
