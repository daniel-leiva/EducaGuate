"""Integración Oracle reversible del Bloque 4; no se ejecuta por defecto.

Cubre cuotas, pagos, solvencia, certificaciones y la Consulta 9 contra
EDUCA_TEST sin commits ni cambios de esquema: cada prueba vive en una
transacción que se revierte al final (patrón de test_evaluation_oracle.py).
"""

import os
import unittest
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

from app.services import (
    certification_service,
    payment_service,
    quota_service,
    report_service,
    solvencia_service,
)


class TestFinancialOracle(unittest.TestCase):
    """Pruebas temporales contra EDUCA_TEST sin commits ni cambios de esquema."""

    @classmethod
    def setUpClass(cls):
        if os.environ.get("RUN_ORACLE_INTEGRATION") != "1":
            raise unittest.SkipTest("Suite Oracle preparada, no ejecutada por defecto.")
        required = (
            "TEST_DB_HOST",
            "TEST_DB_PORT",
            "TEST_DB_SERVICE",
            "TEST_DB_USER",
            "TEST_DB_PASSWORD",
        )
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise unittest.SkipTest(
                f"Faltan credenciales aisladas: {', '.join(missing)}"
            )
        cls.host = os.environ["TEST_DB_HOST"]
        cls.port = os.environ["TEST_DB_PORT"]
        cls.service = os.environ["TEST_DB_SERVICE"]
        cls.user = os.environ["TEST_DB_USER"].upper()
        if (cls.host, cls.port, cls.service, cls.user) != (
            "127.0.0.1", "1522", "FREEPDB1", "EDUCA_TEST"
        ):
            raise unittest.SkipTest(
                "La integración exige EDUCA_TEST en 127.0.0.1:1522/FREEPDB1."
            )
        cls.engine = create_engine(URL.create(
            "oracle+oracledb",
            username=cls.user,
            password=os.environ["TEST_DB_PASSWORD"],
            host=cls.host,
            port=int(cls.port),
            query={"service_name": cls.service},
        ))
        with cls.engine.connect() as connection:
            session_user, con_name = connection.execute(text(
                "SELECT SYS_CONTEXT('USERENV', 'SESSION_USER'), "
                "SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL"
            )).one()
        if session_user != "EDUCA_TEST" or con_name != "FREEPDB1":
            cls.engine.dispose()
            raise unittest.SkipTest("La conexión no pertenece a EDUCA_TEST/FREEPDB1.")
        cls.prefix = f"FN{uuid4().hex[:10].upper()}"

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "engine", None) is not None:
            cls.engine.dispose()

    @contextmanager
    def transaction(self):
        connection = self.engine.connect()
        transaction = connection.begin()
        session = Session(bind=connection, autoflush=False, expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()
            connection.close()

    def _student(self, session: Session, tag: str) -> int:
        carne = f"{self.prefix}{tag}"
        session.execute(text(
            "INSERT INTO ESTUDIANTE "
            "(carne, dpi, nombres, apellidos, correo_institucional) "
            "VALUES (:carne, :dpi, :nombres, :apellidos, :correo)"
        ), {
            "carne": carne,
            "dpi": f"{uuid4().int % 10**13:013d}",
            "nombres": "Financiero",
            "apellidos": tag,
            "correo": f"{carne.lower()}@example.test",
        })
        return session.execute(text(
            "SELECT id_estudiante FROM ESTUDIANTE WHERE carne = :carne"
        ), {"carne": carne}).scalar_one()

    def _section_with_reprobados(
        self, session: Session, tag: str, reprobados: int, cerrada: bool
    ) -> str:
        """Crea curso+sección+acta conforme a los triggers del DDL.

        trg_acta_cierre_definitivo exige que el acta se cree ABIERTA (-20009) y
        que, para pasar a CERRADA, las ponderaciones de la sección sumen
        exactamente 100 (-20012) y exista un DETALLE_ACTA por cada asignación
        no anulada (-20013). trg_actividad_total_pondera prohíbe superar 100
        durante el mantenimiento de actividades.
        """
        course_code = f"{self.prefix}{tag}"
        session.execute(text(
            "INSERT INTO CURSO "
            "(codigo, nombre, creditos, horas_teoricas, horas_practicas) "
            "VALUES (:codigo, :nombre, 3, 3, 0)"
        ), {"codigo": course_code, "nombre": f"Curso {course_code}"})
        course_id = session.execute(text(
            "SELECT id_curso FROM CURSO WHERE codigo = :codigo"
        ), {"codigo": course_code}).scalar_one()
        cycle = f"Z{uuid4().hex[:5].upper()}"
        session.execute(text(
            "INSERT INTO PERIODO_ACADEMICO "
            "(anio, ciclo, fecha_inicio, fecha_fin, estado) "
            "VALUES (2026, :ciclo, DATE '2026-01-01', DATE '2026-12-31', 'ACTIVO')"
        ), {"ciclo": cycle})
        period_id = session.execute(text(
            "SELECT id_periodo FROM PERIODO_ACADEMICO WHERE ciclo = :ciclo"
        ), {"ciclo": cycle}).scalar_one()
        session.execute(text(
            "INSERT INTO SECCION "
            "(id_curso, id_periodo, codigo, modalidad, cupo_maximo, "
            "cupo_disponible, estado) "
            "VALUES (:curso, :periodo, :codigo, 'PRESENCIAL', 30, 30, 'PLANIFICADA')"
        ), {"curso": course_id, "periodo": period_id, "codigo": f"{course_code}S"})
        section_id = session.execute(text(
            "SELECT id_seccion FROM SECCION WHERE codigo = :codigo"
        ), {"codigo": f"{course_code}S"}).scalar_one()
        # Actividad de 100 puntos: cumple la igualdad exacta que el cierre del
        # acta verifica y no supera el techo de 100 durante la inserción.
        session.execute(text(
            "INSERT INTO ACTIVIDAD_EVALUATIVA "
            "(id_seccion, tipo, nombre, ponderacion, fecha_entrega) "
            "VALUES (:seccion, 'EXAMEN_PARCIAL', 'Examen general', 100, "
            " TIMESTAMP '2026-12-01 10:00:00')"
        ), {"seccion": section_id})
        activity_id = session.execute(text(
            "SELECT id_actividad FROM ACTIVIDAD_EVALUATIVA "
            "WHERE id_seccion = :seccion"
        ), {"seccion": section_id}).scalar_one()
        # El acta nace siempre ABIERTA: insertarla CERRADA viola -20009.
        session.execute(text(
            "INSERT INTO ACTA_SECCION (id_seccion, estado) "
            "VALUES (:seccion, 'ABIERTA')"
        ), {"seccion": section_id})
        acta_id = session.execute(text(
            "SELECT id_acta FROM ACTA_SECCION WHERE id_seccion = :seccion"
        ), {"seccion": section_id}).scalar_one()
        for index in range(reprobados):
            student_id = self._student(session, f"{tag}E{index}")
            session.execute(text(
                "INSERT INTO INTENTO_ASIGNACION "
                "(id_estudiante, id_seccion, fecha_hora, resultado) "
                "VALUES (:estudiante, :seccion, SYSTIMESTAMP, 'ACEPTADO')"
            ), {"estudiante": student_id, "seccion": section_id})
            attempt_id = session.execute(text(
                "SELECT id_intento FROM INTENTO_ASIGNACION "
                "WHERE id_estudiante = :estudiante AND id_seccion = :seccion"
            ), {"estudiante": student_id, "seccion": section_id}).scalar_one()
            session.execute(text(
                "INSERT INTO ASIGNACION "
                "(id_estudiante, id_seccion, id_intento, fecha_asignacion, estado) "
                "VALUES (:estudiante, :seccion, :intento, SYSTIMESTAMP, 'ACTIVA')"
            ), {
                "estudiante": student_id, "seccion": section_id, "intento": attempt_id
            })
            assignment_id = session.execute(text(
                "SELECT id_asignacion FROM ASIGNACION WHERE id_intento = :intento"
            ), {"intento": attempt_id}).scalar_one()
            # Nota 40/100 coherente con REPROBADO (mínimo oficial 61); el acta
            # sigue ABIERTA, por eso trg_nota_bloqueo_acta permite el registro.
            session.execute(text(
                "INSERT INTO NOTA_ACTIVIDAD "
                "(id_asignacion, id_actividad, nota_obtenida) "
                "VALUES (:asignacion, :actividad, 40)"
            ), {"asignacion": assignment_id, "actividad": activity_id})
            # estado_resultado lo deriva trg_detalle_valida_contexto: con nota 40
            # (< 61) el resultado es REPROBADO aunque la asistencia sea 90 (>= 80).
            session.execute(text(
                "INSERT INTO DETALLE_ACTA "
                "(id_asignacion, id_acta, nota_final, porcentaje_asistencia) "
                "VALUES (:asignacion, :acta, 40, 90)"
            ), {"asignacion": assignment_id, "acta": acta_id})
        estados = session.execute(text(
            "SELECT DISTINCT estado_resultado FROM DETALLE_ACTA WHERE id_acta = :acta"
        ), {"acta": acta_id}).scalars().all()
        self.assertEqual(estados, ["REPROBADO"])
        if cerrada:
            # El cierre valida ponderaciones = 100 y detalle por asignación.
            session.execute(text(
                "UPDATE ACTA_SECCION SET estado = 'CERRADA' WHERE id_acta = :acta"
            ), {"acta": acta_id})
            self.assertEqual(session.execute(text(
                "SELECT estado FROM ACTA_SECCION WHERE id_acta = :acta"
            ), {"acta": acta_id}).scalar_one(), "CERRADA")
        return course_code

    # ------------------------------------------------------------------
    # Cuotas
    # ------------------------------------------------------------------
    def test_cuota_lifecycle_uniques_and_validation(self):
        with self.transaction() as session:
            student_id = self._student(session, "CU")
            # Fechas calculadas en tiempo de ejecución: la verificación de
            # es_vencida no depende del calendario de quien ejecute la suite.
            hoy = date.today()
            fecha_futura = (hoy + timedelta(days=30)).isoformat()
            fecha_pasada = (hoy - timedelta(days=30)).isoformat()
            periodo_vencido = f"{hoy.year - 5}-01"
            cuota_id = quota_service.create_cuota({
                "id_estudiante": student_id, "periodo_cobro": "2026-09",
                "monto": "500.00", "fecha_vencimiento": fecha_futura,
            }, db_session=session)
            self.assertIsNotNone(cuota_id)

            # Pre-chequeo del servicio: no llega al constraint, transacción intacta
            with self.assertRaisesRegex(ValueError, "Ya existe una cuota"):
                quota_service.create_cuota({
                    "id_estudiante": student_id, "periodo_cobro": "2026-09",
                    "monto": "100.00", "fecha_vencimiento": fecha_futura,
                }, db_session=session)
            with self.assertRaisesRegex(ValueError, "formato YYYY-MM"):
                quota_service.create_cuota({
                    "id_estudiante": student_id, "periodo_cobro": "2026-13",
                    "monto": "100.00", "fecha_vencimiento": fecha_futura,
                }, db_session=session)
            with self.assertRaisesRegex(ValueError, "mayor a cero"):
                quota_service.create_cuota({
                    "id_estudiante": student_id, "periodo_cobro": "2026-10",
                    "monto": "0", "fecha_vencimiento": fecha_futura,
                }, db_session=session)
            with self.assertRaisesRegex(ValueError, "no existe"):
                quota_service.create_cuota({
                    "id_estudiante": 999999, "periodo_cobro": "2026-10",
                    "monto": "100.00", "fecha_vencimiento": fecha_futura,
                }, db_session=session)

            cuota = quota_service.get_cuota(cuota_id, db_session=session)
            self.assertEqual(cuota.estado, "PENDIENTE")
            self.assertEqual(Decimal(str(cuota.monto)), Decimal("500"))

            quota_service.update_cuota(cuota_id, {
                "periodo_cobro": "2026-09", "monto": "750.00",
                "fecha_vencimiento": fecha_futura,
            }, db_session=session)
            cuota = quota_service.get_cuota(cuota_id, db_session=session)
            self.assertEqual(Decimal(str(cuota.monto)), Decimal("750"))

            # Verificación real de es_vencida en ambos sentidos, con fechas relativas
            cuota_vencida_id = quota_service.create_cuota({
                "id_estudiante": student_id, "periodo_cobro": periodo_vencido,
                "monto": "100.00", "fecha_vencimiento": fecha_pasada,
            }, db_session=session)
            filas = {
                fila["periodo_cobro"]: fila
                for fila in quota_service.list_cuotas(
                    id_estudiante=student_id, db_session=session
                )
            }
            self.assertEqual(len(filas), 2)
            self.assertFalse(filas["2026-09"]["es_vencida"])
            self.assertTrue(filas[periodo_vencido]["es_vencida"])

            # Anulación y bloqueos posteriores
            quota_service.anular_cuota(cuota_id, db_session=session)
            with self.assertRaisesRegex(ValueError, "Solo cuotas pendientes"):
                quota_service.anular_cuota(cuota_id, db_session=session)
            with self.assertRaisesRegex(ValueError, "anulada"):
                payment_service.register_pago(cuota_id, {
                    "monto": "100.00", "referencia": f"{self.prefix}PAGO-ANUL",
                    "medio": "EFECTIVO",
                }, db_session=session)
            # La eliminación es dirigida: borra únicamente la cuota indicada.
            quota_service.delete_cuota(cuota_id, db_session=session)
            with self.assertRaisesRegex(ValueError, "no existe"):
                quota_service.get_cuota(cuota_id, db_session=session)
            restantes = quota_service.list_cuotas(
                id_estudiante=student_id, db_session=session
            )
            self.assertEqual(
                [fila["id_cuota"] for fila in restantes], [cuota_vencida_id]
            )
            self.assertTrue(restantes[0]["es_vencida"])

    # ------------------------------------------------------------------
    # Pagos
    # ------------------------------------------------------------------
    def test_pago_partial_validation_and_saldado(self):
        with self.transaction() as session:
            student_id = self._student(session, "PG")
            cuota_id = quota_service.create_cuota({
                "id_estudiante": student_id, "periodo_cobro": "2026-09",
                "monto": "500.00", "fecha_vencimiento": "2026-09-30",
            }, db_session=session)

            payment_service.register_pago(cuota_id, {
                "monto": "200.00", "referencia": f"{self.prefix}REF-1",
                "medio": "EFECTIVO",
            }, db_session=session)
            cuota = quota_service.get_cuota(cuota_id, db_session=session)
            self.assertEqual(cuota.estado, "PENDIENTE")

            with self.assertRaisesRegex(ValueError, "excede el saldo"):
                payment_service.register_pago(cuota_id, {
                    "monto": "400.00", "referencia": f"{self.prefix}REF-2",
                    "medio": "TARJETA",
                }, db_session=session)
            with self.assertRaisesRegex(ValueError, "mayor a cero"):
                payment_service.register_pago(cuota_id, {
                    "monto": "0", "referencia": f"{self.prefix}REF-3",
                    "medio": "TARJETA",
                }, db_session=session)
            with self.assertRaisesRegex(ValueError, "no está permitido"):
                payment_service.register_pago(cuota_id, {
                    "monto": "50.00", "referencia": f"{self.prefix}REF-4",
                    "medio": "BITCOIN",
                }, db_session=session)
            with self.assertRaisesRegex(ValueError, "ya existe"):
                payment_service.register_pago(cuota_id, {
                    "monto": "50.00", "referencia": f"{self.prefix}REF-1",
                    "medio": "DEPOSITO",
                }, db_session=session)

            # Pago final: la cuota pasa a PAGADA en la misma transacción
            payment_service.register_pago(cuota_id, {
                "monto": "300.00", "referencia": f"{self.prefix}REF-5",
                "medio": "TRANSFERENCIA",
            }, db_session=session)
            cuota = quota_service.get_cuota(cuota_id, db_session=session)
            self.assertEqual(cuota.estado, "PAGADA")
            with self.assertRaisesRegex(ValueError, "saldada"):
                payment_service.register_pago(cuota_id, {
                    "monto": "1.00", "referencia": f"{self.prefix}REF-6",
                    "medio": "EFECTIVO",
                }, db_session=session)
            with self.assertRaisesRegex(ValueError, "pagos registrados"):
                quota_service.delete_cuota(cuota_id, db_session=session)

            pagos = payment_service.list_pagos(id_cuota=cuota_id, db_session=session)
            self.assertEqual(len(pagos), 2)

    # ------------------------------------------------------------------
    # Solvencia derivada (sin tabla SOLVENCIA)
    # ------------------------------------------------------------------
    def test_solvencia_contract_on_oracle(self):
        with self.transaction() as session:
            # Sin cuotas → SOLVENTE
            limpio = self._student(session, "S0")
            s0 = solvencia_service.get_solvencia_estudiante(
                limpio, db_session=session
            )
            self.assertEqual(s0["estado_solvencia"], "SOLVENTE")
            self.assertEqual(s0["total_cuotas"], 0)

            # Vencida con pago parcial → INSOLVENTE
            deudor = self._student(session, "S1")
            cuota_id = quota_service.create_cuota({
                "id_estudiante": deudor, "periodo_cobro": "2020-01",
                "monto": "500.00", "fecha_vencimiento": "2020-01-31",
            }, db_session=session)
            payment_service.register_pago(cuota_id, {
                "monto": "200.00", "referencia": f"{self.prefix}SOLV-1",
                "medio": "EFECTIVO",
            }, db_session=session)
            s1 = solvencia_service.get_solvencia_estudiante(deudor, db_session=session)
            self.assertEqual(s1["estado_solvencia"], "INSOLVENTE")
            self.assertEqual(s1["deuda_vencida"], Decimal("300"))
            self.assertEqual(s1["saldo_pendiente"], Decimal("300"))
            self.assertEqual(s1["cuotas_vencidas_count"], 1)

            # Totalmente pagada → SOLVENTE
            payment_service.register_pago(cuota_id, {
                "monto": "300.00", "referencia": f"{self.prefix}SOLV-2",
                "medio": "EFECTIVO",
            }, db_session=session)
            s1 = solvencia_service.get_solvencia_estudiante(deudor, db_session=session)
            self.assertEqual(s1["estado_solvencia"], "SOLVENTE")
            self.assertEqual(s1["saldo_pendiente"], Decimal("0"))

            # Cuota vencida anulada queda fuera del cálculo → SOLVENTE
            anulado = self._student(session, "S2")
            cuota_2 = quota_service.create_cuota({
                "id_estudiante": anulado, "periodo_cobro": "2020-02",
                "monto": "900.00", "fecha_vencimiento": "2020-02-28",
            }, db_session=session)
            quota_service.anular_cuota(cuota_2, db_session=session)
            s2 = solvencia_service.get_solvencia_estudiante(anulado, db_session=session)
            self.assertEqual(s2["estado_solvencia"], "SOLVENTE")
            self.assertEqual(s2["total_cuotas"], 0)
            self.assertEqual(s2["deuda_vencida"], Decimal("0"))

    # ------------------------------------------------------------------
    # Certificaciones
    # ------------------------------------------------------------------
    def test_certificacion_lifecycle_on_oracle(self):
        with self.transaction() as session:
            student_id = self._student(session, "CE")
            with self.assertRaisesRegex(ValueError, "obligatorio"):
                certification_service.create_certificacion(
                    student_id, {"tipo": "  "}, db_session=session
                )
            cert_id = certification_service.create_certificacion(
                student_id, {"tipo": "NOTA DE ESTUDIO"}, db_session=session
            )
            cert = certification_service.get_certificacion(cert_id, db_session=session)
            self.assertEqual(cert.estado, "EMITIDA")
            self.assertEqual(cert.tipo, "NOTA DE ESTUDIO")
            self.assertTrue(cert.codigo_verificacion.startswith("CERT-"))
            self.assertTrue(cert.token_qr.startswith("EG-CERT-"))

            certification_service.anular_certificacion(cert_id, db_session=session)
            cert = certification_service.get_certificacion(cert_id, db_session=session)
            self.assertEqual(cert.estado, "ANULADA")
            with self.assertRaisesRegex(ValueError, "emitidas"):
                certification_service.anular_certificacion(
                    cert_id, db_session=session
                )

            emitidas = certification_service.list_certificaciones(
                estado="EMITIDA", db_session=session
            )
            self.assertTrue(all(f["estado"] == "EMITIDA" for f in emitidas))
            with self.assertRaisesRegex(ValueError, "no es válido"):
                certification_service.list_certificaciones(
                    estado="VIGENTE", db_session=session
                )

    # ------------------------------------------------------------------
    # Consulta 9 (FETCH FIRST funciona nativamente en Oracle)
    # ------------------------------------------------------------------
    def test_query_9_controlled_top_on_oracle(self):
        """Top 5 con seis cursos cerrados (6..1 reprobados) más un acta abierta (9).

        El SQL oficial no filtra por estudiante ni período: si EDUCA_TEST tuviera
        reprobados comprometidos más fuertes, el ranking controlado fallaría de
        forma visible (contaminación de datos), que es el comportamiento deseado.
        """
        with self.transaction() as session:
            counts = {"A": 6, "B": 5, "C": 4, "D": 3, "E": 2, "F": 1}
            codes = {
                tag: self._section_with_reprobados(
                    session, tag, reprobados=n, cerrada=True
                )
                for tag, n in counts.items()
            }
            code_abierta = self._section_with_reprobados(
                session, "G", reprobados=9, cerrada=False
            )

            rows = report_service.top_reproved_courses(db_session=session)

            # FETCH FIRST 5 ROWS ONLY: exactamente cinco resultados.
            self.assertEqual(len(rows), 5)
            # Aliases reales del SQL oficial (sin comillas → mayúsculas en Oracle).
            for row in rows:
                self.assertEqual(
                    set(row.keys()),
                    {
                        "POSICION", "CODIGO_CURSO",
                        "NOMBRE_CURSO", "TOTAL_REPROBACIONES",
                    },
                )
            # Orden descendente por reprobaciones; el sexto curso (1) y el acta
            # abierta (9) quedan fuera aunque su conteo la pondría primera.
            self.assertEqual(
                [str(row["CODIGO_CURSO"]) for row in rows],
                [codes["A"], codes["B"], codes["C"], codes["D"], codes["E"]],
            )
            self.assertEqual(
                [int(row["TOTAL_REPROBACIONES"]) for row in rows],
                [6, 5, 4, 3, 2],
            )
            self.assertEqual([int(row["POSICION"]) for row in rows], [1, 2, 3, 4, 5])
            codigos_visibles = [str(row["CODIGO_CURSO"]) for row in rows]
            self.assertNotIn(code_abierta, codigos_visibles)
            self.assertNotIn(codes["F"], codigos_visibles)
            # Tipos oficiales: posicion/total numéricos, texto = datos del curso.
            for row, tag in zip(rows, "ABCDE"):
                self.assertIsInstance(row["POSICION"], int)
                self.assertIsInstance(row["TOTAL_REPROBACIONES"], int)
                self.assertIsInstance(row["NOMBRE_CURSO"], str)
                self.assertIsInstance(row["CODIGO_CURSO"], str)
                self.assertEqual(row["NOMBRE_CURSO"], f"Curso {codes[tag]}")


if __name__ == "__main__":
    unittest.main()
