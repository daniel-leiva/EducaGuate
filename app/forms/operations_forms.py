from flask_wtf import FlaskForm
from wtforms import IntegerField, SelectField, StringField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, Regexp


class DocenteForm(FlaskForm):
    codigo = StringField("Código", [DataRequired(), Length(max=20)])
    nombres = StringField("Nombres", [DataRequired(), Length(max=100)])
    apellidos = StringField("Apellidos", [DataRequired(), Length(max=100)])
    correo = StringField(
        "Correo",
        [DataRequired(), Length(max=150), Regexp(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")],
    )


class AulaForm(FlaskForm):
    codigo = StringField("Código", [DataRequired(), Length(max=20)])
    nombre = StringField("Nombre", [DataRequired(), Length(max=100)])
    tipo = SelectField(
        "Tipo",
        choices=[("AULA", "Aula"), ("LABORATORIO", "Laboratorio")],
        validators=[DataRequired()],
    )
    capacidad = IntegerField("Capacidad", [DataRequired(), NumberRange(min=1, max=9999)])


class SeccionForm(FlaskForm):
    id_curso = SelectField("Curso", coerce=int, validators=[DataRequired()])
    id_periodo = SelectField("Período", coerce=int, validators=[DataRequired()])
    codigo = StringField("Código", [DataRequired(), Length(max=20)])
    modalidad = SelectField(
        "Modalidad",
        choices=[("PRESENCIAL", "Presencial"), ("HIBRIDA", "Híbrida"), ("VIRTUAL", "Virtual")],
        validators=[DataRequired()],
    )
    cupo_maximo = IntegerField("Cupo máximo", [DataRequired(), NumberRange(min=1, max=9999)])
    enlace_virtual = StringField("Enlace virtual", [Optional(), Length(max=500)])


class HorarioSeccionForm(FlaskForm):
    id_aula = SelectField("Aula", coerce=int, validators=[Optional()])
    dia_semana = SelectField(
        "Día",
        choices=[
            ("LUNES", "Lunes"), ("MARTES", "Martes"), ("MIERCOLES", "Miércoles"),
            ("JUEVES", "Jueves"), ("VIERNES", "Viernes"), ("SABADO", "Sábado"),
            ("DOMINGO", "Domingo"),
        ],
        validators=[DataRequired()],
    )
    hora_inicio = StringField("Hora inicial", [DataRequired(), Regexp(r"^\d{2}:\d{2}$")])
    hora_fin = StringField("Hora final", [DataRequired(), Regexp(r"^\d{2}:\d{2}$")])


class AsignacionForm(FlaskForm):
    carne = StringField("Carné", [DataRequired(), Length(max=20)])
    codigo_seccion = StringField("Sección", [DataRequired(), Length(max=20)])
    anio = IntegerField("Año", [DataRequired(), NumberRange(min=2000, max=2100)])
    ciclo = StringField("Ciclo", [DataRequired(), Length(max=20)])


class SeccionDocenteForm(FlaskForm):
    id_docente = SelectField("Docente", coerce=int, validators=[DataRequired()])
    rol = SelectField(
        "Rol",
        choices=[
            ("TITULAR", "Titular"),
            ("CATEDRATICO", "Catedrático"),
            ("INSTRUCTOR", "Instructor"),
        ],
        validators=[DataRequired()],
    )
