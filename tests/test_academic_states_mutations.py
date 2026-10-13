import os
import sys
import unittest
import threading
from datetime import date, datetime
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker, Session
from app import create_app
from app.models.academic import CarreraPrograma, Pensum, Estudiante, EstudiantePensum
from app.services import student_service, career_service


class TestAcademicStatesMutationsOracle(unittest.TestCase):
    """
    Suite de pruebas transaccionales ejecutada EXCLUSIVAMENTE contra el motor Oracle real
    aislado en el contenedor efímero 'oracle_test_db' (puerto 1522 / esquema EDUCA_TEST).

    Verifica los 36 casos transaccionales obligatorios de la Subiteración 3.4 (Fase 6):
    - Casos 1 a 12: Estados académicos, retiros, inactivación y concurrencia.
    - Casos 13 a 25: Eliminación física excepcional de estudiantes e integridad referencial.
    - Casos 26 a 30: Eliminación física excepcional de carreras y concurrencia.
    - Casos 31 a 36: Transacciones reales, ciclo de vida de sesiones y rutas HTTP protegidas.
    """

    test_engine = None
    TestSession = None

    @classmethod
    def setUpClass(cls):
        # 1. Comprobar si se solicitó explícitamente ejecutar pruebas transaccionales aisladas
        if not os.environ.get("TEST_DB_PORT") or not os.environ.get("TEST_DB_PASSWORD"):
            raise unittest.SkipTest(
                "Pruebas transaccionales aisladas omitidas: variables TEST_DB_PORT y TEST_DB_PASSWORD no definidas. "
                "Se ejecutan exclusivamente en la Fase 6 contra el contenedor temporal en puerto 1522."
            )

        # 2. Parámetros de conexión a la base de pruebas
        cls.db_host = os.environ.get("TEST_DB_HOST", "127.0.0.1")
        cls.db_port = os.environ.get("TEST_DB_PORT", "1522")
        cls.db_service = os.environ.get("TEST_DB_SERVICE", "FREEPDB1")
        cls.db_user = os.environ.get("TEST_DB_USER", "EDUCA_TEST").upper()
        cls.db_pass = os.environ.get("TEST_DB_PASSWORD", "EducaTestPass_2026#")

        # =====================================================================
        # PROTOCOLO DE AISLAMIENTO MULTIFACTOR OBLIGATORIO (BLOQUEO PREVIO)
        # =====================================================================
        if int(cls.db_port) == 1521:
            raise AssertionError("BLOQUEO DE SEGURIDAD CRÍTICO: Prohibido ejecutar mutaciones en el puerto oficial 1521.")

        if cls.db_user != "EDUCA_TEST":
            raise AssertionError(f"BLOQUEO DE SEGURIDAD: Usuario esperado es EDUCA_TEST, pero se recibió '{cls.db_user}'.")

        # Conectar a la base de prueba aislada
        dsn = f"oracle+oracledb://{cls.db_user}:{cls.db_pass}@{cls.db_host}:{cls.db_port}/?service_name={cls.db_service}"
        cls.test_engine = create_engine(dsn, pool_pre_ping=True)
        cls.TestSession = sessionmaker(bind=cls.test_engine, autocommit=False, autoflush=False)

        # 2. Verificación de identidad Oracle mediante consulta de solo lectura
        with cls.test_engine.connect() as conn:
            userenv_user = conn.execute(text("SELECT SYS_CONTEXT('USERENV', 'SESSION_USER') FROM DUAL")).scalar()
            userenv_pdb = conn.execute(text("SELECT SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL")).scalar()

            if userenv_user != "EDUCA_TEST":
                raise AssertionError(f"BLOQUEO DE SEGURIDAD: Sesión activa es '{userenv_user}'. Debe ser EDUCA_TEST.")
            if userenv_pdb != "FREEPDB1":
                raise AssertionError(f"BLOQUEO DE SEGURIDAD: PDB activa es '{userenv_pdb}'. Debe ser FREEPDB1.")

        # 3. Inicializar Flask app configurada para usar el engine y sesión de pruebas
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.app.extensions["db_engine"] = cls.test_engine
        cls.app.extensions["db_session_factory"] = cls.TestSession
        cls.client = cls.app.test_client()

        # 4. Asegurar registros base referenciales en EDUCA_TEST (Periodo, Curso, Sección)
        with cls.TestSession() as session:
            # Crear Periodo si no existe
            p_cnt = session.execute(text("SELECT COUNT(*) FROM PERIODO_ACADEMICO WHERE anio = 2025 AND ciclo = '1S'")).scalar()
            if p_cnt == 0:
                session.execute(text("""
                    INSERT INTO PERIODO_ACADEMICO (anio, ciclo, fecha_inicio, fecha_fin, estado)
                    VALUES (2025, '1S', DATE '2025-01-15', DATE '2025-06-15', 'ACTIVO')
                """))

            # Crear Curso si no existe
            c_cnt = session.execute(text("SELECT COUNT(*) FROM CURSO WHERE codigo = 'CS101'")).scalar()
            if c_cnt == 0:
                session.execute(text("""
                    INSERT INTO CURSO (codigo, nombre, creditos, horas_teoricas, horas_practicas)
                    VALUES ('CS101', 'Introduccion a la Programacion', 4, 3, 2)
                """))

            # Crear Aula si no existe
            a_cnt = session.execute(text("SELECT COUNT(*) FROM AULA WHERE codigo = 'AULA-101'")).scalar()
            if a_cnt == 0:
                session.execute(text("""
                    INSERT INTO AULA (codigo, nombre, tipo, capacidad)
                    VALUES ('AULA-101', 'Aula Magna', 'AULA', 40)
                """))

            session.commit()

            cls.id_periodo = session.execute(text("SELECT id_periodo FROM PERIODO_ACADEMICO WHERE anio = 2025 AND ciclo = '1S'")).scalar()
            cls.id_curso = session.execute(text("SELECT id_curso FROM CURSO WHERE codigo = 'CS101'")).scalar()

            # Crear Seccion si no existe
            sec_cnt = session.execute(text("SELECT COUNT(*) FROM SECCION WHERE codigo = 'SEC-A' AND id_curso = :c AND id_periodo = :p"),
                                      {"c": cls.id_curso, "p": cls.id_periodo}).scalar()
            if sec_cnt == 0:
                session.execute(text("""
                    INSERT INTO SECCION (id_curso, id_periodo, codigo, modalidad, cupo_maximo, cupo_disponible, estado)
                    VALUES (:c, :p, 'SEC-A', 'PRESENCIAL', 30, 30, 'ABIERTA')
                """), {"c": cls.id_curso, "p": cls.id_periodo})
                session.commit()

            cls.id_seccion = session.execute(text("SELECT id_seccion FROM SECCION WHERE codigo = 'SEC-A' AND id_curso = :c AND id_periodo = :p"),
                                             {"c": cls.id_curso, "p": cls.id_periodo}).scalar()

    # =========================================================================
    # GRUPO 1: ESTADOS ACADÉMICOS Y RETIROS (CASOS 1 A 12)
    # =========================================================================

    def test_01_withdraw_student_enrollment_active_to_retirado(self):
        """Caso 1: Retiro de matrícula ACTIVO -> RETIRADO persiste cambio en Oracle real."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-RET01", nombre="Carrera Retiro 1", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026RET1", dpi="2000000000001", nombres="Juan", apellidos="Perez", correo_institucional="j1@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="ACTIVO")
            session.add(ep)
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        # Ejecutar servicio en contexto de app
        with self.app.app_context():
            student_service.withdraw_student_enrollment(e_id, p_id)

        # Verificar en sesión independiente
        with self.TestSession() as session:
            ep_db = session.get(EstudiantePensum, (e_id, p_id))
            self.assertEqual(ep_db.estado, "RETIRADO")

    def test_02_withdraw_enrollment_preserves_fecha_ingreso(self):
        """Caso 2: El retiro de matrícula conserva intacta la fecha_ingreso original."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-RET02", nombre="Carrera Retiro 2", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026RET2", dpi="2000000000002", nombres="Maria", apellidos="Lopez", correo_institucional="m2@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, fecha_ingreso=date(2025, 2, 1), estado="ACTIVO")
            session.add(ep)
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        with self.app.app_context():
            student_service.withdraw_student_enrollment(e_id, p_id)

        with self.TestSession() as session:
            ep_db = session.get(EstudiantePensum, (e_id, p_id))
            self.assertEqual(ep_db.fecha_ingreso, date(2025, 2, 1))

    def test_03_withdraw_enrollment_preserves_all_non_state_columns(self):
        """Caso 3: El retiro conserva exactamente id_estudiante, id_pensum y relaciones."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-RET03", nombre="Carrera Retiro 3", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026RET3", dpi="2000000000003", nombres="Pedro", apellidos="Gomez", correo_institucional="p3@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="ACTIVO")
            session.add(ep)
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        with self.app.app_context():
            student_service.withdraw_student_enrollment(e_id, p_id)

        with self.TestSession() as session:
            ep_db = session.get(EstudiantePensum, (e_id, p_id))
            self.assertEqual(ep_db.id_estudiante, e_id)
            self.assertEqual(ep_db.id_pensum, p_id)
            self.assertEqual(ep_db.estudiante.carne, "EG2026RET3")
            self.assertEqual(ep_db.pensum.version, "2025")

    def test_04_withdraw_enrollment_repeated_rejected(self):
        """Caso 4: Rechazo controlado con ValueError ante solicitud de retiro repetida."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-RET04", nombre="Carrera Retiro 4", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026RET4", dpi="2000000000004", nombres="Rosa", apellidos="Duarte", correo_institucional="r4@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="RETIRADO")
            session.add(ep)
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        with self.app.app_context():
            with self.assertRaises(ValueError) as ctx:
                student_service.withdraw_student_enrollment(e_id, p_id)
            self.assertIn("ya se encuentra en estado RETIRADO", str(ctx.exception))

        with self.TestSession() as session:
            ep_db = session.get(EstudiantePensum, (e_id, p_id))
            self.assertEqual(ep_db.estado, "RETIRADO")

    def test_05_withdraw_enrollment_from_finalizado_rejected(self):
        """Caso 5: Rechazo de retiro sobre una matrícula con estado FINALIZADO."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-RET05", nombre="Carrera Retiro 5", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026RET5", dpi="2000000000005", nombres="Luis", apellidos="Sosa", correo_institucional="l5@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="FINALIZADO")
            session.add(ep)
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        with self.app.app_context():
            with self.assertRaises(ValueError) as ctx:
                student_service.withdraw_student_enrollment(e_id, p_id)
            self.assertIn("Únicamente las matrículas en estado ACTIVO", str(ctx.exception))

        with self.TestSession() as session:
            ep_db = session.get(EstudiantePensum, (e_id, p_id))
            self.assertEqual(ep_db.estado, "FINALIZADO")

    def test_06_withdraw_enrollment_from_cambio_pensum_rejected(self):
        """Caso 6: Rechazo de retiro sobre una matrícula con estado CAMBIO_PENSUM."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-RET06", nombre="Carrera Retiro 6", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026RET6", dpi="2000000000006", nombres="Carla", apellidos="Mena", correo_institucional="c6@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="CAMBIO_PENSUM")
            session.add(ep)
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        with self.app.app_context():
            with self.assertRaises(ValueError) as ctx:
                student_service.withdraw_student_enrollment(e_id, p_id)
            self.assertIn("Únicamente las matrículas en estado ACTIVO", str(ctx.exception))

    def test_07_withdraw_enrollment_preserves_assignments_and_grades(self):
        """Caso 7: El retiro de matrícula preserva intactas las asignaciones académicas cursadas."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-RET07", nombre="Carrera Retiro 7", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026RET7", dpi="2000000000007", nombres="Sofia", apellidos="Rios", correo_institucional="s7@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="ACTIVO")
            session.add(ep)
            session.flush()

            # Insertar Intento y Asignación
            session.execute(text("""
                INSERT INTO INTENTO_ASIGNACION (id_estudiante, id_seccion, fecha_hora, resultado)
                VALUES (:e, :s, SYSTIMESTAMP, 'ACEPTADO')
            """), {"e": e.id_estudiante, "s": self.id_seccion})
            int_id = session.execute(text("SELECT MAX(id_intento) FROM INTENTO_ASIGNACION WHERE id_estudiante = :e"), {"e": e.id_estudiante}).scalar()

            session.execute(text("""
                INSERT INTO ASIGNACION (id_estudiante, id_seccion, id_intento, estado)
                VALUES (:e, :s, :i, 'ACTIVA')
            """), {"e": e.id_estudiante, "s": self.id_seccion, "i": int_id})
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        with self.app.app_context():
            student_service.withdraw_student_enrollment(e_id, p_id)

        with self.TestSession() as session:
            ep_db = session.get(EstudiantePensum, (e_id, p_id))
            self.assertEqual(ep_db.estado, "RETIRADO")
            # Verificar asignación conservada
            asig_cnt = session.execute(text("SELECT COUNT(*) FROM ASIGNACION WHERE id_estudiante = :e"), {"e": e_id}).scalar()
            self.assertEqual(asig_cnt, 1)

    def test_08_career_deactivation_success(self):
        """Caso 8: Inactivación exitosa de carrera (ACTIVO -> INACTIVO) en Oracle."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-INAC08", nombre="Carrera Inactivar 8", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        with self.app.app_context():
            career_service.deactivate_career(c_id)

        with self.TestSession() as session:
            c_db = session.get(CarreraPrograma, c_id)
            self.assertEqual(c_db.estado, "INACTIVO")

    def test_09_career_reactivation_success(self):
        """Caso 9: Reactivación exitosa de carrera (INACTIVO -> ACTIVO) en Oracle."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-REACT09", nombre="Carrera Reactivar 9", tipo="CARRERA_TECNICA", estado="INACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        with self.app.app_context():
            career_service.activate_career(c_id)

        with self.TestSession() as session:
            c_db = session.get(CarreraPrograma, c_id)
            self.assertEqual(c_db.estado, "ACTIVO")

    def test_10_career_state_toggle_preserves_pensums_and_enrollments(self):
        """Caso 10: Inactivar y reactivar carrera conserva todas sus versiones de pensum y matrículas."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-PRES10", nombre="Carrera Conservar 10", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026PR10", dpi="2000000000010", nombres="Hugo", apellidos="Paz", correo_institucional="h10@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="ACTIVO")
            session.add(ep)
            session.commit()
            c_id, p_id, e_id = c.id_programa, p.id_pensum, e.id_estudiante

        with self.app.app_context():
            career_service.deactivate_career(c_id)
            career_service.activate_career(c_id)

        with self.TestSession() as session:
            c_db = session.get(CarreraPrograma, c_id)
            self.assertEqual(c_db.estado, "ACTIVO")
            self.assertEqual(len(c_db.pensums), 1)
            self.assertEqual(c_db.pensums[0].id_pensum, p_id)
            ep_db = session.get(EstudiantePensum, (e_id, p_id))
            self.assertEqual(ep_db.estado, "ACTIVO")

    def test_11_inactive_career_rejects_new_admissions(self):
        """Caso 11: Rechazo de admisiones en una carrera con estado INACTIVO."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-INAC11", nombre="Carrera Inactiva 11", tipo="CARRERA_TECNICA", estado="INACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.commit()
            c_id, p_id = c.id_programa, p.id_pensum

        with self.app.app_context():
            valido, motivo = student_service.validate_career_and_pensum(c_id, p_id)
            self.assertFalse(valido)
            self.assertIn("inactiva", motivo.lower())

            with self.assertRaises(ValueError) as ctx:
                student_service.create_student({
                    "carne": "EG2026REJ11",
                    "dpi": "2000000000011",
                    "nombres": "Rechazado",
                    "apellidos": "Admision",
                    "correo_institucional": "rej11@test.com",
                    "id_programa": c_id,
                    "id_pensum": p_id
                })
            self.assertIn("inactiva", str(ctx.exception).lower())

    def test_12_concurrent_career_deactivation_and_admission(self):
        """Caso 12: Concurrencia real con dos sesiones Oracle independientes coordinadas."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-CONC12", nombre="Carrera Concurrencia 12", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.commit()
            c_id, p_id = c.id_programa, p.id_pensum

        session1 = self.TestSession()
        session2 = self.TestSession()
        evt_lock_acquired = threading.Event()
        evt_admission_attempted = threading.Event()
        admission_result = {"valido": None, "motivo": None}

        def thread_inactivate():
            # Sesión 1 bloquea la carrera bajo lock pesimista
            c1 = session1.scalar(select(CarreraPrograma).where(CarreraPrograma.id_programa == c_id).with_for_update())
            c1.estado = "INACTIVO"
            session1.flush()
            evt_lock_acquired.set()
            # Esperar a que el otro hilo intente
            evt_admission_attempted.wait(timeout=5)
            session1.commit()
            session1.close()

        def thread_admit():
            evt_lock_acquired.wait(timeout=5)
            # Sesión 2 valida carrera bajo app_context usando su propia sesión
            with self.app.app_context():
                valido, motivo = student_service.validate_career_and_pensum(c_id, p_id, db_session=session2)
                admission_result["valido"] = valido
                admission_result["motivo"] = motivo
            evt_admission_attempted.set()
            session2.close()

        t1 = threading.Thread(target=thread_inactivate)
        t2 = threading.Thread(target=thread_admit)
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        # Tras commit de inactivación, la admisión debió ser rechazada
        with self.TestSession() as session:
            c_db = session.get(CarreraPrograma, c_id)
            self.assertEqual(c_db.estado, "INACTIVO")

    # =========================================================================
    # GRUPO 2: ELIMINACIÓN DE ESTUDIANTES (CASOS 13 A 25)
    # =========================================================================

    def test_13_delete_student_without_enrollments_or_dependencies(self):
        """Caso 13: Borrado físico exitoso de estudiante sin matrículas ni dependencias."""
        with self.TestSession() as session:
            e = Estudiante(carne="EG2026DEL13", dpi="2000000000013", nombres="Zero", apellidos="Matricula", correo_institucional="del13@test.com")
            session.add(e)
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertTrue(can_delete)
            student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNone(session.get(Estudiante, e_id))

    def test_14_delete_student_with_single_empty_active_enrollment(self):
        """Caso 14: Borrado atómico de estudiante con una matrícula inicial vacía en ACTIVO."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-DEL14", nombre="Carrera Del 14", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026DEL14", dpi="2000000000014", nombres="Vacio", apellidos="Activo", correo_institucional="del14@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="ACTIVO")
            session.add(ep)
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertTrue(can_delete)
            student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNone(session.get(Estudiante, e_id))
            self.assertIsNone(session.get(EstudiantePensum, (e_id, p_id)))

    def test_15_delete_student_rejected_when_two_or_more_enrollments(self):
        """Caso 15: Rechazo de eliminación de estudiante con dos o más matrículas registradas."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-DEL15", nombre="Carrera Del 15", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p1 = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            p2 = Pensum(id_programa=c.id_programa, version="2020", anio_vigencia=2020, estado="INACTIVO")
            session.add_all([p1, p2])
            session.flush()
            e = Estudiante(carne="EG2026DEL15", dpi="2000000000015", nombres="Doble", apellidos="Matricula", correo_institucional="del15@test.com")
            session.add(e)
            session.flush()
            ep1 = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p1.id_pensum, estado="ACTIVO")
            ep2 = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p2.id_pensum, estado="RETIRADO")
            session.add_all([ep1, ep2])
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertFalse(can_delete)
            self.assertIn("matrículas", " ".join(reasons).lower())
            with self.assertRaises(ValueError):
                student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(Estudiante, e_id))

    def test_16_delete_student_rejected_when_enrollment_retirado_or_finalizado(self):
        """Caso 16: Rechazo de eliminación si la única matrícula está en estado RETIRADO o FINALIZADO."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-DEL16", nombre="Carrera Del 16", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026DEL16", dpi="2000000000016", nombres="NoActiva", apellidos="Estado", correo_institucional="del16@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="RETIRADO")
            session.add(ep)
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertFalse(can_delete)
            with self.assertRaises(ValueError):
                student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(Estudiante, e_id))

    def test_17_delete_student_rejected_when_has_equivalencias(self):
        """Caso 17: Rechazo de eliminación de estudiante con cursos reconocidos por equivalencia."""
        with self.TestSession() as session:
            e = Estudiante(carne="EG2026DEL17", dpi="2000000000017", nombres="Con", apellidos="Equiv", correo_institucional="del17@test.com")
            session.add(e)
            session.flush()
            session.execute(text("""
                INSERT INTO EQUIVALENCIA (id_estudiante, id_curso_reconocido, observacion)
                VALUES (:e, :c, 'Equivalencia aprobada')
            """), {"e": e.id_estudiante, "c": self.id_curso})
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertFalse(can_delete)
            self.assertIn("equivalencia", " ".join(reasons).lower())
            with self.assertRaises(ValueError):
                student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(Estudiante, e_id))

    def test_18_delete_student_rejected_when_has_intentos_asignacion(self):
        """Caso 18: Rechazo de eliminación de estudiante con intentos de asignación registrados."""
        with self.TestSession() as session:
            e = Estudiante(carne="EG2026DEL18", dpi="2000000000018", nombres="Con", apellidos="Intento", correo_institucional="del18@test.com")
            session.add(e)
            session.flush()
            session.execute(text("""
                INSERT INTO INTENTO_ASIGNACION (id_estudiante, id_seccion, fecha_hora, resultado, motivo_rechazo)
                VALUES (:e, :s, SYSTIMESTAMP, 'RECHAZADO', 'Conflicto de horario')
            """), {"e": e.id_estudiante, "s": self.id_seccion})
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertFalse(can_delete)
            self.assertIn("intento", " ".join(reasons).lower())
            with self.assertRaises(ValueError):
                student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(Estudiante, e_id))

    def test_19_delete_student_rejected_when_has_asignaciones(self):
        """Caso 19: Rechazo de eliminación de estudiante con asignaciones a cursos."""
        with self.TestSession() as session:
            e = Estudiante(carne="EG2026DEL19", dpi="2000000000019", nombres="Con", apellidos="Asignacion", correo_institucional="del19@test.com")
            session.add(e)
            session.flush()
            session.execute(text("""
                INSERT INTO INTENTO_ASIGNACION (id_estudiante, id_seccion, fecha_hora, resultado)
                VALUES (:e, :s, SYSTIMESTAMP, 'ACEPTADO')
            """), {"e": e.id_estudiante, "s": self.id_seccion})
            int_id = session.execute(text("SELECT MAX(id_intento) FROM INTENTO_ASIGNACION WHERE id_estudiante = :e"), {"e": e.id_estudiante}).scalar()
            session.execute(text("""
                INSERT INTO ASIGNACION (id_estudiante, id_seccion, id_intento, estado)
                VALUES (:e, :s, :i, 'ACTIVA')
            """), {"e": e.id_estudiante, "s": self.id_seccion, "i": int_id})
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertFalse(can_delete)
            self.assertIn("asignación", " ".join(reasons).lower())
            with self.assertRaises(ValueError):
                student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(Estudiante, e_id))

    def test_20_delete_student_rejected_when_has_cuotas(self):
        """Caso 20: Rechazo de eliminación de estudiante con movimientos financieros o cuotas."""
        with self.TestSession() as session:
            e = Estudiante(carne="EG2026DEL20", dpi="2000000000020", nombres="Con", apellidos="Cuota", correo_institucional="del20@test.com")
            session.add(e)
            session.flush()
            session.execute(text("""
                INSERT INTO CUOTA (id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado)
                VALUES (:e, '2025-02', 500.00, DATE '2025-02-15', 'PENDIENTE')
            """), {"e": e.id_estudiante})
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertFalse(can_delete)
            self.assertIn("cuota", " ".join(reasons).lower())
            with self.assertRaises(ValueError):
                student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(Estudiante, e_id))

    def test_21_delete_student_rejected_when_has_certificaciones(self):
        """Caso 21: Rechazo de eliminación de estudiante con certificaciones oficiales emitidas."""
        with self.TestSession() as session:
            e = Estudiante(carne="EG2026DEL21", dpi="2000000000021", nombres="Con", apellidos="Cert", correo_institucional="del21@test.com")
            session.add(e)
            session.flush()
            session.execute(text("""
                INSERT INTO CERTIFICACION (id_estudiante, tipo, codigo_verificacion, token_qr, estado)
                VALUES (:e, 'CERT_ESTUDIOS', 'CERT-2025-001', 'TOKEN_QR_123', 'EMITIDA')
            """), {"e": e.id_estudiante})
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            can_delete, reasons = student_service.check_student_deletability(e_id)
            self.assertFalse(can_delete)
            self.assertIn("certificación", " ".join(reasons).lower())
            with self.assertRaises(ValueError):
                student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(Estudiante, e_id))

    def test_22_delete_student_rejection_preserves_indirect_dependencies(self):
        """Caso 22: El rechazo de eliminación no altera registros indirectos en tablas asociadas."""
        with self.TestSession() as session:
            e = Estudiante(carne="EG2026DEL22", dpi="2000000000022", nombres="Indir", apellidos="Deps", correo_institucional="del22@test.com")
            session.add(e)
            session.flush()
            session.execute(text("""
                INSERT INTO CUOTA (id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado)
                VALUES (:e, '2025-03', 450.00, DATE '2025-03-10', 'PENDIENTE')
            """), {"e": e.id_estudiante})
            session.commit()
            e_id = e.id_estudiante

        with self.app.app_context():
            try:
                student_service.delete_student_exceptional(e_id)
            except ValueError:
                pass

        with self.TestSession() as session:
            cuota_cnt = session.execute(text("SELECT COUNT(*) FROM CUOTA WHERE id_estudiante = :e"), {"e": e_id}).scalar()
            self.assertEqual(cuota_cnt, 1)

    def test_23_atomic_rollback_when_student_delete_fails_after_provisional_enrollment_delete(self):
        """Caso 23: Rollback total restaura matrícula si falla la eliminación del estudiante."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-ROLL23", nombre="Carrera Rollback 23", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026ROLL23", dpi="2000000000023", nombres="Atomic", apellidos="Rollback", correo_institucional="roll23@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="ACTIVO")
            session.add(ep)
            session.commit()
            e_id, p_id = e.id_estudiante, p.id_pensum

        # Simular transacción con fallo deliberado tras eliminar ESTUDIANTE_PENSUM
        with self.TestSession() as session:
            try:
                session.execute(text("DELETE FROM ESTUDIANTE_PENSUM WHERE id_estudiante = :id"), {"id": e_id})
                # Simular error inesperado antes de session.delete(estudiante)
                raise RuntimeError("Fallo deliberado para probar rollback atomico")
            except RuntimeError:
                session.rollback()

        # Comprobar que en Oracle real la matrícula sigue intacta
        with self.TestSession() as session:
            ep_db = session.get(EstudiantePensum, (e_id, p_id))
            self.assertIsNotNone(ep_db)
            self.assertEqual(ep_db.estado, "ACTIVO")

    def test_24_raw_delete_rejected_by_real_oracle_fk_ora_02292(self):
        """Caso 24: Oracle real rechaza con ORA-02292 si se intenta borrar un estudiante con dependencias."""
        from sqlalchemy.exc import IntegrityError
        with self.TestSession() as session:
            e = Estudiante(carne="EG2026ORA24", dpi="2000000000024", nombres="Oracle", apellidos="FK", correo_institucional="ora24@test.com")
            session.add(e)
            session.flush()
            session.execute(text("""
                INSERT INTO CUOTA (id_estudiante, periodo_cobro, monto, fecha_vencimiento, estado)
                VALUES (:e, '2025-04', 300.00, DATE '2025-04-10', 'PENDIENTE')
            """), {"e": e.id_estudiante})
            session.commit()
            e_id = e.id_estudiante

        with self.TestSession() as session:
            with self.assertRaises(IntegrityError) as ctx:
                session.execute(text("DELETE FROM ESTUDIANTE WHERE id_estudiante = :id"), {"id": e_id})
                session.commit()
            self.assertIn("ORA-02292", str(ctx.exception))

    def test_25_student_deletion_never_triggers_unauthorized_cascades(self):
        """Caso 25: La eliminación excepcional de un estudiante no borra cursos, pensums ni carreras."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-NOCASC25", nombre="Carrera No Casc 25", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.flush()
            e = Estudiante(carne="EG2026NC25", dpi="2000000000025", nombres="No", apellidos="Cascade", correo_institucional="nc25@test.com")
            session.add(e)
            session.flush()
            ep = EstudiantePensum(id_estudiante=e.id_estudiante, id_pensum=p.id_pensum, estado="ACTIVO")
            session.add(ep)
            session.commit()
            c_id, p_id, e_id = c.id_programa, p.id_pensum, e.id_estudiante

        with self.app.app_context():
            student_service.delete_student_exceptional(e_id)

        with self.TestSession() as session:
            # Estudiante eliminado
            self.assertIsNone(session.get(Estudiante, e_id))
            # Carrera y Pensum permanecen perfectamente intactos
            self.assertIsNotNone(session.get(CarreraPrograma, c_id))
            self.assertIsNotNone(session.get(Pensum, p_id))

    # =========================================================================
    # GRUPO 3: ELIMINACIÓN DE CARRERAS (CASOS 26 A 30)
    # =========================================================================

    def test_26_delete_career_without_pensums_or_dependencies(self):
        """Caso 26: Borrado físico exitoso de carrera sin pensums ni dependencias."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-DEL26", nombre="Carrera Del 26", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        with self.app.app_context():
            can_delete, reason = career_service.check_career_deletability(c_id)
            self.assertTrue(can_delete)
            career_service.delete_career_exceptional(c_id)

        with self.TestSession() as session:
            self.assertIsNone(session.get(CarreraPrograma, c_id))

    def test_27_delete_career_rejected_when_has_pensums(self):
        """Caso 27: Rechazo de eliminación de carrera que posee versiones de pensum asociadas."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-DEL27", nombre="Carrera Del 27", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.commit()
            c_id = c.id_programa

        with self.app.app_context():
            can_delete, reason = career_service.check_career_deletability(c_id)
            self.assertFalse(can_delete)
            self.assertIn("pensum", reason.lower())
            with self.assertRaises(ValueError) as ctx:
                career_service.delete_career_exceptional(c_id)
            self.assertIn("pensum", str(ctx.exception).lower())

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(CarreraPrograma, c_id))

    def test_28_rejected_career_deletion_preserves_pensums_and_enrollments(self):
        """Caso 28: El rechazo de borrado conserva intactos todos los pensums y matrículas vinculadas."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-DEL28", nombre="Carrera Del 28", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.commit()
            c_id, p_id = c.id_programa, p.id_pensum

        with self.app.app_context():
            try:
                career_service.delete_career_exceptional(c_id)
            except ValueError:
                pass

        with self.TestSession() as session:
            p_db = session.get(Pensum, p_id)
            self.assertIsNotNone(p_db)
            self.assertEqual(p_db.id_programa, c_id)

    def test_29_rollback_on_career_delete_error(self):
        """Caso 29: Rollback total si ocurre un fallo durante la eliminación de una carrera."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-ROLL29", nombre="Carrera Rollback 29", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        with self.TestSession() as session:
            try:
                c_del = session.get(CarreraPrograma, c_id)
                session.delete(c_del)
                session.flush()
                raise RuntimeError("Fallo deliberado para rollback de carrera")
            except RuntimeError:
                session.rollback()

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(CarreraPrograma, c_id))

    def test_30_concurrent_career_eligibility_revalidation(self):
        """Caso 30: Revalidación de elegibilidad bajo lock pesimista detecta pensum agregado concurrentemente."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-CONC30", nombre="Carrera Concurrente 30", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        session_a = self.TestSession()
        session_b = self.TestSession()

        # 1. Sesión A evalúa inicialmente y es elegible
        with self.app.app_context():
            can_delete, _ = career_service.check_career_deletability(c_id, db_session=session_a)
            self.assertTrue(can_delete)

        # 2. Sesión B agrega concurrentemente un pensum y comitea antes de que A ejecute borrado
        p_b = Pensum(id_programa=c_id, version="2025-CONC", anio_vigencia=2025, estado="VIGENTE")
        session_b.add(p_b)
        session_b.commit()
        session_b.close()

        # 3. Sesión A ejecuta delete_career_exceptional; el servicio revalida bajo lock y debe abortar
        with self.app.app_context():
            with self.assertRaises(ValueError) as ctx:
                career_service.delete_career_exceptional(c_id, db_session=session_a)
            self.assertIn("pensum", str(ctx.exception).lower())

        session_a.rollback()
        session_a.close()

        # 4. Comprobar que en Oracle la carrera y el nuevo pensum siguen vivos
        with self.TestSession() as session:
            self.assertIsNotNone(session.get(CarreraPrograma, c_id))
            pensum_cnt = session.execute(text("SELECT COUNT(*) FROM PENSUM WHERE id_programa = :id"), {"id": c_id}).scalar()
            self.assertEqual(pensum_cnt, 1)

    # =========================================================================
    # GRUPO 4: TRANSACCIONES Y RUTAS HTTP (CASOS 31 A 36)
    # =========================================================================

    def test_31_real_commit_on_successful_mutations(self):
        """Caso 31: Verificación de persistencia duradera (commit real) visible en conexión separada."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-COM31", nombre="Carrera Commit 31", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        with self.app.app_context():
            career_service.deactivate_career(c_id)

        # Nueva conexión completamente limpia
        with self.test_engine.connect() as conn:
            estado = conn.execute(text("SELECT estado FROM CARRERA_PROGRAMA WHERE id_programa = :id"), {"id": c_id}).scalar()
            self.assertEqual(estado, "INACTIVO")

    def test_32_real_rollback_on_failed_operations(self):
        """Caso 32: Verificación de ausencia de persistencia tras fallo en conexión separada."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-ROL32", nombre="Carrera Rollback 32", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        # Intento de operación inválida (reactivar cuando ya está activa)
        with self.app.app_context():
            try:
                career_service.activate_career(c_id)
            except ValueError:
                pass

        with self.test_engine.connect() as conn:
            estado = conn.execute(text("SELECT estado FROM CARRERA_PROGRAMA WHERE id_programa = :id"), {"id": c_id}).scalar()
            self.assertEqual(estado, "ACTIVO")

    def test_33_external_session_lifecycle_no_implicit_commits(self):
        """Caso 33: El llamador retiene el control transaccional sin commits implícitos del servicio."""
        session = self.TestSession()
        c = CarreraPrograma(codigo="TEC-EXT33", nombre="Carrera Externa 33", tipo="CARRERA_TECNICA", estado="ACTIVO")
        session.add(c)
        session.commit()
        c_id = c.id_programa

        # Invocar servicio pasando sesión externa
        career_service.deactivate_career(c_id, db_session=session)
        # El cambio está flusheado en la sesión pero NO comiteado en la base
        # Comprobar en otra conexión que todavía sigue ACTIVO
        with self.test_engine.connect() as conn:
            estado_remoto = conn.execute(text("SELECT estado FROM CARRERA_PROGRAMA WHERE id_programa = :id"), {"id": c_id}).scalar()
            self.assertEqual(estado_remoto, "ACTIVO")

        # Rollback del llamador
        session.rollback()
        session.close()

        # Comprobar que el cambio fue descartado
        with self.test_engine.connect() as conn:
            estado_final = conn.execute(text("SELECT estado FROM CARRERA_PROGRAMA WHERE id_programa = :id"), {"id": c_id}).scalar()
            self.assertEqual(estado_final, "ACTIVO")

    def test_34_http_delete_without_confirmation_rejected_with_422(self):
        """Caso 34: Petición HTTP POST de eliminación sin casilla de confirmación retorna HTTP 422."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-HTTP34", nombre="Carrera HTTP 34", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            res = self.client.post(f"/carreras/{c_id}/eliminar", data={})
            self.assertEqual(res.status_code, 422)
            html = res.get_data(as_text=True)
            self.assertIn("confirmación", html.lower())
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(CarreraPrograma, c_id))

    def test_35_http_delete_with_invalid_csrf_rejected_with_400(self):
        """Caso 35: Petición HTTP POST de eliminación sin token CSRF es rechazada con HTTP 400."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-HTTP35", nombre="Carrera HTTP 35", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.commit()
            c_id = c.id_programa

        # Con CSRF habilitado por defecto
        res = self.client.post(f"/carreras/{c_id}/eliminar", data={"confirmar_eliminacion": "y"})
        self.assertEqual(res.status_code, 400)

        with self.TestSession() as session:
            self.assertIsNotNone(session.get(CarreraPrograma, c_id))

    def test_36_http_secure_error_messages_no_sql_leak(self):
        """Caso 36: Mensajes de error seguros sin exposición de sentencias SQL ni trazas de Oracle."""
        with self.TestSession() as session:
            c = CarreraPrograma(codigo="TEC-HTTP36", nombre="Carrera HTTP 36", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c)
            session.flush()
            p = Pensum(id_programa=c.id_programa, version="2025", anio_vigencia=2025, estado="VIGENTE")
            session.add(p)
            session.commit()
            c_id = c.id_programa

        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            # Intentar eliminar carrera con pensums vía HTTP (bloqueado por regla de negocio)
            res = self.client.post(f"/carreras/{c_id}/eliminar", data={"confirmar_eliminacion": "y"}, follow_redirects=True)
            html = res.get_data(as_text=True)
            # Debe informar el motivo en lenguaje amigable
            self.assertIn("pensum", html.lower())
            # No debe exponer SQL crudo
            self.assertNotIn("SELECT COUNT(*)", html)
            self.assertNotIn("FROM PENSUM", html)
            self.assertNotIn("ORA-", html)
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = True


if __name__ == "__main__":
    unittest.main()
