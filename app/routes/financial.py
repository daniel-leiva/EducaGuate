from flask import (
    Blueprint,
    Response,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from app.forms import (
    CertificacionAnularForm,
    CertificacionForm,
    CuotaAnularForm,
    CuotaEliminarForm,
    CuotaForm,
    PagoForm,
)
from app.services import (
    certification_service,
    payment_service,
    qr_service,
    quota_service,
    solvencia_service,
    student_service,
)

financial_bp = Blueprint("financial", __name__)

_ESTADO_CUOTA_CHOICES = [("", "Todos"), ("PENDIENTE", "Pendiente"),
                         ("PAGADA", "Pagada"), ("ANULADA", "Anulada")]
_ESTADO_CERT_CHOICES = [("", "Todos"), ("EMITIDA", "Emitida"),
                        ("ANULADA", "Anulada")]


def _student_choices() -> list[tuple[int, str]]:
    items = student_service.list_students(per_page=100)["items"]
    return [(s.id_estudiante, f"{s.carne} — {s.nombres} {s.apellidos}") for s in items]


def _cuota_choices() -> list[tuple[int, str]]:
    cuotas = quota_service.list_cuotas(estado="PENDIENTE")
    return [
        (c["id_cuota"], f"{c['carne']} · {c['periodo_cobro']} · Q{c['saldo']} de Q{c['monto']}")
        for c in cuotas
    ]


# ---------------------------------------------------------------------------
# Cuotas
# ---------------------------------------------------------------------------
@financial_bp.get("/cuotas")
def cuotas():
    id_estudiante = request.args.get("id_estudiante", type=int)
    estado = request.args.get("estado", "").strip() or None
    try:
        cuotas_rows = quota_service.list_cuotas(
            id_estudiante=id_estudiante, estado=estado
        )
    except ValueError as exc:
        flash(str(exc), "danger")
        cuotas_rows = []
    return render_template(
        "financial/cuotas.html",
        cuotas=cuotas_rows,
        estudiantes=_student_choices(),
        estado_actual=estado or "",
        id_estudiante_actual=id_estudiante or "",
    )


@financial_bp.route("/cuotas/nueva", methods=["GET", "POST"])
def create_cuota():
    form = CuotaForm()
    form.id_estudiante.choices = _student_choices()
    if form.validate_on_submit():
        try:
            quota_service.create_cuota({
                "id_estudiante": form.id_estudiante.data,
                "periodo_cobro": form.periodo_cobro.data,
                "monto": form.monto.data,
                "fecha_vencimiento": form.fecha_vencimiento.data,
            })
            flash("Cuota registrada correctamente.", "success")
            return redirect(url_for("financial.cuotas"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template(
        "financial/form.html", form=form, title="Registrar cuota"
    )


@financial_bp.get("/cuotas/<int:id_cuota>")
def cuota_detail(id_cuota: int):
    try:
        cuota = quota_service.get_cuota(id_cuota)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("financial.cuotas"))
    pagos = payment_service.list_pagos(id_cuota=id_cuota)
    info = next(
        (row for row in quota_service.list_cuotas(id_estudiante=cuota.id_estudiante)
         if row["id_cuota"] == id_cuota),
        None,
    )
    return render_template(
        "financial/cuota_detail.html",
        cuota=cuota,
        info=info,
        pagos=pagos,
        anular_form=CuotaAnularForm(),
        eliminar_form=CuotaEliminarForm(),
    )


@financial_bp.route("/cuotas/<int:id_cuota>/editar", methods=["GET", "POST"])
def edit_cuota(id_cuota: int):
    try:
        cuota = quota_service.get_cuota(id_cuota)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("financial.cuotas"))
    form = CuotaForm()
    form.id_estudiante.choices = _student_choices()
    if request.method == "GET":
        form.id_estudiante.data = cuota.id_estudiante
        form.periodo_cobro.data = cuota.periodo_cobro
        form.monto.data = cuota.monto
        form.fecha_vencimiento.data = cuota.fecha_vencimiento
    if form.validate_on_submit():
        try:
            quota_service.update_cuota(id_cuota, {
                "periodo_cobro": form.periodo_cobro.data,
                "monto": form.monto.data,
                "fecha_vencimiento": form.fecha_vencimiento.data,
            })
            flash("Cuota actualizada correctamente.", "success")
            return redirect(url_for("financial.cuota_detail", id_cuota=id_cuota))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template(
        "financial/form.html", form=form, title="Editar cuota"
    )


@financial_bp.post("/cuotas/<int:id_cuota>/anular")
def anular_cuota(id_cuota: int):
    try:
        quota_service.anular_cuota(id_cuota)
        flash("Cuota anulada correctamente.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("financial.cuota_detail", id_cuota=id_cuota))


@financial_bp.post("/cuotas/<int:id_cuota>/eliminar")
def delete_cuota(id_cuota: int):
    try:
        quota_service.delete_cuota(id_cuota)
        flash("Cuota eliminada correctamente.", "success")
        return redirect(url_for("financial.cuotas"))
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("financial.cuota_detail", id_cuota=id_cuota))


# ---------------------------------------------------------------------------
# Pagos
# ---------------------------------------------------------------------------
@financial_bp.get("/pagos")
def pagos():
    id_estudiante = request.args.get("id_estudiante", type=int)
    try:
        pagos_rows = payment_service.list_pagos(id_estudiante=id_estudiante)
    except ValueError as exc:
        flash(str(exc), "danger")
        pagos_rows = []
    return render_template(
        "financial/pagos.html",
        pagos=pagos_rows,
        estudiantes=_student_choices(),
        id_estudiante_actual=id_estudiante or "",
    )


@financial_bp.route("/pagos/nuevo", methods=["GET", "POST"])
def create_pago():
    form = PagoForm()
    form.id_cuota.choices = _cuota_choices()
    preseleccion = request.args.get("cuota", type=int)
    if request.method == "GET" and preseleccion:
        form.id_cuota.data = preseleccion
    if form.validate_on_submit():
        try:
            payment_service.register_pago(form.id_cuota.data, {
                "monto": form.monto.data,
                "referencia": form.referencia.data,
                "medio": form.medio.data,
            })
            flash("Pago registrado correctamente.", "success")
            return redirect(url_for("financial.pagos"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template(
        "financial/form.html", form=form, title="Registrar pago"
    )


@financial_bp.get("/pagos/<int:id_pago>")
def pago_detail(id_pago: int):
    try:
        pago = payment_service.get_pago(id_pago)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("financial.pagos"))
    info = next(
        (row for row in payment_service.list_pagos(id_cuota=pago.id_cuota)
         if row["id_pago"] == id_pago),
        None,
    )
    return render_template("financial/pago_detail.html", pago=pago, info=info)


# ---------------------------------------------------------------------------
# Solvencia
# ---------------------------------------------------------------------------
@financial_bp.get("/solvencia")
def solvencia():
    search = request.args.get("buscar", "").strip()
    try:
        situaciones = solvencia_service.list_situacion_financiera(search or None)
    except ValueError as exc:
        flash(str(exc), "danger")
        situaciones = []
    return render_template(
        "financial/solvencia.html", situaciones=situaciones, search=search
    )


@financial_bp.get("/solvencia/<int:id_estudiante>")
def solvencia_detail(id_estudiante: int):
    try:
        situacion = solvencia_service.get_solvencia_estudiante(id_estudiante)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("financial.solvencia"))
    return render_template("financial/solvencia_detail.html", situacion=situacion)


# ---------------------------------------------------------------------------
# Certificaciones
# ---------------------------------------------------------------------------
@financial_bp.get("/certificaciones")
def certificaciones():
    id_estudiante = request.args.get("id_estudiante", type=int)
    estado = request.args.get("estado", "").strip() or None
    try:
        cert_rows = certification_service.list_certificaciones(
            id_estudiante=id_estudiante, estado=estado
        )
    except ValueError as exc:
        flash(str(exc), "danger")
        cert_rows = []
    return render_template(
        "financial/certificaciones.html",
        certificaciones=cert_rows,
        estudiantes=_student_choices(),
        estado_actual=estado or "",
        id_estudiante_actual=id_estudiante or "",
    )


@financial_bp.route("/certificaciones/nueva", methods=["GET", "POST"])
def create_certificacion():
    form = CertificacionForm()
    form.id_estudiante.choices = _student_choices()
    if form.validate_on_submit():
        try:
            certification_service.create_certificacion(
                form.id_estudiante.data, {"tipo": form.tipo.data}
            )
            flash("Certificación emitida correctamente.", "success")
            return redirect(url_for("financial.certificaciones"))
        except ValueError as exc:
            flash(str(exc), "danger")
    return render_template(
        "financial/form.html", form=form, title="Emitir certificación"
    )


@financial_bp.get("/certificaciones/<int:id_certificacion>")
def certificacion_detail(id_certificacion: int):
    try:
        cert = certification_service.get_certificacion(id_certificacion)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("financial.certificaciones"))
    situacion = solvencia_service.get_solvencia_estudiante(cert.id_estudiante)
    return render_template(
        "financial/certificacion_detail.html",
        certificacion=cert,
        situacion=situacion,
        cursos=certification_service.list_cursos_aprobados(cert.id_estudiante),
        url_verificacion=qr_service.verification_url(cert.token_qr),
        anular_form=CertificacionAnularForm(),
    )


@financial_bp.get("/certificaciones/<int:id_certificacion>/qr.svg")
def certificacion_qr(id_certificacion: int):
    """Imagen QR (SVG) que codifica la URL pública de verificación."""
    try:
        cert = certification_service.get_certificacion(id_certificacion)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("financial.certificaciones"))
    svg = qr_service.build_qr_svg(qr_service.verification_url(cert.token_qr))
    return Response(svg, mimetype="image/svg+xml")


@financial_bp.get("/certificaciones/<int:id_certificacion>/imprimir")
def certificacion_imprimir(id_certificacion: int):
    """Vista imprimible de la certificación con el QR visible en impresión."""
    try:
        cert = certification_service.get_certificacion(id_certificacion)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect(url_for("financial.certificaciones"))
    estudiante = student_service.get_student_by_id(cert.id_estudiante)
    return render_template(
        "financial/certificacion_imprimir.html",
        certificacion=cert,
        estudiante=estudiante,
        cursos=certification_service.list_cursos_aprobados(cert.id_estudiante),
        url_verificacion=qr_service.verification_url(cert.token_qr),
    )


@financial_bp.get("/verificar")
def verificar_certificacion_form():
    """Formulario público de verificación por código o token."""
    codigo = (request.args.get("codigo") or "").strip().upper()
    if codigo:
        cert = certification_service.get_certificacion_por_token(codigo)
        if cert is None:
            return render_template(
                "financial/certificacion_verificacion.html",
                estado="NO_ENCONTRADA",
                codigo_buscado=codigo,
                certificacion=None,
                estudiante=None,
                cursos=[],
                url_verificacion="",
            ), 404
        return redirect(url_for("financial.verificar_certificacion", token=cert.token_qr))
    return render_template("financial/certificacion_verificar.html", codigo=codigo)


@financial_bp.get("/verificar/<token>")
def verificar_certificacion(token):
    """Verificación pública: confirma la autenticidad del documento.

    Estados posibles: documento válido, documento anulado o documento no
    encontrado. La respuesta expone únicamente datos académicos (carné, nombre,
    tipo, fecha, código y cursos aprobados); nunca datos personales sensibles.
    """
    cert = certification_service.get_certificacion_por_token(token)
    if cert is None:
        return render_template(
            "financial/certificacion_verificacion.html",
            estado="NO_ENCONTRADA",
            codigo_buscado=(token or "").strip().upper(),
            certificacion=None,
            estudiante=None,
            cursos=[],
            url_verificacion="",
        ), 404
    estudiante = student_service.get_student_by_id(cert.id_estudiante)
    estado = "VALIDA" if cert.estado == "EMITIDA" else "ANULADA"
    return render_template(
        "financial/certificacion_verificacion.html",
        estado=estado,
        codigo_buscado=cert.codigo_verificacion,
        certificacion=cert,
        estudiante=estudiante,
        cursos=certification_service.list_cursos_aprobados(cert.id_estudiante),
        url_verificacion=qr_service.verification_url(cert.token_qr),
    )


@financial_bp.post("/certificaciones/<int:id_certificacion>/anular")
def anular_certificacion(id_certificacion: int):
    try:
        certification_service.anular_certificacion(id_certificacion)
        flash("Certificación anulada correctamente.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("financial.certificacion_detail",
                            id_certificacion=id_certificacion))
