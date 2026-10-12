import datetime
import unittest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app import create_app
from app.models.academic import CarreraPrograma, Pensum, Estudiante, EstudiantePensum
from app.models.base import Base
from app.services import student_service, career_service


class TestAcademicServices(unittest.TestCase):
    """
    Suite de pruebas obligatoria para la Subiteración 3.1:
    Modelos ORM y Servicios de Consulta de Estudiantes y Carreras.
    """

    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

    # --------------------------------------------------------------------------
    # 1. Verificación de Mapeo ORM contra DDL
    # --------------------------------------------------------------------------
    def test_01_orm_mappings_against_ddl(self):
        """Verifica nombres de tablas, columnas, tipos y claves en los modelos."""
        # CARRERA_PROGRAMA
        self.assertEqual(CarreraPrograma.__tablename__, "CARRERA_PROGRAMA")
        cp_cols = {c.name for c in CarreraPrograma.__table__.columns}
        self.assertTrue({"id_programa", "codigo", "nombre", "tipo", "estado"}.issubset(cp_cols))
        self.assertTrue(CarreraPrograma.__table__.columns["id_programa"].primary_key)
        self.assertTrue(CarreraPrograma.__table__.columns["codigo"].unique)

        # PENSUM
        self.assertEqual(Pensum.__tablename__, "PENSUM")
        pen_cols = {c.name for c in Pensum.__table__.columns}
        self.assertTrue({"id_pensum", "id_programa", "version", "anio_vigencia", "estado"}.issubset(pen_cols))
        self.assertTrue(Pensum.__table__.columns["id_pensum"].primary_key)

        # ESTUDIANTE
        self.assertEqual(Estudiante.__tablename__, "ESTUDIANTE")
        est_cols = {c.name for c in Estudiante.__table__.columns}
        self.assertTrue({"id_estudiante", "carne", "dpi", "nombres", "apellidos", "correo_institucional", "telefono", "direccion"}.issubset(est_cols))
        self.assertTrue(Estudiante.__table__.columns["id_estudiante"].primary_key)
        self.assertTrue(Estudiante.__table__.columns["carne"].unique)
        self.assertTrue(Estudiante.__table__.columns["dpi"].unique)
        self.assertTrue(Estudiante.__table__.columns["correo_institucional"].unique)
        # Confirmar que ESTUDIANTE no tiene columna estado
        self.assertNotIn("estado", est_cols, "ESTUDIANTE no debe poseer columna 'estado' en el modelo.")

    def test_02_composite_primary_key_estudiante_pensum(self):
        """Verifica que ESTUDIANTE_PENSUM posea clave primaria compuesta (id_estudiante, id_pensum)."""
        self.assertEqual(EstudiantePensum.__tablename__, "ESTUDIANTE_PENSUM")
        ep_pk = [c.name for c in EstudiantePensum.__table__.primary_key.columns]
        self.assertEqual(set(ep_pk), {"id_estudiante", "id_pensum"})
        self.assertEqual(len(ep_pk), 2)

    def test_03_relationships_bidirectional_navigation(self):
        """Verifica la navegación entre relaciones ORM en la base de datos real."""
        with self.app.app_context():
            factory = self.app.extensions["db_session_factory"]
            with factory() as session:
                est = student_service.get_student_by_carne("EG2025001", db_session=session)
                self.assertIsNotNone(est)
                self.assertGreater(len(est.matriculas), 0)

                matricula = est.matriculas[0]
                self.assertEqual(matricula.estudiante.id_estudiante, est.id_estudiante)
                self.assertIsNotNone(matricula.pensum)
                self.assertIsNotNone(matricula.pensum.programa)
                self.assertEqual(matricula.pensum.programa.codigo, "TEC-SIS")
                self.assertEqual(matricula.pensum.programa.pensums[0].version, "2025.1")

    # --------------------------------------------------------------------------
    # 2. Servicios de Carreras y Pensums
    # --------------------------------------------------------------------------
    def test_04_career_get_by_id_and_code(self):
        """Verifica consulta de carreras por ID y por código oficial."""
        with self.app.app_context():
            # Por código existente
            carrera = career_service.get_career_by_codigo("TEC-SIS")
            self.assertIsNotNone(carrera)
            self.assertEqual(carrera.nombre, "Tecnico en Desarrollo de Software")
            self.assertEqual(carrera.tipo, "CARRERA_TECNICA")
            self.assertEqual(carrera.estado, "ACTIVO")

            # Por ID existente
            carrera_id = career_service.get_career_by_id(carrera.id_programa)
            self.assertIsNotNone(carrera_id)
            self.assertEqual(carrera_id.codigo, "TEC-SIS")

            # Inexistente
            self.assertIsNone(career_service.get_career_by_codigo("NO-EXISTE-XYZ"))
            self.assertIsNone(career_service.get_career_by_id(999999))

    def test_05_career_list_pagination_and_filters(self):
        """Verifica listado paginado, búsqueda y filtros por tipo y estado en carreras."""
        with self.app.app_context():
            # Listado general
            res = career_service.list_careers(page=1, per_page=10)
            self.assertIn("items", res)
            self.assertIn("total", res)
            self.assertEqual(res["total"], 2)
            self.assertEqual(res["page"], 1)

            # Filtro por tipo
            res_tec = career_service.list_careers(tipo="CARRERA_TECNICA")
            self.assertEqual(res_tec["total"], 1)
            self.assertEqual(res_tec["items"][0].codigo, "TEC-SIS")

            # Búsqueda textual por nombre insensible a mayúsculas
            res_search = career_service.list_careers(search="bases de datos")
            self.assertEqual(res_search["total"], 1)
            self.assertEqual(res_search["items"][0].codigo, "DIP-BD")

    def test_06_career_curricula_and_active_with_valid(self):
        """Verifica consulta de pensums vigentes y carreras activas con pensum elegible."""
        with self.app.app_context():
            carrera = career_service.get_career_by_codigo("DIP-BD")
            self.assertIsNotNone(carrera)

            pensums = career_service.get_career_curricula(carrera.id_programa)
            self.assertEqual(len(pensums), 1)
            self.assertEqual(pensums[0].version, "2025.1")
            self.assertEqual(pensums[0].estado, "VIGENTE")

            # Carreras activas con pensum vigente (ambas TEC-SIS y DIP-BD lo tienen)
            activas = career_service.get_active_careers_with_valid_curricula()
            codigos_activos = {c.codigo for c in activas}
            self.assertTrue({"TEC-SIS", "DIP-BD"}.issubset(codigos_activos))

    # --------------------------------------------------------------------------
    # 3. Servicios de Estudiantes y Expediente
    # --------------------------------------------------------------------------
    def test_07_student_get_by_id_and_carne(self):
        """Verifica obtención de estudiantes por ID y carné exacto."""
        with self.app.app_context():
            est = student_service.get_student_by_carne("EG2025001")
            self.assertIsNotNone(est)
            self.assertEqual(est.nombres, "Ana Lucia")
            self.assertEqual(est.apellidos, "Lopez Perez")
            self.assertEqual(est.dpi, "3000000000001")

            est_id = student_service.get_student_by_id(est.id_estudiante)
            self.assertIsNotNone(est_id)
            self.assertEqual(est_id.carne, "EG2025001")

            # Inexistente
            self.assertIsNone(student_service.get_student_by_carne("INEXISTENTE-999"))
            self.assertIsNone(student_service.get_student_by_id(999999))

    def test_08_student_list_pagination_and_deterministic_order(self):
        """Verifica paginación determinista ordenada alfabéticamente por apellidos y nombres."""
        with self.app.app_context():
            # Total oficial esperado: 14 estudiantes
            pagina_1 = student_service.list_students(page=1, per_page=5)
            self.assertEqual(pagina_1["total"], 14)
            self.assertEqual(len(pagina_1["items"]), 5)
            self.assertEqual(pagina_1["total_pages"], 3)

            pagina_2 = student_service.list_students(page=2, per_page=5)
            self.assertEqual(len(pagina_2["items"]), 5)

            # Verificar que no hay solapamiento entre página 1 y 2
            carnes_p1 = {e.carne for e in pagina_1["items"]}
            carnes_p2 = {e.carne for e in pagina_2["items"]}
            self.assertTrue(carnes_p1.isdisjoint(carnes_p2))

            # Comprobar orden alfabético
            apellidos = [e.apellidos for e in pagina_1["items"]]
            self.assertEqual(apellidos, sorted(apellidos))

    def test_09_student_search_case_insensitive(self):
        """Verifica búsqueda textual insensible a mayúsculas por carné, nombre y correo."""
        with self.app.app_context():
            # Por carné en minúsculas
            res_carne = student_service.list_students(search="eg2025002")
            self.assertEqual(res_carne["total"], 1)
            self.assertEqual(res_carne["items"][0].carne, "EG2025002")

            # Por fragmento de apellido
            res_ape = student_service.list_students(search="ramirez")
            self.assertEqual(res_ape["total"], 1)
            self.assertEqual(res_ape["items"][0].carne, "EG2025005")

            # Por dominio de correo institucional
            res_correo = student_service.list_students(search="educaguate.edu.gt")
            self.assertEqual(res_correo["total"], 14)

    def test_10_student_simultaneous_program_and_status_filter_same_matricula(self):
        """Verifica que el filtro simultáneo de carrera y estado coincida en la misma matrícula."""
        with self.app.app_context():
            carrera_tec = career_service.get_career_by_codigo("TEC-SIS")
            self.assertIsNotNone(carrera_tec)

            # Estudiantes matriculados en TEC-SIS en estado ACTIVO (esperados 10 de carné EG)
            res_activos = student_service.list_students(
                id_programa=carrera_tec.id_programa,
                estado_matricula="ACTIVO"
            )
            self.assertEqual(res_activos["total"], 10)
            for e in res_activos["items"]:
                self.assertTrue(e.carne.startswith("EG"))

            # Estudiantes en TEC-SIS en estado RETIRADO (0 en datos maestros oficiales)
            res_retirados = student_service.list_students(
                id_programa=carrera_tec.id_programa,
                estado_matricula="RETIRADO"
            )
            self.assertEqual(res_retirados["total"], 0)

    def test_11_no_duplicate_students_with_multiple_matriculas(self):
        """Verifica con datos controlados que un estudiante con múltiples matrículas no se duplique."""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)

        with TestSession() as session:
            # Crear carrera y pensums
            c1 = CarreraPrograma(codigo="C1", nombre="Carrera 1", tipo="CARRERA_TECNICA", estado="ACTIVO")
            c2 = CarreraPrograma(codigo="C2", nombre="Carrera 2", tipo="DIPLOMADO", estado="ACTIVO")
            session.add_all([c1, c2])
            session.flush()

            p1 = Pensum(id_programa=c1.id_programa, version="v1", anio_vigencia=2024, estado="VIGENTE")
            p2 = Pensum(id_programa=c2.id_programa, version="v2", anio_vigencia=2025, estado="VIGENTE")
            session.add_all([p1, p2])
            session.flush()

            # Estudiante con DOS matrículas
            est = Estudiante(
                carne="TEST001", dpi="1234567890123", nombres="Juan", apellidos="Perez",
                correo_institucional="juan@test.com"
            )
            session.add(est)
            session.flush()

            m1 = EstudiantePensum(id_estudiante=est.id_estudiante, id_pensum=p1.id_pensum, fecha_ingreso=datetime.date(2024, 1, 1), estado="RETIRADO")
            m2 = EstudiantePensum(id_estudiante=est.id_estudiante, id_pensum=p2.id_pensum, fecha_ingreso=datetime.date(2025, 1, 1), estado="ACTIVO")
            session.add_all([m1, m2])
            session.commit()

            # 1. Consulta sin filtros: debe retornar exactamente 1 registro
            res = student_service.list_students(db_session=session)
            self.assertEqual(res["total"], 1)
            self.assertEqual(len(res["items"]), 1)

            # 2. Filtro simultáneo falso (Carrera 1 + ACTIVO): No debe retornar nada porque en Carrera 1 está RETIRADO
            res_falso = student_service.list_students(id_programa=c1.id_programa, estado_matricula="ACTIVO", db_session=session)
            self.assertEqual(res_falso["total"], 0)

            # 3. Filtro simultáneo correcto (Carrera 1 + RETIRADO)
            res_ok1 = student_service.list_students(id_programa=c1.id_programa, estado_matricula="RETIRADO", db_session=session)
            self.assertEqual(res_ok1["total"], 1)

            # 4. Filtro simultáneo correcto (Carrera 2 + ACTIVO)
            res_ok2 = student_service.list_students(id_programa=c2.id_programa, estado_matricula="ACTIVO", db_session=session)
            self.assertEqual(res_ok2["total"], 1)

    def test_12_student_without_active_matricula(self):
        """Verifica manejo de estudiante sin ninguna matrícula activa."""
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        TestSession = sessionmaker(bind=engine)

        with TestSession() as session:
            c1 = CarreraPrograma(codigo="C1", nombre="Carrera 1", tipo="CARRERA_TECNICA", estado="ACTIVO")
            session.add(c1)
            session.flush()
            p1 = Pensum(id_programa=c1.id_programa, version="v1", anio_vigencia=2024, estado="VIGENTE")
            session.add(p1)
            session.flush()

            est = Estudiante(
                carne="INACT01", dpi="9999999999999", nombres="Maria", apellidos="Gomez",
                correo_institucional="maria@test.com"
            )
            session.add(est)
            session.flush()

            m_ret = EstudiantePensum(id_estudiante=est.id_estudiante, id_pensum=p1.id_pensum, fecha_ingreso=datetime.date(2024, 1, 1), estado="RETIRADO")
            session.add(m_ret)
            session.commit()

            # Buscar activos: debe dar 0
            res_activos = student_service.list_students(estado_matricula="ACTIVO", db_session=session)
            self.assertEqual(res_activos["total"], 0)

            # Buscar retirados: debe dar 1
            res_retirados = student_service.list_students(estado_matricula="RETIRADO", db_session=session)
            self.assertEqual(res_retirados["total"], 1)

    def test_13_student_enrollments_chronological_order(self):
        """Verifica que el historial de matrículas se ordene cronológicamente descendente."""
        with self.app.app_context():
            est = student_service.get_student_by_carne("EG2025001")
            self.assertIsNotNone(est)
            matriculas = student_service.get_student_enrollments(est.id_estudiante)
            self.assertGreaterEqual(len(matriculas), 1)
            self.assertEqual(matriculas[0].estado, "ACTIVO")

    def test_14_academic_and_financial_summary_live(self):
        """Verifica el resumen académico y solvencia en la base de datos oficial contra las métricas oficiales."""
        with self.app.app_context():
            est = student_service.get_student_by_carne("EG2025001")
            self.assertIsNotNone(est)

            summary = student_service.get_student_academic_summary(est.id_estudiante)
            # Validaciones de cursos y actas cerradas oficiales
            self.assertEqual(summary["total_aprobados"], 3)
            self.assertEqual(summary["total_reprobados"], 0)
            self.assertEqual(summary["promedio_ponderado"], 92.33)
            self.assertEqual(summary["estado_solvencia"], "INSOLVENTE")
            self.assertEqual(summary["deuda_vencida"], 650.0)

    def test_15_session_closed_and_detached_instance_safety(self):
        """Verifica que los modelos retornados puedan acceder a sus relaciones sin DetachedInstanceError."""
        with self.app.app_context():
            # student_service maneja y cierra su propia sesión internamente
            est = student_service.get_student_by_carne("EG2025001")
            self.assertIsNotNone(est)

            # Acceso a atributos diferidos/relaciones fuera de la sesión
            self.assertEqual(est.matriculas[0].estado, "ACTIVO")
            self.assertEqual(est.matriculas[0].pensum.version, "2025.1")
            self.assertEqual(est.matriculas[0].pensum.programa.codigo, "TEC-SIS")

    def test_16_caller_provided_session_is_not_closed(self):
        """Verifica que una sesión proporcionada por el llamador permanezca abierta."""
        with self.app.app_context():
            factory = self.app.extensions["db_session_factory"]
            caller_session = factory()
            try:
                est = student_service.get_student_by_carne("EG2025001", db_session=caller_session)
                self.assertIsNotNone(est)
                # La sesión debe permanecer abierta y activa
                self.assertTrue(caller_session.is_active)
            finally:
                caller_session.close()

    def test_17_no_modifications_to_oracle(self):
        """Verifica que las llamadas a los servicios no ejecuten transacciones mutativas."""
        with self.app.app_context():
            # Conteo de tablas antes
            from app.database import verificar_conexion
            tablas_antes = verificar_conexion()

            # Ejecutar múltiples consultas de servicios
            _ = career_service.list_careers()
            _ = career_service.get_active_careers_with_valid_curricula()
            _ = student_service.list_students(page=1, per_page=10)
            _ = student_service.get_student_by_carne("EG2025001")
            est = student_service.get_student_by_carne("EG2025001")
            if est:
                _ = student_service.get_student_academic_summary(est.id_estudiante)

            tablas_despues = verificar_conexion()
            self.assertEqual(tablas_antes, tablas_despues)
            self.assertEqual(tablas_despues, 26)

    # --------------------------------------------------------------------------
    # 4. Verificación exhaustiva de DetachedInstanceError en todos los servicios
    # --------------------------------------------------------------------------
    def test_18_all_services_detached_instance_safety(self):
        """Verifica que ningún servicio produzca DetachedInstanceError al acceder a relaciones."""
        with self.app.app_context():
            # 1. career_service.get_career_by_codigo
            c_cod = career_service.get_career_by_codigo("TEC-SIS")
            self.assertIsNotNone(c_cod)
            self.assertGreater(len(c_cod.pensums), 0)
            self.assertEqual(c_cod.pensums[0].version, "2025.1")
            self.assertEqual(c_cod.pensums[0].programa.codigo, "TEC-SIS")

            # 2. career_service.get_career_by_id
            c_id = career_service.get_career_by_id(c_cod.id_programa)
            self.assertIsNotNone(c_id)
            self.assertEqual(c_id.pensums[0].version, "2025.1")

            # 3. career_service.get_career_curricula
            curricula = career_service.get_career_curricula(c_cod.id_programa)
            self.assertGreater(len(curricula), 0)
            self.assertEqual(curricula[0].programa.codigo, "TEC-SIS")

            # 4. career_service.list_careers
            c_list = career_service.list_careers(page=1, per_page=5)
            self.assertGreater(len(c_list["items"]), 0)
            self.assertIsNotNone(c_list["items"][0].pensums)

            # 5. career_service.get_active_careers_with_valid_curricula
            c_act = career_service.get_active_careers_with_valid_curricula()
            self.assertGreater(len(c_act), 0)
            self.assertIsNotNone(c_act[0].pensums[0].version)

            # 6. student_service.get_student_by_carne
            s_carne = student_service.get_student_by_carne("EG2025001")
            self.assertIsNotNone(s_carne)
            self.assertEqual(s_carne.matriculas[0].estudiante.carne, "EG2025001")
            self.assertEqual(s_carne.matriculas[0].pensum.programa.codigo, "TEC-SIS")

            # 7. student_service.get_student_by_id
            s_id = student_service.get_student_by_id(s_carne.id_estudiante)
            self.assertIsNotNone(s_id)
            self.assertEqual(s_id.matriculas[0].estudiante.carne, "EG2025001")

            # 8. student_service.list_students
            s_list = student_service.list_students(page=1, per_page=5)
            self.assertGreater(len(s_list["items"]), 0)
            self.assertIsNotNone(s_list["items"][0].matriculas[0].estudiante.carne)
            self.assertIsNotNone(s_list["items"][0].matriculas[0].pensum.programa.codigo)

            # 9. student_service.get_student_enrollments
            s_enr = student_service.get_student_enrollments(s_carne.id_estudiante)
            self.assertGreater(len(s_enr), 0)
            self.assertEqual(s_enr[0].estudiante.carne, "EG2025001")
            self.assertEqual(s_enr[0].pensum.programa.codigo, "TEC-SIS")

    # --------------------------------------------------------------------------
    # 5. Equivalencias y Expediente Académico en Base de Datos Oficial
    # --------------------------------------------------------------------------
    def test_19_equivalencias_and_academic_record_live(self):
        """Verifica el soporte de equivalencias y la exclusión de notas en el promedio acumulado."""
        with self.app.app_context():
            # EG2025001 tiene PROG1 reconocida por equivalencia en DML oficial
            est = student_service.get_student_by_carne("EG2025001")
            self.assertIsNotNone(est)

            summary = student_service.get_student_academic_summary(est.id_estudiante)

            # Equivalencias presentes en el resumen
            self.assertEqual(len(summary["equivalencias"]), 1)
            equiv = summary["equivalencias"][0]
            self.assertEqual(equiv["codigo"], "PROG1")
            self.assertEqual(equiv["creditos"], 4)
            self.assertIn("Equivalencia", equiv["observacion"])

            # Cursos aprobados por actas oficiales cerradas (3 cursos: BD1, PROG2, SO1)
            self.assertEqual(summary["total_aprobados"], 3)
            codigos_aprobados = {c["codigo"] for c in summary["cursos_aprobados"]}
            self.assertEqual(codigos_aprobados, {"BD1", "PROG2", "SO1"})

            # El promedio ponderado oficial (92.33) toma sólo cursos con nota numérica de actas cerradas
            self.assertEqual(summary["promedio_ponderado"], 92.33)

    # --------------------------------------------------------------------------
    # 6. Solvencia Financiera: Casos Borde con Fixture Controlado
    # --------------------------------------------------------------------------
    def test_20_financial_solvency_isolated_fixtures(self):
        """Verifica todas las reglas de negocio de solvencia: sin historial, anuladas, parciales y futuras."""
        engine = create_engine("sqlite:///:memory:")
        TestSession = sessionmaker(bind=engine)

        # Crear esquema mínimo para evaluar la consulta de solvencia y actas
        with engine.begin() as conn:
            conn.execute(text("""
                CREATE TABLE CUOTA (
                    id_cuota INTEGER PRIMARY KEY,
                    id_estudiante INTEGER NOT NULL,
                    periodo_cobro VARCHAR(30) NOT NULL,
                    monto NUMERIC(10,2) NOT NULL,
                    fecha_vencimiento DATE NOT NULL,
                    estado VARCHAR(20) NOT NULL
                );
            """))
            conn.execute(text("""
                CREATE TABLE PAGO (
                    id_pago INTEGER PRIMARY KEY,
                    id_cuota INTEGER NOT NULL,
                    monto NUMERIC(10,2) NOT NULL
                );
            """))
            conn.execute(text("""
                CREATE TABLE ASIGNACION (id_asignacion INTEGER PRIMARY KEY, id_estudiante INTEGER, id_seccion INTEGER);
            """))
            conn.execute(text("""
                CREATE TABLE DETALLE_ACTA (id_detalle INTEGER PRIMARY KEY, id_acta INTEGER, id_asignacion INTEGER, nota_final NUMERIC(5,2), estado_resultado VARCHAR(20));
            """))
            conn.execute(text("""
                CREATE TABLE ACTA_SECCION (id_acta INTEGER PRIMARY KEY, id_seccion INTEGER, estado VARCHAR(20));
            """))
            conn.execute(text("""
                CREATE TABLE SECCION (id_seccion INTEGER PRIMARY KEY, id_curso INTEGER, id_periodo INTEGER);
            """))
            conn.execute(text("""
                CREATE TABLE CURSO (id_curso INTEGER PRIMARY KEY, codigo VARCHAR(20), nombre VARCHAR(100), creditos INTEGER);
            """))
            conn.execute(text("""
                CREATE TABLE PERIODO_ACADEMICO (id_periodo INTEGER PRIMARY KEY, anio INTEGER, ciclo VARCHAR(20));
            """))
            conn.execute(text("""
                CREATE TABLE EQUIVALENCIA (id_equivalencia INTEGER PRIMARY KEY, id_estudiante INTEGER, id_curso_reconocido INTEGER, fecha DATE, observacion VARCHAR(200));
            """))

            # Poblar datos de prueba financieros:
            # Estudiante 101: Sin cuotas (historial vacío)
            # Estudiante 102: Cuota vencida pero ANULADA
            conn.execute(text("INSERT INTO CUOTA VALUES (1, 102, '2025-01', 500.00, '2025-01-10', 'ANULADA');"))
            # Estudiante 103: Cuota vencida 500 con pago parcial 200 (saldo 300)
            conn.execute(text("INSERT INTO CUOTA VALUES (2, 103, '2025-01', 500.00, '2025-01-10', 'PENDIENTE');"))
            conn.execute(text("INSERT INTO PAGO VALUES (1, 2, 200.00);"))
            # Estudiante 104: Cuota vencida 500 con pago completo 500 (saldo 0)
            conn.execute(text("INSERT INTO CUOTA VALUES (3, 104, '2025-01', 500.00, '2025-01-10', 'PAGADA');"))
            conn.execute(text("INSERT INTO PAGO VALUES (2, 3, 500.00);"))
            # Estudiante 105: Cuota NO vencida (vence en 2099) sin pagar
            conn.execute(text("INSERT INTO CUOTA VALUES (4, 105, '2099-01', 500.00, '2099-12-31', 'PENDIENTE');"))

        with TestSession() as session:
            # 1. Estudiante 101: Sin historial financiero -> SOLVENTE
            res_101 = student_service.get_student_academic_summary(101, db_session=session)
            self.assertEqual(res_101["estado_solvencia"], "SOLVENTE")
            self.assertEqual(res_101["deuda_vencida"], 0.0)
            self.assertEqual(res_101["saldo_total_pendiente"], 0.0)
            self.assertEqual(res_101["cuotas_vencidas_count"], 0)

            # 2. Estudiante 102: Cuota vencida pero ANULADA -> SOLVENTE
            res_102 = student_service.get_student_academic_summary(102, db_session=session)
            self.assertEqual(res_102["estado_solvencia"], "SOLVENTE")
            self.assertEqual(res_102["deuda_vencida"], 0.0)
            self.assertEqual(res_102["saldo_total_pendiente"], 0.0)

            # 3. Estudiante 103: Cuota vencida con pago parcial (deuda 300) -> INSOLVENTE
            res_103 = student_service.get_student_academic_summary(103, db_session=session)
            self.assertEqual(res_103["estado_solvencia"], "INSOLVENTE")
            self.assertEqual(res_103["deuda_vencida"], 300.0)
            self.assertEqual(res_103["saldo_total_pendiente"], 300.0)
            self.assertEqual(res_103["cuotas_vencidas_count"], 1)

            # 4. Estudiante 104: Cuota vencida totalmente pagada -> SOLVENTE
            res_104 = student_service.get_student_academic_summary(104, db_session=session)
            self.assertEqual(res_104["estado_solvencia"], "SOLVENTE")
            self.assertEqual(res_104["deuda_vencida"], 0.0)
            self.assertEqual(res_104["saldo_total_pendiente"], 0.0)

            # 5. Estudiante 105: Cuota futura (no vencida) sin pagar -> SOLVENTE (deuda vencida 0, saldo total 500)
            res_105 = student_service.get_student_academic_summary(105, db_session=session)
            self.assertEqual(res_105["estado_solvencia"], "SOLVENTE")
            self.assertEqual(res_105["deuda_vencida"], 0.0)
            self.assertEqual(res_105["saldo_total_pendiente"], 500.0)
            self.assertEqual(res_105["cuotas_vencidas_count"], 0)

    # --------------------------------------------------------------------------
    # 7. Robustez de Búsqueda y Manejo de Inactivos
    # --------------------------------------------------------------------------
    def test_21_search_and_filter_robustness(self):
        """Verifica robustez ante búsquedas vacías, espacios, caracteres y filtros de inactivos."""
        with self.app.app_context():
            # Búsqueda con espacios o vacía retorna todos sin error
            res_empty = student_service.list_students(search="   ")
            self.assertEqual(res_empty["total"], 14)

            # Búsqueda con texto sin coincidencias
            res_none = student_service.list_students(search="ZZZ_NO_EXISTE")
            self.assertEqual(res_none["total"], 0)
            self.assertEqual(len(res_none["items"]), 0)

            # Listado de carreras con y sin inactivas
            res_carreras = career_service.list_careers(include_inactive=True)
            self.assertEqual(res_carreras["total"], 2)

            res_carreras_act = career_service.list_careers(include_inactive=False)
            self.assertEqual(res_carreras_act["total"], 2)


if __name__ == "__main__":
    unittest.main()
