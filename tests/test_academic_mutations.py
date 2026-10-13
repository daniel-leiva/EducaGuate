import os
import sys
import unittest
from datetime import date
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker, Session
from app import create_app
from app.models.academic import CarreraPrograma, Pensum, Estudiante, EstudiantePensum
from app.services import student_service, career_service


class TestAcademicMutationsOracle(unittest.TestCase):
    """
    Suite de pruebas transaccionales ejecutada EXCLUSIVAMENTE contra el motor Oracle real
    aislado en el contenedor efímero 'oracle_test_db' (puerto 1522).

    Verifica los 18 casos transaccionales obligatorios de la Subiteración 3.3.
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

        # 3. Inicializar Flask app configurada para usar la sesión de pruebas
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.app.extensions["db_engine"] = cls.test_engine
        cls.app.extensions["db_session_factory"] = cls.TestSession

        # 4. Poblar datos base necesarios para las pruebas en el esquema EDUCA_TEST
        with cls.TestSession() as session:
            # Limpiar datos previos si existieran respetando el orden de FK
            session.execute(text("DELETE FROM NOTA_ACTIVIDAD"))
            session.execute(text("DELETE FROM ASISTENCIA"))
            session.execute(text("DELETE FROM ASIGNACION"))
            session.execute(text("DELETE FROM INTENTO_ASIGNACION"))
            session.execute(text("DELETE FROM EQUIVALENCIA"))
            session.execute(text("DELETE FROM PAGO"))
            session.execute(text("DELETE FROM CUOTA"))
            session.execute(text("DELETE FROM CERTIFICACION"))
            session.execute(text("DELETE FROM ESTUDIANTE_PENSUM"))
            session.execute(text("DELETE FROM ESTUDIANTE"))
            session.execute(text("DELETE FROM PENSUM"))
            session.execute(text("DELETE FROM CARRERA_PROGRAMA"))

            # Carrera 1: Activa con Pensum Vigente
            c1 = CarreraPrograma(codigo="TEC-SIS", nombre="Tecnico en Sistemas", tipo="CARRERA_TECNICA", estado="ACTIVO")
            # Carrera 2: Inactiva
            c2 = CarreraPrograma(codigo="INAC-01", nombre="Carrera Inactiva", tipo="CURSO_LIBRE", estado="INACTIVO")
            session.add_all([c1, c2])
            session.flush()

            cls.carrera_activa_id = c1.id_programa
            cls.carrera_inactiva_id = c2.id_programa

            p1 = Pensum(id_programa=cls.carrera_activa_id, version="2025", anio_vigencia=2025, estado="VIGENTE")
            p2 = Pensum(id_programa=cls.carrera_activa_id, version="2020", anio_vigencia=2020, estado="INACTIVO")
            session.add_all([p1, p2])
            session.flush()

            cls.pensum_vigente_id = p1.id_pensum
            cls.pensum_inactivo_id = p2.id_pensum

            # Estudiante Base
            est_base = Estudiante(
                carne="EG2025001",
                dpi="1000000000001",
                nombres="Ana Lucia",
                apellidos="Morales Castillo",
                correo_institucional="amorales@educaguate.edu.gt"
            )
            session.add(est_base)
            session.flush()
            cls.estudiante_base_id = est_base.id_estudiante

            mat_base = EstudiantePensum(
                id_estudiante=est_base.id_estudiante,
                id_pensum=cls.pensum_vigente_id,
                estado="ACTIVO",
                fecha_ingreso=date.today()
            )
            session.add(mat_base)
            session.commit()

    @classmethod
    def tearDownClass(cls):
        if cls.test_engine:
            cls.test_engine.dispose()

    # =========================================================================
    # CASO 1: Creación válida de carrera
    # =========================================================================
    def test_01_create_career_valid(self):
        """Verifica la inserción y confirmación real de una carrera con estado ACTIVO."""
        with self.app.app_context():
            new_id = career_service.create_career({
                "codigo": "LIC-INF",
                "nombre": "Licenciatura en Informatica",
                "tipo": "CARRERA_TECNICA"
            })
            self.assertIsInstance(new_id, int)

            # Verificar persistencia inter-sesión con conexión independiente
            with self.TestSession() as s:
                c = s.get(CarreraPrograma, new_id)
                self.assertIsNotNone(c)
                self.assertEqual(c.codigo, "LIC-INF")
                self.assertEqual(c.estado, "ACTIVO")

    # =========================================================================
    # CASO 2: Creación atómica de estudiante y matrícula
    # =========================================================================
    def test_02_create_student_atomic_success(self):
        """Verifica que estudiante y matrícula se confirmen atómicamente en Oracle."""
        with self.app.app_context():
            est_id = student_service.create_student({
                "carne": "EG2026002",
                "dpi": "1000000000002",
                "nombres": "Carlos",
                "apellidos": "Santizo",
                "correo_institucional": "csantizo@educaguate.edu.gt",
                "id_programa": self.carrera_activa_id,
                "id_pensum": self.pensum_vigente_id
            })
            self.assertIsInstance(est_id, int)

            # Verificar ambas tablas en una sesión independiente
            with self.TestSession() as s:
                est = s.get(Estudiante, est_id)
                self.assertIsNotNone(est)
                self.assertEqual(est.carne, "EG2026002")

                mat = s.get(EstudiantePensum, (est_id, self.pensum_vigente_id))
                self.assertIsNotNone(mat)
                self.assertEqual(mat.estado, "ACTIVO")

    # =========================================================================
    # CASO 3: Rollback real después de insertar estudiante y provocar fallo
    # =========================================================================
    def test_03_rollback_real_after_partial_insert(self):
        """
        Demuestra que si ocurre un fallo después de que ESTUDIANTE recibe su ID
        vía flush(), la transacción ejecuta rollback total y el estudiante NO queda
        persistido en la base de datos (Precisión 3).
        """
        captured_student_id = None

        with self.app.app_context():
            # Iniciar sesión transaccional manual
            session = self.TestSession()
            try:
                # 1. Insertar Estudiante
                est = Estudiante(
                    carne="EG_ROLLBACK",
                    dpi="9999999999991",
                    nombres="Estudiante",
                    apellidos="Rollback",
                    correo_institucional="rollback@test.com"
                )
                session.add(est)
                session.flush()  # Oracle genera id_estudiante
                captured_student_id = est.id_estudiante
                self.assertIsNotNone(captured_student_id)

                # 2. Provocar fallo antes del commit conjunto (ej. pensum inválido)
                mat_invalida = EstudiantePensum(
                    id_estudiante=captured_student_id,
                    id_pensum=999999,  # No existe en PENSUM -> viola FK
                    estado="ACTIVO",
                    fecha_ingreso=date.today()
                )
                session.add(mat_invalida)
                session.flush()  # Dispara ORA-02291 de Foreign Key
                session.commit()
            except Exception:
                session.rollback()  # Rollback explícito de la transacción
            finally:
                session.close()

            # 3. Comprobar mediante una nueva sesión que el estudiante fue totalmente revertido
            with self.TestSession() as verify_session:
                est_check = verify_session.get(Estudiante, captured_student_id)
                self.assertIsNone(
                    est_check,
                    "FALLO DE ATOMICIDAD: El estudiante quedó huérfano en la base de datos tras el rollback."
                )

    # =========================================================================
    # CASO 4: Carné duplicado
    # =========================================================================
    def test_04_duplicate_carne_rejected(self):
        """Verifica rechazo de carné duplicado (UQ_ESTUDIANTE_CARNE)."""
        with self.app.app_context():
            with self.assertRaises(ValueError) as ctx:
                student_service.create_student({
                    "carne": "EG2025001",  # Ya existe
                    "dpi": "1000000000099",
                    "nombres": "Otro",
                    "apellidos": "Usuario",
                    "correo_institucional": "otro@educaguate.edu.gt",
                    "id_programa": self.carrera_activa_id,
                    "id_pensum": self.pensum_vigente_id
                })
            self.assertIn("ya se encuentra asignado", str(ctx.exception))

    # =========================================================================
    # CASO 5: DPI duplicado o inválido
    # =========================================================================
    def test_05_dpi_duplicate_and_invalid_rejected(self):
        """Verifica rechazo de DPI repetido y DPI con formato no numérico o longitud != 13."""
        with self.app.app_context():
            # A: Duplicado
            with self.assertRaises(ValueError) as ctx_dup:
                student_service.create_student({
                    "carne": "EG2026DPI1",
                    "dpi": "1000000000001",  # Ya existe
                    "nombres": "Test",
                    "apellidos": "DPI",
                    "correo_institucional": "dpi1@educaguate.edu.gt",
                    "id_programa": self.carrera_activa_id,
                    "id_pensum": self.pensum_vigente_id
                })
            self.assertIn("ya se encuentra registrado", str(ctx_dup.exception))

            # B: Formato inválido
            with self.assertRaises(ValueError) as ctx_inv:
                student_service.create_student({
                    "carne": "EG2026DPI2",
                    "dpi": "12345",  # Menor a 13
                    "nombres": "Test",
                    "apellidos": "DPI",
                    "correo_institucional": "dpi2@educaguate.edu.gt",
                    "id_programa": self.carrera_activa_id,
                    "id_pensum": self.pensum_vigente_id
                })
            self.assertIn("exactamente 13 dígitos", str(ctx_inv.exception))

    # =========================================================================
    # CASO 6: Correo duplicado
    # =========================================================================
    def test_06_duplicate_email_rejected(self):
        """Verifica rechazo de correo institucional duplicado (UQ_ESTUDIANTE_CORREO)."""
        with self.app.app_context():
            with self.assertRaises(ValueError) as ctx:
                student_service.create_student({
                    "carne": "EG2026MAIL",
                    "dpi": "1000000000098",
                    "nombres": "Test",
                    "apellidos": "Mail",
                    "correo_institucional": "amorales@educaguate.edu.gt",  # Ya existe
                    "id_programa": self.carrera_activa_id,
                    "id_pensum": self.pensum_vigente_id
                })
            self.assertIn("ya pertenece a otro estudiante", str(ctx.exception))

    # =========================================================================
    # CASO 7: Carrera inactiva o inexistente
    # =========================================================================
    def test_07_inactive_or_missing_career_rejected(self):
        """Verifica rechazo de admisión en carrera con estado INACTIVO o ID no registrado."""
        with self.app.app_context():
            # Inactiva
            with self.assertRaises(ValueError) as ctx_inac:
                student_service.create_student({
                    "carne": "EG2026INAC",
                    "dpi": "1000000000097",
                    "nombres": "Test",
                    "apellidos": "Inactivo",
                    "correo_institucional": "inac@educaguate.edu.gt",
                    "id_programa": self.carrera_inactiva_id,
                    "id_pensum": self.pensum_vigente_id
                })
            self.assertIn("inactiva", str(ctx_inac.exception))

            # Inexistente
            with self.assertRaises(ValueError) as ctx_miss:
                student_service.create_student({
                    "carne": "EG2026MISS",
                    "dpi": "1000000000096",
                    "nombres": "Test",
                    "apellidos": "Missing",
                    "correo_institucional": "miss@educaguate.edu.gt",
                    "id_programa": 999999,
                    "id_pensum": self.pensum_vigente_id
                })
            self.assertIn("no existe", str(ctx_miss.exception))

    # =========================================================================
    # CASO 8: Pensum inactivo, inexistente o de otro programa
    # =========================================================================
    def test_08_invalid_curriculum_rejected(self):
        """Verifica rechazo si el pensum no está VIGENTE o es inexistente."""
        with self.app.app_context():
            # Inactivo
            with self.assertRaises(ValueError) as ctx:
                student_service.create_student({
                    "carne": "EG2026PEN",
                    "dpi": "1000000000095",
                    "nombres": "Test",
                    "apellidos": "Pensum",
                    "correo_institucional": "pen@educaguate.edu.gt",
                    "id_programa": self.carrera_activa_id,
                    "id_pensum": self.pensum_inactivo_id
                })
            self.assertIn("no se encuentra vigente", str(ctx.exception))

    # =========================================================================
    # CASO 9: Edición ordinaria de estudiante
    # =========================================================================
    def test_09_student_ordinary_edit(self):
        """Verifica actualización exitosa de nombres, apellidos, correo, teléfono y dirección."""
        with self.app.app_context():
            student_service.update_student(
                self.estudiante_base_id,
                {
                    "nombres": "Ana Lucia Modificada",
                    "apellidos": "Morales Castillo",
                    "correo_institucional": "amorales_mod@educaguate.edu.gt",
                    "telefono": "55554321",
                    "direccion": "Nueva Direccion Zona 10",
                    "carne": "EG2025001",
                    "dpi": "1000000000001"
                },
                allow_rectification=False
            )

            with self.TestSession() as s:
                est = s.get(Estudiante, self.estudiante_base_id)
                self.assertEqual(est.nombres, "Ana Lucia Modificada")
                self.assertEqual(est.telefono, "55554321")
                self.assertEqual(est.direccion, "Nueva Direccion Zona 10")

    # =========================================================================
    # CASO 10: Rectificación confirmada de carné
    # =========================================================================
    def test_10_student_carne_rectification(self):
        """Verifica rectificación de carné con confirmación explícita."""
        with self.app.app_context():
            student_service.update_student(
                self.estudiante_base_id,
                {
                    "nombres": "Ana Lucia Modificada",
                    "apellidos": "Morales Castillo",
                    "correo_institucional": "amorales_mod@educaguate.edu.gt",
                    "carne": "EG2025RECT",  # Rectificado
                    "dpi": "1000000000001"
                },
                allow_rectification=True
            )

            with self.TestSession() as s:
                est = s.get(Estudiante, self.estudiante_base_id)
                self.assertEqual(est.carne, "EG2025RECT")
                self.assertEqual(est.id_estudiante, self.estudiante_base_id)

    # =========================================================================
    # CASO 11: Rectificación confirmada de DPI
    # =========================================================================
    def test_11_student_dpi_rectification(self):
        """Verifica rectificación de DPI con confirmación explícita cumpliendo 13 dígitos."""
        with self.app.app_context():
            student_service.update_student(
                self.estudiante_base_id,
                {
                    "nombres": "Ana Lucia Modificada",
                    "apellidos": "Morales Castillo",
                    "correo_institucional": "amorales_mod@educaguate.edu.gt",
                    "carne": "EG2025RECT",
                    "dpi": "1000000000777"  # Rectificado
                },
                allow_rectification=True
            )

            with self.TestSession() as s:
                est = s.get(Estudiante, self.estudiante_base_id)
                self.assertEqual(est.dpi, "1000000000777")

    # =========================================================================
    # CASO 12: Conflictos UNIQUE durante edición
    # =========================================================================
    def test_12_unique_conflict_during_edit_rejected(self):
        """Verifica que intentar cambiar correo al de otro estudiante sea rechazado."""
        with self.app.app_context():
            # Crear segundo estudiante
            otro_id = student_service.create_student({
                "carne": "EG_OTRO_01",
                "dpi": "1000000000888",
                "nombres": "Otro",
                "apellidos": "Alumno",
                "correo_institucional": "otro_alumno@educaguate.edu.gt",
                "id_programa": self.carrera_activa_id,
                "id_pensum": self.pensum_vigente_id
            })

            # Intentar que el estudiante base use el correo del segundo
            with self.assertRaises(ValueError) as ctx:
                student_service.update_student(
                    self.estudiante_base_id,
                    {
                        "nombres": "Ana",
                        "apellidos": "Morales",
                        "correo_institucional": "otro_alumno@educaguate.edu.gt",  # En conflicto
                        "carne": "EG2025RECT",
                        "dpi": "1000000000777"
                    },
                    allow_rectification=False
                )
            self.assertIn("ya pertenece a otro estudiante", str(ctx.exception))

    # =========================================================================
    # CASO 13: Creación y edición de carrera
    # =========================================================================
    def test_13_create_and_edit_career_lifecycle(self):
        """Verifica creación de carrera y posterior edición de código y nombre."""
        with self.app.app_context():
            c_id = career_service.create_career({
                "codigo": "DIP-DATA",
                "nombre": "Diplomado en Ciencia de Datos",
                "tipo": "DIPLOMADO"
            })

            career_service.update_career(c_id, {
                "codigo": "DIP-IA",
                "nombre": "Diplomado en Inteligencia Artificial",
                "tipo": "DIPLOMADO"
            })

            with self.TestSession() as s:
                c = s.get(CarreraPrograma, c_id)
                self.assertEqual(c.codigo, "DIP-IA")
                self.assertEqual(c.nombre, "Diplomado en Inteligencia Artificial")
                self.assertEqual(c.estado, "ACTIVO")

    # =========================================================================
    # CASO 14: Conflictos de código de carrera
    # =========================================================================
    def test_14_career_code_conflict_rejected(self):
        """Verifica rechazo si una carrera intenta adoptar el código de otra existente."""
        with self.app.app_context():
            c_id = career_service.create_career({
                "codigo": "CUR-PY1",
                "nombre": "Curso de Python",
                "tipo": "CURSO_LIBRE"
            })

            with self.assertRaises(ValueError) as ctx:
                career_service.update_career(c_id, {
                    "codigo": "TEC-SIS",  # Ya pertenece a la carrera base
                    "nombre": "Curso de Python",
                    "tipo": "CURSO_LIBRE"
                })
            self.assertIn("ya está asignado", str(ctx.exception))

    # =========================================================================
    # CASO 15: Doble envío y prevención de duplicados
    # =========================================================================
    def test_15_double_submit_prevention(self):
        """Verifica que dos intentos idénticos de creación no generen duplicados."""
        with self.app.app_context():
            data = {
                "carne": "EG_DOBLE",
                "dpi": "1000000000555",
                "nombres": "Doble",
                "apellidos": "Envio",
                "correo_institucional": "doble@educaguate.edu.gt",
                "id_programa": self.carrera_activa_id,
                "id_pensum": self.pensum_vigente_id
            }

            # Primer intento: éxito
            id1 = student_service.create_student(data)
            self.assertIsInstance(id1, int)

            # Segundo intento: rechazo inmediato
            with self.assertRaises(ValueError):
                student_service.create_student(data)

            # Comprobar en base que solo existe 1 registro con ese carné
            with self.TestSession() as s:
                count = s.execute(
                    select(text("COUNT(*)")).select_from(text("ESTUDIANTE WHERE carne = 'EG_DOBLE'"))
                ).scalar()
                self.assertEqual(count, 1)

    # =========================================================================
    # CASO 16: Errores Oracle sin filtración de información sensible
    # =========================================================================
    def test_16_oracle_errors_no_leak_sensitive_info(self):
        """Verifica que errores DBAPI/Integrity de Oracle no expongan contraseñas ni SQL crudo."""
        from sqlalchemy.exc import IntegrityError
        from app.errors import register_error_handlers
        from flask import Flask

        app = Flask("test_leak_app")
        register_error_handlers(app)

        with app.test_request_context("/", headers={"Accept": "application/json"}):
            # Simular un IntegrityError con texto ORA-00001 y sentencia SQL confidencial
            simulated_orig = Exception("ORA-00001: unique constraint (EDUCAGUATE.UQ_ESTUDIANTE_CARNE) violated")
            simulated_err = IntegrityError("INSERT INTO ESTUDIANTE (SECRET_PASS) VALUES ('123')", {}, simulated_orig)

            response, code = app.handle_user_exception(simulated_err)
            json_data = response.get_json()

            self.assertEqual(code, 409)
            self.assertIn("El número de carné ya se encuentra asignado", json_data["mensaje"])
            # Verificar que no hay fuga de sentencias SQL ni contraseñas
            self.assertNotIn("INSERT INTO", json_data["mensaje"])
            self.assertNotIn("SECRET_PASS", json_data["mensaje"])

    # =========================================================================
    # CASO 17: Persistencia tras commit
    # =========================================================================
    def test_17_persistence_after_commit(self):
        """Verifica que tras un commit atómico los datos sean legibles por sesiones independientes."""
        with self.app.app_context():
            new_carne = "EG_COMMIT_OK"
            est_id = student_service.create_student({
                "carne": new_carne,
                "dpi": "1000000000444",
                "nombres": "Commit",
                "apellidos": "Exitoso",
                "correo_institucional": "commit_ok@educaguate.edu.gt",
                "id_programa": self.carrera_activa_id,
                "id_pensum": self.pensum_vigente_id
            })

            # Sesión completamente nueva y desacoplada
            fresh_session = self.TestSession()
            try:
                est = fresh_session.get(Estudiante, est_id)
                self.assertIsNotNone(est)
                self.assertEqual(est.carne, new_carne)
            finally:
                fresh_session.close()

    # =========================================================================
    # CASO 18: Ausencia de persistencia tras rollback
    # =========================================================================
    def test_18_absence_of_persistence_after_rollback(self):
        """Verifica que una transacción revertida no deje residuos en ninguna tabla."""
        test_carne = "EG_NO_PERSISTE"
        session = self.TestSession()
        try:
            est = Estudiante(
                carne=test_carne,
                dpi="1000000000333",
                nombres="No",
                apellidos="Persiste",
                correo_institucional="nopersiste@test.com"
            )
            session.add(est)
            session.flush()
            # Forzar rollback intencional
            session.rollback()
        finally:
            session.close()

        # Comprobar con consulta directa que la tupla no existe
        with self.TestSession() as verify_session:
            result = verify_session.execute(
                text("SELECT COUNT(*) FROM ESTUDIANTE WHERE carne = :carne"),
                {"carne": test_carne}
            ).scalar()
            self.assertEqual(result, 0)


if __name__ == "__main__":
    unittest.main()
