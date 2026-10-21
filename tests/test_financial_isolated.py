"""Pruebas aisladas (SQLite/HTTP) del Bloque 4: cuotas, pagos, solvencia,
certificaciones y Consulta 9. No requieren Oracle."""

import datetime
import unittest
from decimal import Decimal
from unittest.mock import patch

from sqlalchemy import text

from app import create_app
from app.models.academic import Curso, Estudiante
from app.models.base import Base
from app.models.financial import Cuota, Pago
from app.models.operations import (
    Asignacion,
    IntentoAsignacion,
    PeriodoAcademico,
    Seccion,
)
from app.services import (
    certification_service,
    payment_service,
    quota_service,
    report_service,
    solvencia_service,
)


class TestFinancialIsolated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        Base.metadata.create_all(cls.app.extensions["db_engine"])

        # Esquema mínimo de actas (fuera del ORM, igual que test_academic_services):
        # el DDL oficial define ACTA_SECCION/DETALLE_ACTA pero sin modelos SQLAlchemy.
        with cls.app.app_context():
            engine = cls.app.extensions["db_engine"]
            with engine.begin() as conn:
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS ACTA_SECCION (
                        id_acta INTEGER PRIMARY KEY AUTOINCREMENT,
                        id_seccion INTEGER NOT NULL,
                        fecha_cierre TIMESTAMP,
                        estado VARCHAR(15) NOT NULL
                    );
                """))
                conn.execute(text("""
                    CREATE TABLE IF NOT EXISTS DETALLE_ACTA (
                        id_asignacion INTEGER PRIMARY KEY,
                        id_acta INTEGER NOT NULL,
                        nota_final NUMERIC(5,2) NOT NULL,
                        porcentaje_asistencia NUMERIC(5,2) NOT NULL,
                        estado_resultado VARCHAR(15) NOT NULL
                    );
                """))
            session = cls.app.extensions["db_session_factory"]()
            try:
                # Estudiantes base: uno por familia de pruebas para evitar acoplamiento.
                for idx in range(1, 8):
                    session.add(Estudiante(
                        carne=f"FIN-ST-{idx}", dpi=f"321098765432{idx}",
                        nombres=f"Financiero{idx}", apellidos="Estudiante",
                        correo_institucional=f"fin.st.{idx}@example.test",
                    ))
                session.commit()
                cls.student_ids = {
                    row.carne: row.id_estudiante
                    for row in session.query(Estudiante)
                    .filter(Estudiante.carne.like("FIN-ST-%")).all()
                }
            finally:
                session.close()
        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.app.extensions["db_engine"].dispose()

    def _session(self):
        return self.app.extensions["db_session_factory"]()

    # ------------------------------------------------------------------
    # 1. CRUD de cuotas
    # ------------------------------------------------------------------
    def test_cuota_create_validation_and_duplicates(self):
        sid = self.student_ids["FIN-ST-1"]
        with self.app.app_context():
            # Hoy es posterior a 2026-10: usar fechas futuras para no vencida
            cuota_id = quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2027-01",
                "monto": "500.00", "fecha_vencimiento": "2027-01-31",
            })
            self.assertIsNotNone(cuota_id)

            # Duplicado exacto (estudiante, periodo) — uq_cuota_est_periodo
            with self.assertRaisesRegex(ValueError, "Ya existe una cuota"):
                quota_service.create_cuota({
                    "id_estudiante": sid, "periodo_cobro": "2027-01",
                    "monto": "100.00", "fecha_vencimiento": "2027-01-30",
                })
            # Periodo con formato inválido (ck_cuota_periodo)
            with self.assertRaisesRegex(ValueError, "formato YYYY-MM"):
                quota_service.create_cuota({
                    "id_estudiante": sid, "periodo_cobro": "2027-13",
                    "monto": "100.00", "fecha_vencimiento": "2027-01-30",
                })
            # Monto no positivo (ck_cuota_monto)
            with self.assertRaisesRegex(ValueError, "mayor a cero"):
                quota_service.create_cuota({
                    "id_estudiante": sid, "periodo_cobro": "2027-02",
                    "monto": "0", "fecha_vencimiento": "2027-02-28",
                })
            # Estudiante inexistente (fk_cuota_estudiante)
            with self.assertRaisesRegex(ValueError, "no existe"):
                quota_service.create_cuota({
                    "id_estudiante": 999999, "periodo_cobro": "2027-02",
                    "monto": "100.00", "fecha_vencimiento": "2027-02-28",
                })

            filas = quota_service.list_cuotas(id_estudiante=sid)
            self.assertEqual(len(filas), 1)
            self.assertEqual(filas[0]["estado"], "PENDIENTE")
            self.assertEqual(filas[0]["saldo"], Decimal("500.00"))
            self.assertFalse(filas[0]["es_vencida"])

            quota_service.update_cuota(cuota_id, {
                "periodo_cobro": "2027-01", "monto": "750.00",
                "fecha_vencimiento": "2027-02-05",
            })
            cuota = quota_service.get_cuota(cuota_id)
            self.assertEqual(Decimal(str(cuota.monto)), Decimal("750.00"))

            quota_service.delete_cuota(cuota_id)
            self.assertEqual(quota_service.list_cuotas(id_estudiante=sid), [])

    def test_cuota_estado_filter_and_vencida_flag(self):
        sid = self.student_ids["FIN-ST-2"]
        with self.app.app_context():
            quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2025-01",
                "monto": "300.00", "fecha_vencimiento": "2025-01-15",
            })
            quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2099-01",
                "monto": "200.00", "fecha_vencimiento": "2099-01-15",
            })
            filas = quota_service.list_cuotas(id_estudiante=sid)
            vencidas = [f for f in filas if f["es_vencida"]]
            self.assertEqual(len(filas), 2)
            self.assertEqual(len(vencidas), 1)
            self.assertEqual(vencidas[0]["periodo_cobro"], "2025-01")

            pendientes = quota_service.list_cuotas(id_estudiante=sid, estado="PENDIENTE")
            self.assertEqual(len(pendientes), 2)
            anuladas = quota_service.list_cuotas(id_estudiante=sid, estado="ANULADA")
            self.assertEqual(anuladas, [])
            with self.assertRaisesRegex(ValueError, "no es válido"):
                quota_service.list_cuotas(estado="QUALQUIERA")

    # ------------------------------------------------------------------
    # 2. Pagos: registro, parciales, montos inválidos y duplicados
    # ------------------------------------------------------------------
    def test_pago_partial_and_full_sets_cuota_pagada(self):
        sid = self.student_ids["FIN-ST-3"]
        with self.app.app_context():
            cuota_id = quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2026-05",
                "monto": "500.00", "fecha_vencimiento": "2026-05-31",
            })
            # Pago parcial admitido por el modelo (N pagos por cuota)
            payment_service.register_pago(cuota_id, {
                "monto": "200.00", "referencia": "REF-PARCIAL-1", "medio": "EFECTIVO",
            })
            cuota = quota_service.get_cuota(cuota_id)
            self.assertEqual(cuota.estado, "PENDIENTE")
            info = next(f for f in quota_service.list_cuotas(id_estudiante=sid)
                        if f["id_cuota"] == cuota_id)
            self.assertEqual(info["pagado"], Decimal("200.00"))
            self.assertEqual(info["saldo"], Decimal("300.00"))

            # Pago que salda la cuota → estado PAGADA en la misma transacción
            payment_service.register_pago(cuota_id, {
                "monto": "300.00", "referencia": "REF-PARCIAL-2", "medio": "TARJETA",
            })
            cuota = quota_service.get_cuota(cuota_id)
            self.assertEqual(cuota.estado, "PAGADA")

            # Cuota saldada no admite más pagos
            with self.assertRaisesRegex(ValueError, "saldada"):
                payment_service.register_pago(cuota_id, {
                    "monto": "1.00", "referencia": "REF-EXTRA", "medio": "EFECTIVO",
                })

    def test_pago_invalid_amounts_and_duplicates(self):
        sid = self.student_ids["FIN-ST-3"]
        with self.app.app_context():
            cuota_id = quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2026-06",
                "monto": "100.00", "fecha_vencimiento": "2026-06-30",
            })
            with self.assertRaisesRegex(ValueError, "excede el saldo"):
                payment_service.register_pago(cuota_id, {
                    "monto": "150.00", "referencia": "REF-SOBREPAGA",
                    "medio": "EFECTIVO",
                })
            with self.assertRaisesRegex(ValueError, "mayor a cero"):
                payment_service.register_pago(cuota_id, {
                    "monto": "0", "referencia": "REF-CERO", "medio": "EFECTIVO",
                })
            with self.assertRaisesRegex(ValueError, "no está permitido"):
                payment_service.register_pago(cuota_id, {
                    "monto": "50.00", "referencia": "REF-MEDIO", "medio": "BITCOIN",
                })
            with self.assertRaisesRegex(ValueError, "obligatoria"):
                payment_service.register_pago(cuota_id, {
                    "monto": "50.00", "referencia": "  ", "medio": "EFECTIVO",
                })
            payment_service.register_pago(cuota_id, {
                "monto": "50.00", "referencia": "REF-UNICA-1", "medio": "DEPOSITO",
            })
            # Referencia única (uq_pago_referencia)
            with self.assertRaisesRegex(ValueError, "ya existe"):
                payment_service.register_pago(cuota_id, {
                    "monto": "10.00", "referencia": "REF-UNICA-1", "medio": "DEPOSITO",
                })
            pagos = payment_service.list_pagos(id_cuota=cuota_id)
            self.assertEqual(len(pagos), 1)

    def test_pago_rejected_on_anulada_and_unknown_cuota(self):
        sid = self.student_ids["FIN-ST-3"]
        with self.app.app_context():
            cuota_id = quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2026-07",
                "monto": "100.00", "fecha_vencimiento": "2026-07-31",
            })
            quota_service.anular_cuota(cuota_id)
            with self.assertRaisesRegex(ValueError, "anulada"):
                payment_service.register_pago(cuota_id, {
                    "monto": "100.00", "referencia": "REF-ANULADA",
                    "medio": "EFECTIVO",
                })
            with self.assertRaisesRegex(ValueError, "no existe"):
                payment_service.register_pago(999999, {
                    "monto": "100.00", "referencia": "REF-FANTASMA",
                    "medio": "EFECTIVO",
                })

    def test_cuota_locked_for_edit_delete_annul_when_pagada(self):
        sid = self.student_ids["FIN-ST-3"]
        with self.app.app_context():
            cuota_id = quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2026-08",
                "monto": "80.00", "fecha_vencimiento": "2026-08-31",
            })
            payment_service.register_pago(cuota_id, {
                "monto": "80.00", "referencia": "REF-LOCK-1", "medio": "EFECTIVO",
            })
            with self.assertRaisesRegex(ValueError, "pagos registrados"):
                quota_service.update_cuota(cuota_id, {
                    "periodo_cobro": "2026-08", "monto": "90.00",
                    "fecha_vencimiento": "2026-08-31",
                })
            with self.assertRaisesRegex(ValueError, "pagos registrados"):
                quota_service.delete_cuota(cuota_id)
            with self.assertRaisesRegex(ValueError, "Solo cuotas pendientes"):
                quota_service.anular_cuota(cuota_id)

    def test_rollback_no_partial_state_on_failed_pago(self):
        sid = self.student_ids["FIN-ST-3"]
        with self.app.app_context():
            cuota_id = quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2026-09",
                "monto": "60.00", "fecha_vencimiento": "2026-09-30",
            })
            payment_service.register_pago(cuota_id, {
                "monto": "10.00", "referencia": "REF-ROLLBACK", "medio": "EFECTIVO",
            })
            # Intento inválido: no debe alterar pagos ni estado previo
            with self.assertRaises(ValueError):
                payment_service.register_pago(cuota_id, {
                    "monto": "999.00", "referencia": "REF-ROLLBACK-2",
                    "medio": "EFECTIVO",
                })
            session = self._session()
            try:
                pagos = session.query(Pago).filter(Pago.id_cuota == cuota_id).all()
                self.assertEqual(len(pagos), 1)
                cuota = session.get(Cuota, cuota_id)
                self.assertEqual(cuota.estado, "PENDIENTE")
            finally:
                session.close()

    # ------------------------------------------------------------------
    # 3. Solvencia derivada (sin tabla SOLVENCIA)
    # ------------------------------------------------------------------
    def test_solvencia_contract_scenarios(self):
        with self.app.app_context():
            # 1. Sin cuotas → SOLVENTE con desglose explícito en cero
            s1 = solvencia_service.get_solvencia_estudiante(
                self.student_ids["FIN-ST-6"]
            )
            self.assertEqual(s1["estado_solvencia"], "SOLVENTE")
            self.assertEqual(s1["total_cuotas"], 0)
            self.assertEqual(s1["saldo_pendiente"], Decimal("0"))
            self.assertEqual(s1["deuda_vencida"], Decimal("0"))

            # 2. Cuota vencida pero ANULADA → fuera del cálculo → SOLVENTE
            s2_id = self.student_ids["FIN-ST-7"]
            cuota_anulada = quota_service.create_cuota({
                "id_estudiante": s2_id, "periodo_cobro": "2024-12",
                "monto": "900.00", "fecha_vencimiento": "2024-12-31",
            })
            quota_service.anular_cuota(cuota_anulada)
            s2 = solvencia_service.get_solvencia_estudiante(s2_id)
            self.assertEqual(s2["estado_solvencia"], "SOLVENTE")
            self.assertEqual(s2["total_cuotas"], 0)
            self.assertEqual(s2["deuda_vencida"], Decimal("0"))

            # 3. Vencida con pago parcial → INSOLVENTE
            s3_id = self.student_ids["FIN-ST-4"]
            cuota_3 = quota_service.create_cuota({
                "id_estudiante": s3_id, "periodo_cobro": "2025-02",
                "monto": "500.00", "fecha_vencimiento": "2025-02-10",
            })
            payment_service.register_pago(cuota_3, {
                "monto": "200.00", "referencia": "REF-SOLV-1", "medio": "EFECTIVO",
            })
            s3 = solvencia_service.get_solvencia_estudiante(s3_id)
            self.assertEqual(s3["estado_solvencia"], "INSOLVENTE")
            self.assertEqual(s3["deuda_vencida"], Decimal("300"))
            self.assertEqual(s3["saldo_pendiente"], Decimal("300"))
            self.assertEqual(s3["cuotas_vencidas_count"], 1)

            # 4. Vencida totalmente pagada → SOLVENTE
            s4_id = self.student_ids["FIN-ST-5"]
            cuota_4 = quota_service.create_cuota({
                "id_estudiante": s4_id, "periodo_cobro": "2025-03",
                "monto": "400.00", "fecha_vencimiento": "2025-03-10",
            })
            payment_service.register_pago(cuota_4, {
                "monto": "400.00", "referencia": "REF-SOLV-2", "medio": "EFECTIVO",
            })
            s4 = solvencia_service.get_solvencia_estudiante(s4_id)
            self.assertEqual(s4["estado_solvencia"], "SOLVENTE")
            self.assertEqual(s4["saldo_pendiente"], Decimal("0"))
            self.assertEqual(s4["cuotas_vencidas_count"], 0)

    def test_solvencia_list_orders_insolvent_first(self):
        with self.app.app_context():
            filas = solvencia_service.list_situacion_financiera()
            condiciones = [f["estado_solvencia"] for f in filas]
            if "INSOLVENTE" in condiciones and "SOLVENTE" in condiciones:
                ultima_insolvente = max(
                    i for i, c in enumerate(condiciones) if c == "INSOLVENTE"
                )
                primer_solvente = min(
                    i for i, c in enumerate(condiciones) if c == "SOLVENTE"
                )
                self.assertLess(ultima_insolvente, primer_solvente)
            filtradas = solvencia_service.list_situacion_financiera("FIN-ST-4")
            self.assertTrue(all("FIN-ST-4" in f["carne"] for f in filtradas))

    # ------------------------------------------------------------------
    # 4. Certificaciones
    # ------------------------------------------------------------------
    def test_certificacion_emision_and_anulacion_rules(self):
        sid = self.student_ids["FIN-ST-1"]
        with self.app.app_context():
            with self.assertRaisesRegex(ValueError, "obligatorio"):
                certification_service.create_certificacion(sid, {"tipo": "  "})
            with self.assertRaisesRegex(ValueError, "no existe"):
                certification_service.create_certificacion(
                    999999, {"tipo": "NOTA DE ESTUDIO"}
                )
            cert_id = certification_service.create_certificacion(
                sid, {"tipo": "NOTA DE ESTUDIO"}
            )
            cert = certification_service.get_certificacion(cert_id)
            self.assertEqual(cert.estado, "EMITIDA")
            self.assertTrue(cert.codigo_verificacion.startswith("CERT-"))
            self.assertTrue(cert.token_qr.startswith("EG-CERT-"))
            self.assertEqual(cert.tipo, "NOTA DE ESTUDIO")

            certification_service.anular_certificacion(cert_id)
            cert = certification_service.get_certificacion(cert_id)
            self.assertEqual(cert.estado, "ANULADA")
            with self.assertRaisesRegex(ValueError, "emitidas"):
                certification_service.anular_certificacion(cert_id)

            filas = certification_service.list_certificaciones(id_estudiante=sid)
            self.assertEqual(len(filas), 1)
            emitidas = certification_service.list_certificaciones(estado="EMITIDA")
            self.assertTrue(all(f["estado"] == "EMITIDA" for f in emitidas))
            with self.assertRaisesRegex(ValueError, "no es válido"):
                certification_service.list_certificaciones(estado="VIGENTE")

    # ------------------------------------------------------------------
    # 5. Consulta 9 con datos controlados
    # ------------------------------------------------------------------
    def _make_course_with_reprobados(self, session, codigo, reprobados, cerrada):
        """Crea curso+sección+asignaciones y su acta con reprobados controlados."""
        curso = Curso(
            codigo=codigo, nombre=f"Curso {codigo}", creditos=3,
            horas_teoricas=3, horas_practicas=0,
        )
        session.add(curso)
        session.flush()
        periodo = PeriodoAcademico(
            anio=2026, ciclo=f"C9{codigo[:6]}",
            fecha_inicio=datetime.date(2026, 1, 1),
            fecha_fin=datetime.date(2026, 12, 31),
            estado="ACTIVO",
        )
        session.add(periodo)
        session.flush()
        seccion = Seccion(
            id_curso=curso.id_curso, id_periodo=periodo.id_periodo,
            codigo=f"{codigo}-A", modalidad="PRESENCIAL",
            cupo_maximo=30, cupo_disponible=30, estado="PLANIFICADA",
        )
        session.add(seccion)
        session.flush()
        session.execute(text(
            "INSERT INTO ACTA_SECCION (id_seccion, estado) "
            "VALUES (:seccion, :estado)"
        ), {"seccion": seccion.id_seccion,
            "estado": "CERRADA" if cerrada else "ABIERTA"})
        acta = session.execute(text(
            "SELECT id_acta FROM ACTA_SECCION WHERE id_seccion = :seccion"
        ), {"seccion": seccion.id_seccion}).scalar_one()
        for i in range(reprobados):
            estudiante = Estudiante(
                carne=f"C9{codigo[:4]}-{i}",
                dpi=f"{2000000000000 + (abs(hash(codigo)) % 10**9) + i:013d}",
                nombres="Reprobado", apellidos=f"{codigo}{i}",
                correo_institucional=f"c9.{codigo.lower()}.{i}@example.test",
            )
            session.add(estudiante)
            session.flush()
            intento = IntentoAsignacion(
                id_estudiante=estudiante.id_estudiante,
                id_seccion=seccion.id_seccion,
                fecha_hora=datetime.datetime(2026, 2, 1),
                resultado="ACEPTADO",
            )
            session.add(intento)
            session.flush()
            asignacion = Asignacion(
                id_estudiante=estudiante.id_estudiante,
                id_seccion=seccion.id_seccion,
                id_intento=intento.id_intento,
                fecha_asignacion=datetime.datetime(2026, 2, 1),
                estado="ACTIVA",
            )
            session.add(asignacion)
            session.flush()
            session.execute(text(
                "INSERT INTO DETALLE_ACTA "
                "(id_asignacion, id_acta, nota_final, porcentaje_asistencia, "
                " estado_resultado) "
                "VALUES (:asignacion, :acta, 40, 90, 'REPROBADO')"
            ), {"asignacion": asignacion.id_asignacion, "acta": acta})

    def test_query_9_official_sql_and_controlled_results(self):
        # El archivo oficial debe conservar FETCH FIRST 5 ROWS ONLY (sin modificar)
        oficial = report_service._load_query("09_top5_asignaturas_reprobadas.sql")
        self.assertIn("FETCH FIRST 5 ROWS ONLY", oficial)
        self.assertIn("estado_resultado = 'REPROBADO'", oficial)

        with self.app.app_context():
            session = self._session()
            try:
                # B1: 5 reprobados cerrada (top 1); A1: 3 cerrada; D1: 1 cerrada;
                # C1: 10 reprobados pero acta ABIERTA → excluida.
                self._make_course_with_reprobados(session, "B1BASES", 5, True)
                self._make_course_with_reprobados(session, "A1ALGOR", 3, True)
                self._make_course_with_reprobados(session, "D1DISCR", 1, True)
                self._make_course_with_reprobados(session, "C1CONTA", 10, False)
                session.commit()
            finally:
                session.close()

            # SQLite no soporta FETCH FIRST: shim de dialecto solo en el límite final.
            # Referencia tomada antes del patch (si no, el mock se recursa solo).
            real_load_query = report_service._load_query

            def _sqlite_query(filename):
                return real_load_query(filename).replace(
                    "FETCH FIRST 5 ROWS ONLY", "LIMIT 5"
                )

            session = self._session()
            try:
                with patch(
                    "app.services.report_service._load_query", side_effect=_sqlite_query
                ):
                    rows = report_service.top_reproved_courses(db_session=session)
            finally:
                session.close()

            self.assertEqual(len(rows), 3)
            self.assertEqual([r["POSICION"] for r in rows], [1, 2, 3])
            self.assertEqual(
                [r["CODIGO_CURSO"] for r in rows], ["B1BASES", "A1ALGOR", "D1DISCR"]
            )
            self.assertEqual(
                [int(r["TOTAL_REPROBACIONES"]) for r in rows], [5, 3, 1]
            )

    def test_query_9_route_renders(self):
        with patch(
            "app.routes.operations.report_service.top_reproved_courses",
            return_value=[{
                "POSICION": 1, "CODIGO_CURSO": "X", "NOMBRE_CURSO": "Y",
                "TOTAL_REPROBACIONES": 7,
            }],
        ):
            response = self.client.get("/operaciones/reportes/consulta-9")
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"X", response.data)
            response = self.client.get("/operaciones/reportes/reprobados")
            self.assertEqual(response.status_code, 200)

    def test_query_9_route_empty_state(self):
        with patch(
            "app.routes.operations.report_service.top_reproved_courses",
            return_value=[],
        ):
            response = self.client.get("/operaciones/reportes/consulta-9")
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"No hay actas cerradas", response.data)

    # ------------------------------------------------------------------
    # 6. Rutas HTTP, formularios y CSRF
    # ------------------------------------------------------------------
    def test_financial_pages_render(self):
        for url in (
            "/financiero/cuotas",
            "/financiero/cuotas/nueva",
            "/financiero/pagos",
            "/financiero/pagos/nuevo",
            "/financiero/solvencia",
            "/financiero/certificaciones",
            "/financiero/certificaciones/nueva",
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)

    def test_cuota_detail_and_payment_flow_via_http(self):
        sid = self.student_ids["FIN-ST-2"]
        with self.app.app_context():
            cuota_id = quota_service.create_cuota({
                "id_estudiante": sid, "periodo_cobro": "2026-10",
                "monto": "150.00", "fecha_vencimiento": "2026-10-31",
            })
        detail = self.client.get(f"/financiero/cuotas/{cuota_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(b"2026-10", detail.data)

        # Limpieza: esta cuota no debe filtrar a otras pruebas del mismo estudiante
        with self.app.app_context():
            quota_service.delete_cuota(cuota_id)

        missing = self.client.get("/financiero/cuotas/999999")
        self.assertEqual(missing.status_code, 302)

    def test_csrf_protects_financial_mutations(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        try:
            for url in (
                "/financiero/cuotas/nueva",
                "/financiero/pagos/nuevo",
                "/financiero/certificaciones/nueva",
            ):
                response = self.client.post(url, data={})
                self.assertEqual(response.status_code, 400, url)
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = False

    def test_certificacion_anulacion_via_http(self):
        sid = self.student_ids["FIN-ST-5"]
        with self.app.app_context():
            cert_id = certification_service.create_certificacion(
                sid, {"tipo": "CONSTANCIA"}
            )
        response = self.client.post(
            f"/financiero/certificaciones/{cert_id}/anular"
        )
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            cert = certification_service.get_certificacion(cert_id)
            self.assertEqual(cert.estado, "ANULADA")


if __name__ == "__main__":
    unittest.main()
