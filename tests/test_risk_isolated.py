"""Pruebas aisladas del reporte de zona de riesgo (HU-EDU-03).

Se ejecutan sobre SQLite en memoria para no tocar el Oracle principal.
"""

import unittest
from datetime import date, datetime

from app import create_app
from app.config import Config
from app.models.academic import (
    CarreraPrograma,
    Curso,
    Estudiante,
    EstudiantePensum,
    Pensum,
)
from app.models.base import Base
from app.models.evaluation import (
    ActividadEvaluativa,
    Asistencia,
    NotaActividad,
    SesionClase,
)
from app.models.operations import (
    Asignacion,
    IntentoAsignacion,
    PeriodoAcademico,
    Seccion,
)
from app.services import risk_service


class TestConfig(Config):
    """SQLite en memoria: las pruebas de servicio nunca tocan Oracle."""

    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class TestRiskIsolated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(TestConfig)
        cls.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        Base.metadata.create_all(cls.app.extensions["db_engine"])
        cls._dpi_contador = 1

        with cls.app.app_context():
            session = cls.app.extensions["db_session_factory"]()
            try:
                periodo = PeriodoAcademico(
                    anio=2026, ciclo="PRIM",
                    fecha_inicio=date(2026, 1, 1),
                    fecha_fin=date(2026, 6, 30),
                    estado="ACTIVO",
                )
                carrera = CarreraPrograma(
                    codigo="RIS-01", nombre="Carrera de prueba", tipo="CARRERA_TECNICA",
                    estado="ACTIVO",
                )
                pensum = None
                curso = Curso(
                    codigo="RIS-C1", nombre="Curso de riesgo", creditos=3,
                    horas_teoricas=3, horas_practicas=0,
                )
                session.add_all([periodo, carrera, curso])
                session.flush()
                pensum = Pensum(
                    id_programa=carrera.id_programa, version="2026", anio_vigencia=2026,
                    estado="VIGENTE",
                )
                session.add(pensum)
                session.flush()

                seccion = Seccion(
                    id_curso=curso.id_curso, id_periodo=periodo.id_periodo,
                    codigo="RIS-A", modalidad="PRESENCIAL",
                    cupo_maximo=20, cupo_disponible=20, estado="ABIERTA",
                )
                seccion_sin_sesiones = Seccion(
                    id_curso=curso.id_curso, id_periodo=periodo.id_periodo,
                    codigo="RIS-B", modalidad="PRESENCIAL",
                    cupo_maximo=5, cupo_disponible=5, estado="ABIERTA",
                )
                session.add_all([seccion, seccion_sin_sesiones])
                session.flush()

                # Actividad entregada antes del punto medio (2026-03-31) y otra después.
                actividad_primera = ActividadEvaluativa(
                    id_seccion=seccion.id_seccion, tipo="TAREA", nombre="Primera mitad",
                    ponderacion=40, fecha_entrega=datetime(2026, 2, 1),
                )
                actividad_segunda = ActividadEvaluativa(
                    id_seccion=seccion.id_seccion, tipo="TAREA", nombre="Segunda mitad",
                    ponderacion=60, fecha_entrega=datetime(2026, 5, 1),
                )
                session.add_all([actividad_primera, actividad_segunda])
                session.flush()

                # Tres sesiones antes del punto medio y una después.
                sesiones = []
                for indice, fecha in enumerate(
                    [datetime(2026, 2, 10), datetime(2026, 3, 1), datetime(2026, 3, 30)],
                    start=1,
                ):
                    item = SesionClase(
                        id_seccion=seccion.id_seccion, fecha=fecha, tema=f"Clase {indice}"
                    )
                    session.add(item)
                    sesiones.append(item)
                sesion_posterior = SesionClase(
                    id_seccion=seccion.id_seccion, fecha=datetime(2026, 4, 10),
                    tema="Clase posterior",
                )
                session.add(sesion_posterior)
                session.flush()

                def crear_estudiante(carne, carrera_activa):
                    estudiante = Estudiante(
                        carne=carne, dpi=f"8888888{cls._dpi_contador:06d}",
                        nombres="Estudiante", apellidos=carne,
                        correo_institucional=f"{carne.lower()}@example.com",
                    )
                    cls._dpi_contador += 1
                    session.add(estudiante)
                    session.flush()
                    if carrera_activa:
                        session.add(EstudiantePensum(
                            id_estudiante=estudiante.id_estudiante,
                            id_pensum=pensum.id_pensum,
                            fecha_ingreso=date(2026, 1, 5), estado="ACTIVO",
                        ))
                    intento = IntentoAsignacion(
                        id_estudiante=estudiante.id_estudiante,
                        id_seccion=seccion.id_seccion,
                        fecha_hora=datetime(2026, 1, 6), resultado="ACEPTADO",
                    )
                    session.add(intento)
                    session.flush()
                    asignacion = Asignacion(
                        id_estudiante=estudiante.id_estudiante,
                        id_seccion=seccion.id_seccion,
                        id_intento=intento.id_intento,
                        fecha_asignacion=datetime(2026, 1, 6), estado="ACTIVA",
                    )
                    session.add(asignacion)
                    session.flush()
                    return estudiante, asignacion

                _, asig_riesgo = crear_estudiante("RIS0001", True)
                _, asig_justo = crear_estudiante("RIS0002", True)
                _, asig_alto = crear_estudiante("RIS0003", False)
                _, asig_sin_notas = crear_estudiante("RIS0004", False)

                # Estudiante de la segunda sección, sin sesiones de clase.
                estudiante_sin_asistencia = Estudiante(
                    carne="RIS0005", dpi="888888880005", nombres="Estudiante",
                    apellidos="RIS0005", correo_institucional="ris0005@example.com",
                )
                session.add(estudiante_sin_asistencia)
                session.flush()
                intento = IntentoAsignacion(
                    id_estudiante=estudiante_sin_asistencia.id_estudiante,
                    id_seccion=seccion_sin_sesiones.id_seccion,
                    fecha_hora=datetime(2026, 1, 6), resultado="ACEPTADO",
                )
                session.add(intento)
                session.flush()
                asig_sin_asistencia = Asignacion(
                    id_estudiante=estudiante_sin_asistencia.id_estudiante,
                    id_seccion=seccion_sin_sesiones.id_seccion,
                    id_intento=intento.id_intento,
                    fecha_asignacion=datetime(2026, 1, 6), estado="ACTIVA",
                )
                session.add(asig_sin_asistencia)
                session.flush()
                session.add(NotaActividad(
                    id_asignacion=asig_sin_asistencia.id_asignacion,
                    id_actividad=actividad_primera.id_actividad, nota_obtenida=10,
                ))
                session.flush()

                # Notas: solo la primera mitad computa para la zona.
                session.add_all([
                    NotaActividad(id_asignacion=asig_riesgo.id_asignacion,
                                  id_actividad=actividad_primera.id_actividad, nota_obtenida=20),
                    NotaActividad(id_asignacion=asig_riesgo.id_asignacion,
                                  id_actividad=actividad_segunda.id_actividad, nota_obtenida=50),
                    NotaActividad(id_asignacion=asig_justo.id_asignacion,
                                  id_actividad=actividad_primera.id_actividad, nota_obtenida=31),
                    NotaActividad(id_asignacion=asig_justo.id_asignacion,
                                  id_actividad=actividad_segunda.id_actividad, nota_obtenida=0),
                    NotaActividad(id_asignacion=asig_alto.id_asignacion,
                                  id_actividad=actividad_primera.id_actividad, nota_obtenida=35),
                ])

                # Asistencia: solo las tres sesiones de la primera mitad cuentan.
                for indice, estado in enumerate(["PRESENTE", "AUSENTE", "PRESENTE"]):
                    session.add(Asistencia(
                        id_asignacion=asig_riesgo.id_asignacion,
                        id_sesion=sesiones[indice].id_sesion, estado=estado,
                    ))
                # Ausencia en una sesión posterior: no debe contar.
                session.add(Asistencia(
                    id_asignacion=asig_riesgo.id_asignacion,
                    id_sesion=sesion_posterior.id_sesion, estado="AUSENTE",
                ))
                for indice, estado in enumerate(["PRESENTE", "PRESENTE", "TARDE"]):
                    session.add(Asistencia(
                        id_asignacion=asig_justo.id_asignacion,
                        id_sesion=sesiones[indice].id_sesion, estado=estado,
                    ))
                for indice, estado in enumerate(["PRESENTE", "JUSTIFICADA", "PRESENTE"]):
                    session.add(Asistencia(
                        id_asignacion=asig_alto.id_asignacion,
                        id_sesion=sesiones[indice].id_sesion, estado=estado,
                    ))
                for indice in range(3):
                    session.add(Asistencia(
                        id_asignacion=asig_sin_notas.id_asignacion,
                        id_sesion=sesiones[indice].id_sesion, estado="AUSENTE",
                    ))

                session.commit()
                cls.id_periodo = periodo.id_periodo
                cls.id_carrera = carrera.id_programa
                cls.id_seccion = seccion.id_seccion
                cls.id_seccion_sin_sesiones = seccion_sin_sesiones.id_seccion
                cls.id_asig_riesgo = asig_riesgo.id_asignacion
                cls.id_asig_justo = asig_justo.id_asignacion
                cls.id_asig_alto = asig_alto.id_asignacion
                cls.id_asig_sin_notas = asig_sin_notas.id_asignacion
                cls.id_asig_sin_asistencia = asig_sin_asistencia.id_asignacion
            finally:
                session.close()

        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.app.extensions["db_engine"].dispose()

    def _reporte(self, **kwargs):
        with self.app.app_context():
            return risk_service.reporte_riesgo(**kwargs)

    def test_punto_medio_es_el_trunc_de_la_mitad_del_periodo(self):
        with self.app.app_context():
            periodo = self.app.extensions["db_session_factory"]().get(
                PeriodoAcademico, self.id_periodo
            )
            self.assertEqual(risk_service.punto_medio_periodo(periodo), date(2026, 4, 1))

    def test_solo_los_estudiantes_en_riesgo_aparecen_por_defecto(self):
        payload = self._reporte()
        self.assertEqual(payload["periodo"].id_periodo, self.id_periodo)
        self.assertEqual(payload["punto_medio"], date(2026, 4, 1))
        ids = [fila["id_asignacion"] for fila in payload["filas"]]
        self.assertIn(self.id_asig_riesgo, ids)
        self.assertIn(self.id_asig_sin_notas, ids)
        self.assertIn(self.id_asig_sin_asistencia, ids)
        self.assertNotIn(self.id_asig_justo, ids)
        self.assertNotIn(self.id_asig_alto, ids)

    def test_una_zona_de_31_puntos_no_es_riesgo(self):
        payload = self._reporte(solo_riesgo=False)
        fila = next(
            item for item in payload["filas"]
            if item["id_asignacion"] == self.id_asig_justo
        )
        self.assertEqual(float(fila["zona"]), 31.0)
        self.assertFalse(fila["en_riesgo"])

    def test_la_zona_solo_suma_las_actividades_de_la_primera_mitad(self):
        payload = self._reporte(solo_riesgo=False)
        fila = next(
            item for item in payload["filas"]
            if item["id_asignacion"] == self.id_asig_riesgo
        )
        # 20 (primera mitad) + 50 (segunda mitad) = 70, pero la zona es 20.
        self.assertEqual(float(fila["zona"]), 20.0)
        self.assertTrue(fila["en_riesgo"])

    def test_inasistencias_y_porcentaje_de_asistencia_de_la_primera_mitad(self):
        payload = self._reporte(solo_riesgo=False)
        fila = next(
            item for item in payload["filas"]
            if item["id_asignacion"] == self.id_asig_riesgo
        )
        # 2 de 3 sesiones asistidas; la ausencia posterior a la primera mitad no cuenta.
        self.assertEqual(fila["inasistencias"], 1)
        self.assertEqual(fila["sesiones"], 3)
        self.assertAlmostEqual(fila["porcentaje_asistencia"], 66.67, places=2)
        self.assertTrue(fila["has_sesiones"])

    def test_ausencias_en_sesiones_posteriores_no_cuentan(self):
        payload = self._reporte(solo_riesgo=False)
        fila = next(
            item for item in payload["filas"]
            if item["id_asignacion"] == self.id_asig_sin_notas
        )
        self.assertEqual(fila["inasistencias"], 3)
        self.assertEqual(float(fila["zona"]), 0.0)
        self.assertTrue(fila["en_riesgo"])

    def test_estudiante_sin_sesiones_no_reporta_cero_porcentual(self):
        payload = self._reporte(solo_riesgo=False)
        fila = next(
            item for item in payload["filas"]
            if item["id_asignacion"] == self.id_asig_sin_asistencia
        )
        self.assertFalse(fila["has_sesiones"])
        self.assertEqual(fila["porcentaje_asistencia"], 0.0)
        self.assertEqual(fila["inasistencias"], 0)
        self.assertEqual(float(fila["zona"]), 10.0)

    def test_filtro_por_carrera(self):
        payload = self._reporte(id_carrera=self.id_carrera, solo_riesgo=False)
        ids = [fila["id_asignacion"] for fila in payload["filas"]]
        self.assertIn(self.id_asig_riesgo, ids)
        self.assertIn(self.id_asig_justo, ids)
        self.assertNotIn(self.id_asig_alto, ids)
        for fila in payload["filas"]:
            self.assertEqual(fila["carrera"], "Carrera de prueba")

    def test_filtro_por_carrera_sin_coincidencias(self):
        payload = self._reporte(id_carrera=999999, solo_riesgo=False)
        self.assertEqual(payload["filas"], [])

    def test_filtro_por_seccion(self):
        payload = self._reporte(id_seccion=self.id_seccion_sin_sesiones, solo_riesgo=False)
        ids = [fila["id_asignacion"] for fila in payload["filas"]]
        self.assertEqual(ids, [self.id_asig_sin_asistencia])

    def test_filtro_por_seccion_sin_coincidencias(self):
        payload = self._reporte(id_seccion=999999, solo_riesgo=False)
        self.assertEqual(payload["filas"], [])

    def test_ruta_del_reporte_responde(self):
        with self.app.app_context():
            response = self.client.get("/operaciones/reportes/riesgo")
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"zona de riesgo", response.data)

            response = self.client.get(
                "/operaciones/reportes/riesgo?solo_riesgo=0&id_carrera=999999"
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn(
                "No hay estudiantes que cumplan los criterios indicados".encode(),
                response.data,
            )


if __name__ == "__main__":
    unittest.main()
