"""Integración Oracle del cierre definitivo de actas (HU-EDU-05).

Comprueba las garantías que viven en la base de datos (triggers
``trg_acta_cierre_definitivo``, ``trg_detalle_bloqueo_acta``,
``trg_nota_bloqueo_acta`` y ``trg_detalle_valida_contexto``) contra el esquema
aislado ``EDUCA_TEST``. Nunca corre contra Oracle principal: exige
``RUN_ORACLE_INTEGRATION=1`` y credenciales ``TEST_DB_*`` apuntando a
``127.0.0.1:1522/FREEPDB1``. Cada prueba revierte su transacción.
"""

import os
import unittest
from contextlib import contextmanager
from datetime import date, datetime
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import DatabaseError
from sqlalchemy.orm import Session

from app.models.academic import Curso, Estudiante
from app.models.evaluation import (
    ActividadEvaluativa,
    ActaSeccion,
    DetalleActa,
    NotaActividad,
)
from app.models.operations import (
    Asignacion,
    IntentoAsignacion,
    PeriodoAcademico,
    Seccion,
)
from app.services import acta_service


class TestActaOracle(unittest.TestCase):
    """Garantías de base de datos sobre el cierre definitivo del acta."""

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
            raise unittest.SkipTest(
                "La conexión no pertenece a EDUCA_TEST/FREEPDB1."
            )
        cls.prefix = f"AC{uuid4().hex[:8].upper()}"
        cls._dpi_contador = 0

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

    @classmethod
    def _dpi_siguiente(cls):
        """DPI de 13 dígitos, único por corrida (restricción UQ_ESTUDIANTE_DPI)."""
        cls._dpi_contador += 1
        return f"9999{cls._dpi_contador:09d}"

    def _crear_seccion(self, session, ponderaciones=(60, 40), con_asignacion=True, sufijo=""):
        """Crea el contexto mínimo de una sección y devuelve sus identificadores."""
        curso = Curso(
            codigo=f"{self.prefix}C{sufijo}", nombre=f"Curso {self.prefix}", creditos=3,
            horas_teoricas=3, horas_practicas=0,
        )
        periodo = PeriodoAcademico(
            anio=2099, ciclo=f"{self.prefix}{sufijo}", fecha_inicio=date(2099, 1, 1),
            fecha_fin=date(2099, 6, 30), estado="ACTIVO",
        )
        session.add_all([curso, periodo])
        session.flush()

        seccion = Seccion(
            id_curso=curso.id_curso, id_periodo=periodo.id_periodo,
            codigo=f"{self.prefix}S{sufijo}", modalidad="PRESENCIAL",
            cupo_maximo=10, cupo_disponible=10, estado="ABIERTA",
        )
        session.add(seccion)
        session.flush()

        actividades = []
        for indice, ponderacion in enumerate(ponderaciones, start=1):
            actividad = ActividadEvaluativa(
                id_seccion=seccion.id_seccion, tipo="TAREA",
                nombre=f"Actividad {indice}", ponderacion=ponderacion,
                fecha_entrega=datetime(2099, 3, indice),
            )
            session.add(actividad)
            actividades.append(actividad)
        session.flush()

        if not con_asignacion:
            return {"seccion": seccion, "actividades": actividades}

        estudiante = Estudiante(
            carne=f"{self.prefix}E{sufijo}", dpi=self._dpi_siguiente(),
            nombres="Estudiante", apellidos=f"{self.prefix}",
            correo_institucional=f"{self.prefix.lower()}{sufijo.lower()}@example.com",
        )
        session.add(estudiante)
        session.flush()
        intento = IntentoAsignacion(
            id_estudiante=estudiante.id_estudiante, id_seccion=seccion.id_seccion,
            fecha_hora=datetime(2099, 1, 5), resultado="ACEPTADO",
        )
        session.add(intento)
        session.flush()
        asignacion = Asignacion(
            id_estudiante=estudiante.id_estudiante, id_seccion=seccion.id_seccion,
            id_intento=intento.id_intento, fecha_asignacion=datetime(2099, 1, 5),
            estado="ACTIVA",
        )
        session.add(asignacion)
        session.flush()
        return {
            "seccion": seccion,
            "actividades": actividades,
            "asignacion": asignacion,
        }

    def _crear_acta(self, session, contexto, estado="ABIERTA"):
        acta = ActaSeccion(
            id_seccion=contexto["seccion"].id_seccion, estado=estado,
            fecha_cierre=None,
        )
        session.add(acta)
        session.flush()
        return acta

    def _cerrar_en_base(self, session, acta):
        """Cierra el acta directamente en Oracle para disparar los triggers."""
        session.execute(
            text("UPDATE ACTA_SECCION SET estado = 'CERRADA', fecha_cierre = SYSTIMESTAMP "
                 "WHERE id_acta = :id_acta"),
            {"id_acta": acta.id_acta},
        )

    # --- Reglas de derivación del estado resultado -------------------------

    def test_trigger_deriva_el_estado_resultado_segun_61_y_80(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            acta = self._crear_acta(session, contexto)
            session.execute(
                text("INSERT INTO DETALLE_ACTA (id_asignacion, id_acta, nota_final, "
                     "porcentaje_asistencia, estado_resultado) "
                     "VALUES (:id_asignacion, :id_acta, 61, 80, 'REPROBADO')"),
                {
                    "id_asignacion": contexto["asignacion"].id_asignacion,
                    "id_acta": acta.id_acta,
                },
            )
            estado = session.execute(
                text("SELECT estado_resultado FROM DETALLE_ACTA WHERE id_asignacion = :id"),
                {"id": contexto["asignacion"].id_asignacion},
            ).scalar_one()
            self.assertEqual(estado, "APROBADO")

            session.execute(
                text("UPDATE DETALLE_ACTA SET nota_final = 60.99 "
                     "WHERE id_asignacion = :id"),
                {"id": contexto["asignacion"].id_asignacion},
            )
            estado = session.execute(
                text("SELECT estado_resultado FROM DETALLE_ACTA WHERE id_asignacion = :id"),
                {"id": contexto["asignacion"].id_asignacion},
            ).scalar_one()
            self.assertEqual(estado, "REPROBADO")

    def test_trigger_rechaza_detalle_de_otra_seccion(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            otra = self._crear_seccion(session, ponderaciones=(100,), sufijo="2")
            acta = self._crear_acta(session, contexto)
            with self.assertRaises(DatabaseError) as ctx:
                session.execute(
                    text("INSERT INTO DETALLE_ACTA (id_asignacion, id_acta, nota_final, "
                         "porcentaje_asistencia, estado_resultado) "
                         "VALUES (:id_asignacion, :id_acta, 70, 90, 'APROBADO')"),
                    {
                        "id_asignacion": otra["asignacion"].id_asignacion,
                        "id_acta": acta.id_acta,
                    },
                )
            self.assertIn("ORA-20006", str(ctx.exception))

    # --- Reglas del cierre definitivo ---------------------------------------

    def test_trigger_rechaza_crear_el_acta_ya_cerrada(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            with self.assertRaises(DatabaseError) as ctx:
                session.execute(
                    text("INSERT INTO ACTA_SECCION (id_seccion, estado, fecha_cierre) "
                         "VALUES (:id_seccion, 'CERRADA', SYSTIMESTAMP)"),
                    {"id_seccion": contexto["seccion"].id_seccion},
                )
            self.assertIn("ORA-20009", str(ctx.exception))

    def test_trigger_exige_ponderaciones_de_100_al_cerrar(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session, ponderaciones=(60,))
            acta = self._crear_acta(session, contexto)
            with self.assertRaises(DatabaseError) as ctx:
                self._cerrar_en_base(session, acta)
            self.assertIn("ORA-20012", str(ctx.exception))

    def test_trigger_exige_un_detalle_por_asignacion_no_anulada(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            acta = self._crear_acta(session, contexto)
            with self.assertRaises(DatabaseError) as ctx:
                self._cerrar_en_base(session, acta)
            self.assertIn("ORA-20013", str(ctx.exception))

    def test_trigger_bloquea_borrar_un_acta_cerrada(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            acta = self._crear_acta(session, contexto)
            session.execute(
                text("INSERT INTO DETALLE_ACTA (id_asignacion, id_acta, nota_final, "
                     "porcentaje_asistencia, estado_resultado) "
                     "VALUES (:id_asignacion, :id_acta, 70, 90, 'APROBADO')"),
                {
                    "id_asignacion": contexto["asignacion"].id_asignacion,
                    "id_acta": acta.id_acta,
                },
            )
            self._cerrar_en_base(session, acta)
            with self.assertRaises(DatabaseError) as ctx:
                session.execute(
                    text("DELETE FROM ACTA_SECCION WHERE id_acta = :id_acta"),
                    {"id_acta": acta.id_acta},
                )
            self.assertIn("ORA-20010", str(ctx.exception))

    def test_trigger_bloquea_reabrir_un_acta_cerrada(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            acta = self._crear_acta(session, contexto)
            session.execute(
                text("INSERT INTO DETALLE_ACTA (id_asignacion, id_acta, nota_final, "
                     "porcentaje_asistencia, estado_resultado) "
                     "VALUES (:id_asignacion, :id_acta, 70, 90, 'APROBADO')"),
                {
                    "id_asignacion": contexto["asignacion"].id_asignacion,
                    "id_acta": acta.id_acta,
                },
            )
            self._cerrar_en_base(session, acta)
            with self.assertRaises(DatabaseError) as ctx:
                session.execute(
                    text("UPDATE ACTA_SECCION SET estado = 'ABIERTA', fecha_cierre = NULL "
                         "WHERE id_acta = :id_acta"),
                    {"id_acta": acta.id_acta},
                )
            self.assertIn("ORA-20011", str(ctx.exception))

    def test_trigger_bloquea_modificar_el_detalle_tras_el_cierre(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            acta = self._crear_acta(session, contexto)
            session.execute(
                text("INSERT INTO DETALLE_ACTA (id_asignacion, id_acta, nota_final, "
                     "porcentaje_asistencia, estado_resultado) "
                     "VALUES (:id_asignacion, :id_acta, 70, 90, 'APROBADO')"),
                {
                    "id_asignacion": contexto["asignacion"].id_asignacion,
                    "id_acta": acta.id_acta,
                },
            )
            self._cerrar_en_base(session, acta)
            with self.assertRaises(DatabaseError) as ctx:
                session.execute(
                    text("UPDATE DETALLE_ACTA SET nota_final = 95 "
                         "WHERE id_asignacion = :id"),
                    {"id": contexto["asignacion"].id_asignacion},
                )
            self.assertIn("ORA-20008", str(ctx.exception))

    def test_trigger_bloquea_registrar_notas_tras_el_cierre(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            acta = self._crear_acta(session, contexto)
            session.execute(
                text("INSERT INTO DETALLE_ACTA (id_asignacion, id_acta, nota_final, "
                     "porcentaje_asistencia, estado_resultado) "
                     "VALUES (:id_asignacion, :id_acta, 70, 90, 'APROBADO')"),
                {
                    "id_asignacion": contexto["asignacion"].id_asignacion,
                    "id_acta": acta.id_acta,
                },
            )
            self._cerrar_en_base(session, acta)
            with self.assertRaises(DatabaseError) as ctx:
                session.execute(
                    text("INSERT INTO NOTA_ACTIVIDAD (id_asignacion, id_actividad, "
                         "nota_obtenida) VALUES (:id_asignacion, :id_actividad, 30)"),
                    {
                        "id_asignacion": contexto["asignacion"].id_asignacion,
                        "id_actividad": contexto["actividades"][0].id_actividad,
                    },
                )
            self.assertIn("ORA-20007", str(ctx.exception))

    # --- Servicio de aplicación contra Oracle real --------------------------

    def test_servicio_cierra_el_acta_valida_contra_oracle(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            acta_service.preparar_acta(
                contexto["seccion"].id_seccion, db_session=session
            )
            acta_service.guardar_detalle(
                contexto["asignacion"].id_asignacion, 88, 95, db_session=session
            )
            payload = acta_service.cerrar_acta(
                contexto["seccion"].id_seccion, db_session=session
            )
            self.assertEqual(payload["estado_acta"], "CERRADA")
            self.assertIsNotNone(payload["acta"]["fecha_cierre"])

            estado = session.execute(
                text("SELECT estado, fecha_cierre FROM ACTA_SECCION WHERE id_seccion = :id"),
                {"id": contexto["seccion"].id_seccion},
            ).one()
            self.assertEqual(estado[0], "CERRADA")
            self.assertIsNotNone(estado[1])

    def test_servicio_rechaza_cierre_con_ponderaciones_incompletas(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session, ponderaciones=(60,))
            acta_service.preparar_acta(
                contexto["seccion"].id_seccion, db_session=session
            )
            with self.assertRaises(ValueError) as ctx:
                acta_service.cerrar_acta(
                    contexto["seccion"].id_seccion, db_session=session
                )
            self.assertIn("100 puntos", str(ctx.exception))

    def test_servicio_rechaza_cierre_sin_detalles(self):
        with self.transaction() as session:
            contexto = self._crear_seccion(session)
            acta_service.preparar_acta(
                contexto["seccion"].id_seccion, db_session=session
            )
            with self.assertRaises(ValueError) as ctx:
                acta_service.cerrar_acta(
                    contexto["seccion"].id_seccion, db_session=session
                )
            self.assertIn("detalle", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
