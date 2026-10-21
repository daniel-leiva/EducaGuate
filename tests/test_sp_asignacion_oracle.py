"""Integración Oracle reversible de sp_ProcesarAsignacionEstudiante.

Suite de validación del procedimiento almacenado contra EDUCA_TEST, sin commits,
sin DDL, sin transacciones autónomas y sin conexiones independientes.

El procedimiento NO contiene COMMIT ni PRAGMA AUTONOMOUS_TRANSACTION y su único
ROLLBACK es parcial (ROLLBACK TO inicio_asignacion), por lo que toda su actividad
permanece dentro de la transacción del llamador y es revertida por el rollback
externo de cada prueba.

Cada prueba se ejecuta dentro de una transacción que SIEMPRE se revierte. Todo
dato temporal usa el prefijo único `SP<uuid>`: no se reutiliza ningún estudiante,
sección, curso, período ni id preexistente.

Esta suite reemplaza funcionalmente a `tests/test_sp_asignacion.py`, que no es
reversible (ver docstring de ese archivo y la documentación en
`database/procedures/README_SP_ASIGNACION.md`).

No se ejecuta por defecto: requiere RUN_ORACLE_INTEGRATION=1 y credenciales
TEST_DB_* apuntando exclusivamente a EDUCA_TEST en 127.0.0.1:1522/FREEPDB1.
"""

import os
import re
import unittest
from contextlib import contextmanager
from datetime import date
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session

PROCEDURE_NAME = "sp_ProcesarAsignacionEstudiante"
# ORA-04043 (objeto inexistente) y ORA-06550/PLS-00201 cubren el caso de que el
# procedimiento no esté instalado en EDUCA_TEST.
MISSING_PROCEDURE_CODES = ("ORA-04043", "ORA-06550", "PLS-00201")


class TestSpAsignacionOracle(unittest.TestCase):
    """Validación reversible del SP contra EDUCA_TEST; no se ejecuta por defecto."""

    @classmethod
    def setUpClass(cls):
        if os.environ.get("RUN_ORACLE_INTEGRATION") != "1":
            raise unittest.SkipTest(
                "Suite Oracle preparada, no ejecutada por defecto. "
                "Exportá RUN_ORACLE_INTEGRATION=1 para habilitarla."
            )
        required = (
            "TEST_DB_HOST",
            "TEST_DB_PORT",
            "TEST_DB_SERVICE",
            "TEST_DB_USER",
            "TEST_DB_PASSWORD",
        )
        missing = [name for name in required if not os.environ.get(name)]
        if missing:
            raise unittest.SkipTest(f"Faltan credenciales aisladas: {', '.join(missing)}")

        cls.host = os.environ["TEST_DB_HOST"]
        cls.port = os.environ["TEST_DB_PORT"]
        cls.service = os.environ["TEST_DB_SERVICE"]
        cls.user = os.environ["TEST_DB_USER"].upper()
        # Barrera dura: sólo EDUCA_TEST en el listener aislado. Nunca el oficial.
        if (cls.host, cls.port, cls.service, cls.user) != (
            "127.0.0.1",
            "1522",
            "FREEPDB1",
            "EDUCA_TEST",
        ):
            raise unittest.SkipTest(
                "La integración exige EDUCA_TEST en 127.0.0.1:1522/FREEPDB1."
            )

        cls.engine = create_engine(
            URL.create(
                "oracle+oracledb",
                username=cls.user,
                password=os.environ["TEST_DB_PASSWORD"],
                host=cls.host,
                port=int(cls.port),
                query={"service_name": cls.service},
            )
        )
        with cls.engine.connect() as connection:
            session_user, con_name = connection.execute(
                text(
                    "SELECT SYS_CONTEXT('USERENV', 'SESSION_USER'), "
                    "SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL"
                )
            ).one()
        if session_user != "EDUCA_TEST" or con_name != "FREEPDB1":
            cls.engine.dispose()
            raise unittest.SkipTest("La conexión no pertenece a EDUCA_TEST/FREEPDB1.")

        # Prefijo único y corto: SECCION.codigo y PERIODO_ACADEMICO.ciclo son
        # VARCHAR2(20); los códigos derivados deben caber con su tag y sufijo.
        cls.prefix = f"SP{uuid4().hex[:8].upper()}"
        cls.procedure_installed = cls._detect_procedure()
        if not cls.procedure_installed:
            # No se marca como omitido silencioso: se reporta explícitamente que
            # la integración queda PENDIENTE y no validada.
            print(
                "\n[PENDIENTE] El procedimiento "
                f"'{PROCEDURE_NAME}' no está instalado en EDUCA_TEST. "
                "La integración NO fue validada. Instalalo con autorización "
                "expresa (CREATE OR REPLACE PROCEDURE es DDL) y reintentá."
            )

    @classmethod
    def _detect_procedure(cls) -> bool:
        with cls.engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT COUNT(*) FROM USER_OBJECTS "
                    "WHERE object_name = :name AND object_type = 'PROCEDURE'"
                ),
                {"name": PROCEDURE_NAME.upper()},
            ).scalar_one()
            if not row:
                return False
            status = connection.execute(
                text(
                    "SELECT status FROM USER_OBJECTS "
                    "WHERE object_name = :name AND object_type = 'PROCEDURE'"
                ),
                {"name": PROCEDURE_NAME.upper()},
            ).scalar_one()
        if status != "VALID":
            print(
                f"\n[PENDIENTE] '{PROCEDURE_NAME}' existe pero está {status}. "
                "Recompilalo con autorización antes de validar."
            )
            return False
        return True

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "engine", None) is not None:
            cls.engine.dispose()

    def setUp(self):
        if not self.procedure_installed:
            self.skipTest(
                f"Integración PENDIENTE: '{PROCEDURE_NAME}' no está instalado/VALID "
                "en EDUCA_TEST (no es una validación exitosa)."
            )

    # ------------------------------------------------------------------ infra

    @contextmanager
    def transaction(self):
        """Transacción externa con rollback obligatorio y timeout anti-bloqueo."""
        connection = self.engine.connect()
        # El SP toma locks de fila con FOR UPDATE; el timeout evita esperas
        # indefinidas si otra sesión retiene la fila.
        connection.connection.dbapi_connection.call_timeout = 15000
        transaction = connection.begin()
        session = Session(bind=connection, autoflush=False, expire_on_commit=False)
        try:
            yield session
        finally:
            session.close()
            transaction.rollback()
            connection.close()

    def _call(self, session: Session, carne, seccion, anio, ciclo):
        """Invoca el SP con la firma exacta: 4 IN + 1 OUT VARCHAR2 (5 en total)."""
        raw = session.connection().connection.dbapi_connection
        cursor = raw.cursor()
        try:
            output = cursor.var(str)
            cursor.callproc(
                PROCEDURE_NAME, [carne, seccion, anio, ciclo, output]
            )
            value = output.getvalue()
        finally:
            cursor.close()
        if isinstance(value, (list, tuple)):
            value = value[0]
        return str(value)

    # ------------------------------------------------------------- fixtures

    def _fixture(
        self,
        session: Session,
        tag: str,
        *,
        cupo: int = 5,
        cupo_maximo: int = None,
        estado_seccion="ABIERTA",
        pensum: bool = True,
    ):
        """Crea curso+período+sección+estudiante propios, con prefijo único.

        Devuelve un dict con los identificadores y los valores de entrada del SP.
        Nada reutiliza datos preexistentes de EDUCA_TEST.

        Por defecto crea también un ESTUDIANTE_PENSUM ACTIVO, porque el SP valida
        el pensum en su paso 6 (SIN_PENSUM_ACTIVO) ANTES de prerrequisitos (7),
        traslape (8) y cupo (9). Sólo el escenario explícito de pensum ausente
        usa pensum=False.

        `cupo` es el `cupo_disponible` inicial. `cupo_maximo` se deriva de él
        salvo que se indique: la constraint `CK_SECCION_CUPO` exige
        `cupo_maximo > 0 AND cupo_disponible BETWEEN 0 AND cupo_maximo`, así que
        una sección "sin cupo" se modela con `cupo_maximo >= 1` y
        `cupo_disponible = 0` (el SP sólo lee `cupo_disponible`).
        """
        if cupo_maximo is None:
            cupo_maximo = max(cupo, 1)
        if cupo_maximo <= 0:
            raise ValueError("cupo_maximo debe ser > 0 (CK_SECCION_CUPO)")
        if not 0 <= cupo <= cupo_maximo:
            raise ValueError("cupo_disponible debe estar entre 0 y cupo_maximo")
        suffix = uuid4().hex[:4].upper()
        # course_code y section_code son VARCHAR2(20): prefijo(10)+tag(≤6)+sufijo(4).
        course_code = f"{self.prefix}{tag[:6]}{suffix}"
        section_code = f"{self.prefix}{tag[:6]}S{suffix[:3]}"
        cycle = f"{self.prefix}{tag[:4]}{suffix[:2]}"
        carne = f"{self.prefix}{tag}"

        session.execute(
            text(
                "INSERT INTO CURSO "
                "(codigo, nombre, creditos, horas_teoricas, horas_practicas) "
                "VALUES (:codigo, :nombre, 3, 3, 0)"
            ),
            {"codigo": course_code, "nombre": f"Curso {course_code}"},
        )
        course_id = session.execute(
            text("SELECT id_curso FROM CURSO WHERE codigo = :c"), {"c": course_code}
        ).scalar_one()

        session.execute(
            text(
                "INSERT INTO PERIODO_ACADEMICO "
                "(anio, ciclo, fecha_inicio, fecha_fin, estado) "
                "VALUES (2026, :ciclo, DATE '2026-01-01', DATE '2026-12-31', 'ACTIVO')"
            ),
            {"ciclo": cycle},
        )
        period_id = session.execute(
            text("SELECT id_periodo FROM PERIODO_ACADEMICO WHERE ciclo = :c"),
            {"c": cycle},
        ).scalar_one()

        session.execute(
            text(
                "INSERT INTO SECCION "
                "(id_curso, id_periodo, codigo, modalidad, cupo_maximo, "
                "cupo_disponible, estado) "
                "VALUES (:curso, :periodo, :codigo, 'PRESENCIAL', :max, :disp, :estado)"
            ),
            {
                "curso": course_id,
                "periodo": period_id,
                "codigo": section_code,
                "max": cupo_maximo,
                "disp": cupo,
                "estado": estado_seccion,
            },
        )
        section_id = session.execute(
            text("SELECT id_seccion FROM SECCION WHERE codigo = :c"),
            {"c": section_code},
        ).scalar_one()

        session.execute(
            text(
                "INSERT INTO ESTUDIANTE "
                "(carne, dpi, nombres, apellidos, correo_institucional) "
                "VALUES (:carne, :dpi, 'Prueba', :apellidos, :correo)"
            ),
            {
                "carne": carne,
                "dpi": f"{uuid4().int % 10**13:013d}",
                "apellidos": tag,
                "correo": f"{carne.lower()}@example.test",
            },
        )
        student_id = session.execute(
            text("SELECT id_estudiante FROM ESTUDIANTE WHERE carne = :carne"),
            {"carne": carne},
        ).scalar_one()

        fixture = {
            "curso": course_id,
            "periodo": period_id,
            "seccion": section_id,
            "estudiante": student_id,
            "carne": carne,
            "codigo_seccion": section_code,
            "anio": 2026,
            "ciclo": cycle,
            "pensum": None,
        }
        if pensum:
            fixture["pensum"] = self._add_pensum(session, fixture, curso=course_id)
        return fixture

    def _add_pensum(self, session: Session, fx: dict, *, curso: int | None = None) -> int:
        """Pensum VIGENTE + ESTUDIANTE_PENSUM ACTIVO para el estudiante creado.

        PENSUM exige (id_programa, version) único, anio_vigencia 2000..2100 y
        estado en ('VIGENTE','INACTIVO'). Se crea un programa propio para no
        depender de datos preexistentes.

        Si se pasa `curso`, además inscribe ese curso en PENSUM_CURSO, requisito
        de FK de PRERREQUISITO (id_pensum, id_curso) -> PENSUM_CURSO.
        """
        program_code = f"{self.prefix}{uuid4().hex[:4]}"
        session.execute(
            text(
                "INSERT INTO CARRERA_PROGRAMA (codigo, nombre, tipo, estado) "
                "VALUES (:codigo, :nombre, 'CURSO_LIBRE', 'ACTIVO')"
            ),
            {"codigo": program_code, "nombre": f"Programa {program_code}"},
        )
        program_id = session.execute(
            text("SELECT id_programa FROM CARRERA_PROGRAMA WHERE codigo = :c"),
            {"c": program_code},
        ).scalar_one()

        version = f"{self.prefix}{uuid4().hex[:4]}"
        session.execute(
            text(
                "INSERT INTO PENSUM (id_programa, version, anio_vigencia, estado) "
                "VALUES (:programa, :version, 2026, 'VIGENTE')"
            ),
            {"programa": program_id, "version": version},
        )
        pensum_id = session.execute(
            text("SELECT id_pensum FROM PENSUM WHERE version = :v"),
            {"v": version},
        ).scalar_one()
        session.execute(
            text(
                "INSERT INTO ESTUDIANTE_PENSUM (id_estudiante, id_pensum, estado) "
                "VALUES (:e, :p, 'ACTIVO')"
            ),
            {"e": fx["estudiante"], "p": pensum_id},
        )
        if curso is not None:
            session.execute(
                text(
                    "INSERT INTO PENSUM_CURSO "
                    "(id_pensum, id_curso, nivel_ciclo_sugerido, obligatorio) "
                    "VALUES (:p, :c, 1, 'S')"
                ),
                {"p": pensum_id, "c": curso},
            )
        return pensum_id

    def _counts(self, session: Session, fx: dict) -> tuple[int, int]:
        intentos = session.execute(
            text("SELECT COUNT(*) FROM INTENTO_ASIGNACION WHERE id_estudiante = :e"),
            {"e": fx["estudiante"]},
        ).scalar_one()
        asignaciones = session.execute(
            text("SELECT COUNT(*) FROM ASIGNACION WHERE id_estudiante = :e"),
            {"e": fx["estudiante"]},
        ).scalar_one()
        return intentos, asignaciones

    def _cupo(self, session: Session, fx: dict) -> int:
        return session.execute(
            text("SELECT cupo_disponible FROM SECCION WHERE id_seccion = :s"),
            {"s": fx["seccion"]},
        ).scalar_one()

    # ------------------------------------------------------- 1. asignación ok

    def test_01_successful_assignment_persists_within_transaction(self):
        with self.transaction() as session:
            fx = self._fixture(session, "OK")
            # El estudiante debe tener pensum ACTIVO para superar el paso 6.
            self.assertIsNotNone(fx["pensum"])
            self.assertEqual(
                session.execute(
                    text(
                        "SELECT estado FROM ESTUDIANTE_PENSUM "
                        "WHERE id_estudiante = :e"
                    ),
                    {"e": fx["estudiante"]},
                ).scalar_one(),
                "ACTIVO",
            )
            cupo_antes = self._cupo(session, fx)
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "EXITO")

            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual(intentos, 1)
            self.assertEqual(asignaciones, 1)
            # El SP decrementa el cupo exactamente una vez.
            self.assertEqual(self._cupo(session, fx), cupo_antes - 1)

    # ------------------------------------------- 2/3. inexistentes

    def test_02_nonexistent_student_is_reported_without_side_effects(self):
        with self.transaction() as session:
            fx = self._fixture(session, "NOEST")
            cupo_antes = self._cupo(session, fx)
            result = self._call(
                session, f"{self.prefix}NOEXISTE", fx["codigo_seccion"], 2026, fx["ciclo"]
            )
            self.assertEqual(result, "ESTUDIANTE_INEXISTENTE")
            self.assertEqual(self._cupo(session, fx), cupo_antes)

    def test_03_nonexistent_section_is_reported_without_side_effects(self):
        with self.transaction() as session:
            fx = self._fixture(session, "NOSEC")
            result = self._call(
                session, fx["carne"], f"{self.prefix}NOSECCION", 2026, fx["ciclo"]
            )
            self.assertEqual(result, "SECCION_INEXISTENTE")
            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual((intentos, asignaciones), (0, 0))

    def test_03b_nonexistent_period_is_reported(self):
        with self.transaction() as session:
            fx = self._fixture(session, "NOPER")
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], 2099, "INEXISTENTE"
            )
            self.assertEqual(result, "PERIODO_INEXISTENTE")

    # ------------------------------------------------------------- 4. sin cupo

    def test_04_no_capacity_records_rejected_attempt(self):
        with self.transaction() as session:
            fx = self._fixture(session, "CUPO", cupo=0)
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            # El contrato SÍ registra el intento rechazado: no se asume tabla vacía.
            self.assertEqual(result, "RECHAZADO: SIN_CUPO")
            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual(intentos, 1)
            self.assertEqual(asignaciones, 0)
            motivo = session.execute(
                text(
                    "SELECT motivo_rechazo FROM INTENTO_ASIGNACION "
                    "WHERE id_estudiante = :e"
                ),
                {"e": fx["estudiante"]},
            ).scalar_one()
            self.assertEqual(motivo, "SIN_CUPO")
            self.assertEqual(self._cupo(session, fx), 0)

    # ------------------------------------------------------- 5. duplicado

    def test_05_duplicate_assignment_is_rejected(self):
        with self.transaction() as session:
            fx = self._fixture(session, "DUP")
            first = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(first, "EXITO")
            cupo_tras_primera = self._cupo(session, fx)

            second = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(second, "DUPLICADO")
            # El duplicado no consume cupo ni genera un segundo intento.
            self.assertEqual(self._cupo(session, fx), cupo_tras_primera)
            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual(intentos, 1)
            self.assertEqual(asignaciones, 1)

    # ------------------------------------------------- 6. prerrequisitos

    def test_06_missing_prerequisite_is_rejected_when_declared(self):
        with self.transaction() as session:
            # _fixture ya crea el pensum ACTIVO y, con `curso=`, inscribe el
            # curso objetivo en PENSUM_CURSO (FK de PRERREQUISITO). No se crea
            # un segundo pensum: evita PENSUM_AMBIGUO por TOO_MANY_ROWS.
            fx = self._fixture(session, "PREREQ")
            pensum_id = fx["pensum"]
            # Prerrequisito que exige un curso que el estudiante nunca aprobó.
            # CURSO.codigo es VARCHAR2(20): se usa el prefijo+tag, más cortos.
            requerido_code = f"{self.prefix}REQ{uuid4().hex[:4].upper()}"
            session.execute(
                text(
                    "INSERT INTO CURSO "
                    "(codigo, nombre, creditos, horas_teoricas, horas_practicas) "
                    "VALUES (:c, 'Requerido', 3, 3, 0)"
                ),
                {"c": requerido_code},
            )
            curso_requerido = session.execute(
                text("SELECT id_curso FROM CURSO WHERE codigo = :c"),
                {"c": requerido_code},
            ).scalar_one()
            # El curso requerido también debe existir en el pensum (FK compuesta).
            session.execute(
                text(
                    "INSERT INTO PENSUM_CURSO (id_pensum, id_curso, nivel_ciclo_sugerido, obligatorio) "
                    "VALUES (:pensum, :curso, 1, 'S')"
                ),
                {"pensum": pensum_id, "curso": curso_requerido},
            )
            session.execute(
                text(
                    "INSERT INTO PRERREQUISITO "
                    "(id_pensum, id_curso_objetivo, id_curso_requerido) "
                    "VALUES (:p, :objetivo, :requerido)"
                ),
                {
                    "p": pensum_id,
                    "objetivo": fx["curso"],
                    "requerido": curso_requerido,
                },
            )

            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "RECHAZADO: FALTA_PRERREQUISITO")
            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual(intentos, 1)
            self.assertEqual(asignaciones, 0)

    def test_06b_missing_active_pensum_is_reported(self):
        """SIN_PENSUM_ACTIVO es un resultado oficial del paso 6 del SP.

        Se crea el estudiante sin ESTUDIANTE_PENSUM y se comprueba que el SP
        corta en el paso 6 antes de prerrequisitos, traslape y cupo.
        """
        with self.transaction() as session:
            fx = self._fixture(session, "SINPENS", pensum=False)
            self.assertIsNone(fx["pensum"])
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "SIN_PENSUM_ACTIVO")
            # El corte ocurre antes de crear intento o asignación.
            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual((intentos, asignaciones), (0, 0))
            # No consume cupo.
            self.assertEqual(self._cupo(session, fx), 5)

    def test_06c_inactive_pensum_is_not_accepted(self):
        """ESTUDIANTE_PENSUM debe estar ACTIVO; un vínculo no vigente no sirve.

        CK_EP_ESTADO sólo admite ACTIVO/FINALIZADO/CAMBIO_PENSUM/RETIRADO.
        """
        with self.transaction() as session:
            fx = self._fixture(session, "PENSINA")
            session.execute(
                text(
                    "UPDATE ESTUDIANTE_PENSUM SET estado = 'FINALIZADO' "
                    "WHERE id_estudiante = :e"
                ),
                {"e": fx["estudiante"]},
            )
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "SIN_PENSUM_ACTIVO")

    def test_06d_two_active_pensums_are_ambiguous(self):
        """Dos vínculos ACTIVOS producen PENSUM_AMBIGUO (TOO_MANY_ROWS)."""
        with self.transaction() as session:
            fx = self._fixture(session, "PENSAMB")
            self._add_pensum(session, fx)
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "PENSUM_AMBIGUO")

    # --------------------------------------------------- 7. insolvente

    def test_07_insolvent_student_is_rejected_when_debt_exists(self):
        with self.transaction() as session:
            fx = self._fixture(session, "DEUDA")
            session.execute(
                text(
                    "INSERT INTO CUOTA "
                    "(id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado) "
                    "VALUES (:e, '2026-01', 900, SYSDATE - 10, 'PENDIENTE')"
                ),
                {"e": fx["estudiante"]},
            )
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "RECHAZADO: INSOLVENTE")
            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual(intentos, 1)
            self.assertEqual(asignaciones, 0)
            motivo = session.execute(
                text(
                    "SELECT motivo_rechazo FROM INTENTO_ASIGNACION "
                    "WHERE id_estudiante = :e"
                ),
                {"e": fx["estudiante"]},
            ).scalar_one()
            self.assertEqual(motivo, "INSOLVENTE")

    def test_07b_fully_paid_debt_does_not_block_assignment(self):
        with self.transaction() as session:
            fx = self._fixture(session, "PAGADO")
            session.execute(
                text(
                    "INSERT INTO CUOTA "
                    "(id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado) "
                    "VALUES (:e, '2026-01', 900, SYSDATE - 10, 'PENDIENTE')"
                ),
                {"e": fx["estudiante"]},
            )
            cuota_id = session.execute(
                text("SELECT id_cuota FROM CUOTA WHERE id_estudiante = :e"),
                {"e": fx["estudiante"]},
            ).scalar_one()
            session.execute(
                text(
                    "INSERT INTO PAGO (id_cuota, monto, fecha, referencia, medio) "
                    "VALUES (:c, 900, SYSDATE, :ref, 'EFECTIVO')"
                ),
                {"c": cuota_id, "ref": f"{self.prefix}PAGO"},
            )
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "EXITO")

    # ------------------------------------------------------ 8. traslape

    def test_08_overlapping_schedule_is_rejected(self):
        with self.transaction() as session:
            fx_a = self._fixture(session, "TRASA")
            fx_b = self._fixture(session, "TRASB")
            # El traslape se evalúa sobre asignaciones ACTIVAS del estudiante en el
            # mismo período. B se reubica en el período de A ANTES de inscribir,
            # para que ambas asignaciones compartan período.
            session.execute(
                text("UPDATE SECCION SET id_periodo = :p WHERE id_seccion = :s"),
                {"p": fx_a["periodo"], "s": fx_b["seccion"]},
            )
            # HORARIO_SECCION exige formato HH24:MI (REGEXP_LIKE) y hora_inicio <
            # hora_fin. El SP compara los strings con < y >; el formato de ancho
            # fijo hace válida esa comparación lexicográfica.
            session.execute(
                text(
                    "INSERT INTO HORARIO_SECCION "
                    "(id_seccion, dia_semana, hora_inicio, hora_fin) "
                    "VALUES (:s, 'LUNES', '08:00', '10:00')"
                ),
                {"s": fx_a["seccion"]},
            )
            session.execute(
                text(
                    "INSERT INTO HORARIO_SECCION "
                    "(id_seccion, dia_semana, hora_inicio, hora_fin) "
                    "VALUES (:s, 'LUNES', '09:00', '11:00')"
                ),
                {"s": fx_b["seccion"]},
            )
            first = self._call(
                session, fx_a["carne"], fx_a["codigo_seccion"], fx_a["anio"], fx_a["ciclo"]
            )
            self.assertEqual(first, "EXITO")
            result = self._call(
                session, fx_a["carne"], fx_b["codigo_seccion"], fx_a["anio"], fx_a["ciclo"]
            )
            self.assertEqual(result, "RECHAZADO: TRASLAPE_HORARIO")
            _, asignaciones = self._counts(session, fx_a)
            self.assertEqual(asignaciones, 1)

    # ---------------------------------------- 9. sección/período no elegible

    def test_09_cancelled_section_is_not_eligible(self):
        with self.transaction() as session:
            fx = self._fixture(session, "NOCANC", estado_seccion="CANCELADA")
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "SECCION_NO_ELEGIBLE")
            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual((intentos, asignaciones), (0, 0))

    def test_09b_closed_period_is_not_eligible(self):
        with self.transaction() as session:
            fx = self._fixture(session, "PERCERR")
            session.execute(
                text("UPDATE PERIODO_ACADEMICO SET estado = 'CERRADO' WHERE id_periodo = :p"),
                {"p": fx["periodo"]},
            )
            result = self._call(
                session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
            )
            self.assertEqual(result, "PERIODO_NO_ELEGIBLE")
            intentos, asignaciones = self._counts(session, fx)
            self.assertEqual((intentos, asignaciones), (0, 0))

    # ------------------------------ 10/11. integridad y coherencia del resultado

    def test_10_assignment_and_attempt_are_consistent(self):
        """ASIGNACION ↔ INTENTO_ASIGNACION: vínculo, mismo estudiante/sección y ACEPTADO.

        El trigger trg_asig_valida_intento exige que la asignación apunte a un
        intento ACEPTADO del mismo estudiante y sección; un EXITO que lo violara
        habría fallado en el INSERT.
        """
        with self.transaction() as session:
            fx = self._fixture(session, "INTEG")
            self.assertEqual(
                self._call(
                    session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
                ),
                "EXITO",
            )
            row = session.execute(
                text(
                    "SELECT a.id_estudiante, a.id_seccion, a.estado, "
                    "       i.resultado, i.id_estudiante, i.id_seccion "
                    "FROM ASIGNACION a "
                    "JOIN INTENTO_ASIGNACION i ON i.id_intento = a.id_intento "
                    "WHERE a.id_estudiante = :e"
                ),
                {"e": fx["estudiante"]},
            ).one()
            self.assertEqual(row[0], fx["estudiante"])
            self.assertEqual(row[1], fx["seccion"])
            self.assertEqual(row[2], "ACTIVA")
            self.assertEqual(row[3], "ACEPTADO")
            self.assertEqual(row[4], fx["estudiante"])
            self.assertEqual(row[5], fx["seccion"])

            # El vínculo es exacto y único: exactamente un intento ACEPTADO y una
            # asignación, y la asignación apunta a ese intento.
            vinculo = session.execute(
                text(
                    "SELECT COUNT(*) FROM ASIGNACION a "
                    "JOIN INTENTO_ASIGNACION i ON i.id_intento = a.id_intento "
                    "WHERE a.id_estudiante = :e AND i.resultado = 'ACEPTADO' "
                    "  AND i.id_estudiante = a.id_estudiante "
                    "  AND i.id_seccion = a.id_seccion"
                ),
                {"e": fx["estudiante"]},
            ).scalar_one()
            self.assertEqual(vinculo, 1)

    def test_11_result_codes_match_documented_contract(self):
        """Cada código de retorno pertenece al conjunto oficial del procedimiento."""
        documented_ok = "EXITO"
        documented_rejections = {
            "RECHAZADO: INSOLVENTE",
            "RECHAZADO: FALTA_PRERREQUISITO",
            "RECHAZADO: TRASLAPE_HORARIO",
            "RECHAZADO: SIN_CUPO",
        }
        documented_others = {
            "ESTUDIANTE_INEXISTENTE",
            "PERIODO_INEXISTENTE",
            "PERIODO_NO_ELEGIBLE",
            "SECCION_INEXISTENTE",
            "SECCION_NO_ELEGIBLE",
            "DUPLICADO",
            "SIN_PENSUM_ACTIVO",
            "PENSUM_AMBIGUO",
        }
        allowed = {documented_ok} | documented_rejections | documented_others

        observed = set()
        with self.transaction() as session:
            ok = self._fixture(session, "COK")
            observed.add(
                self._call(session, ok["carne"], ok["codigo_seccion"], ok["anio"], ok["ciclo"])
            )
            noest = self._fixture(session, "CNOEST")
            observed.add(
                self._call(
                    session, f"{self.prefix}XX", noest["codigo_seccion"], 2026, noest["ciclo"]
                )
            )
            nocupo = self._fixture(session, "CNOCUPO", cupo=0)
            observed.add(
                self._call(
                    session, nocupo["carne"], nocupo["codigo_seccion"], 2026, nocupo["ciclo"]
                )
            )
            nop = self._fixture(session, "CNOPER")
            observed.add(
                self._call(session, nop["carne"], nop["codigo_seccion"], 2099, "NOPE")
            )
        for value in observed:
            self.assertIn(value, allowed, f"Código no documentado: {value!r}")

    # ------------------------------------------------------ 12. rollback total

    def test_12_rollback_inside_transaction_discards_every_change(self):
        """SAVEPOINT + rollback interno: ningún cambio sobrevive en la transacción.

        No abre conexiones independientes. Verifica, dentro de la misma
        transacción, que un rollback parcial descarta lo que el SP escribió y que
        el cupo vuelve a su valor previo.
        """
        with self.transaction() as session:
            fx = self._fixture(session, "RB")
            cupo_antes = self._cupo(session, fx)

            savepoint = session.begin_nested()
            self.assertEqual(
                self._call(
                    session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
                ),
                "EXITO",
            )
            # Dentro del savepoint los cambios son visibles.
            self.assertEqual(self._counts(session, fx), (1, 1))
            self.assertEqual(self._cupo(session, fx), cupo_antes - 1)

            # Rollback al savepoint: el SP no debe dejar rastro de este intento.
            savepoint.rollback()
            self.assertEqual(self._counts(session, fx), (0, 0))
            self.assertEqual(self._cupo(session, fx), cupo_antes)

    def test_12b_outer_transaction_rollback_leaves_no_residue(self):
        """El rollback externo revierte todo; se comprueba en una transacción nueva.

        La comprobación posterior usa el engine tras liberar la conexión de la
        prueba, sólo para verificar ausencia de residuos con el prefijo único.
        """
        with self.transaction() as session:
            fx = self._fixture(session, "RB2")
            self.assertEqual(
                self._call(
                    session, fx["carne"], fx["codigo_seccion"], fx["anio"], fx["ciclo"]
                ),
                "EXITO",
            )
            self.assertEqual(self._counts(session, fx), (1, 1))

        # Tras el rollback, ningún objeto creado con el prefijo único debe existir.
        with self.engine.connect() as check:
            for table, column in (
                ("ESTUDIANTE", "carne"),
                ("CURSO", "codigo"),
                ("SECCION", "codigo"),
            ):
                residuos = check.execute(
                    text(
                        f"SELECT COUNT(*) FROM {table} "
                        f"WHERE {column} LIKE :p"
                    ),
                    {"p": f"{self.prefix}%"},
                ).scalar_one()
                self.assertEqual(
                    residuos, 0, f"El rollback dejó residuos en {table}."
                )


if __name__ == "__main__":
    unittest.main()
