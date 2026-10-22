from flask_wtf import FlaskForm
from wtforms import (
    DecimalField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp
from wtforms.widgets import HiddenInput


class ActividadForm(FlaskForm):
    tipo = SelectField(
        "Tipo",
        choices=[
            ("TAREA", "Tarea"), ("FORO", "Foro"),
            ("EXAMEN_PARCIAL", "Examen parcial"), ("LABORATORIO", "Laboratorio"),
            ("PROYECTO_FINAL", "Proyecto final"), ("OTRA", "Otra"),
        ],
        validators=[DataRequired()],
    )
    nombre = StringField("Nombre", [DataRequired(), Length(max=150)])
    ponderacion = DecimalField(
        "Ponderación", validators=[DataRequired(), NumberRange(min=0.01, max=100)],
        places=2,
    )
    fecha_entrega = StringField(
        "Fecha de entrega",
        [DataRequired(), Regexp(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")],
    )


class NotaForm(FlaskForm):
    nota_obtenida = DecimalField(
        "Nota", validators=[DataRequired(), NumberRange(min=0, max=100)], places=2
    )


class SesionClaseForm(FlaskForm):
    fecha = StringField(
        "Fecha y hora",
        [DataRequired(), Regexp(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")],
    )
    tema = StringField("Tema", [Optional(), Length(max=250)])


class AsistenciaForm(FlaskForm):
    estado = SelectField(
        "Estado",
        choices=[
            ("PRESENTE", "Presente"), ("AUSENTE", "Ausente"),
            ("TARDE", "Tarde"), ("JUSTIFICADA", "Justificada"),
        ],
        validators=[DataRequired()],
    )


class ActaDetalleForm(FlaskForm):
    """Detalle oficial del acta por asignación."""

    id_asignacion = IntegerField("Asignación", [DataRequired()], widget=HiddenInput())
    nota_final = DecimalField(
        "Nota final", validators=[DataRequired(), NumberRange(min=0, max=100)], places=2
    )
    porcentaje_asistencia = DecimalField(
        "Porcentaje de asistencia",
        validators=[DataRequired(), NumberRange(min=0, max=100)],
        places=2,
    )


class ActaCierreForm(FlaskForm):
    """Confirmación explícita del cierre definitivo del acta."""

    submit = SubmitField("Cerrar acta definitivamente")
