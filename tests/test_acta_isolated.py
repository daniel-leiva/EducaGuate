"""Pruebas aisladas del cierre definitivo de actas (HU-EDU-05).

Se ejecutan sobre SQLite en memoria para no tocar el Oracle principal. La
validación de los triggers reales de Oracle (ORA-20009..ORA-20013) se hace en
el entorno aislado `EDUCA_TEST`, en `tests/test_acta_oracle.py`.
"""

import datetime
import unittest

from app import create_app
from app.config import Config
from app.models.academic import Curso, Estudiante
from app.models.base import Base
from app.models.evaluation import (
    ActividadEvaluativa,
    ActaSeccion,
    Asistencia,
    DetalleActa,
    NotaActividad,
    SesionClase,
)
from app.models.operations import (
    Asignacion,
    IntentoAsignacion,
    PeriodoAcademico,
    Seccion,
)
from app.services import acta_service


class TestConfig(Config):
    """SQLite en memoria: las pruebas de servicio nunca tocan Oracle."""

    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class TestActaIsolated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(TestConfig)
        cls.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        Base.metadata.create_all(cls.app.extensions["db_engine"])

        with cls.app.app_context():
            session = cls.app.extensions["db_session_factory"]()
            try:
                course = Curso(
                    codigo="ACTA-01", nombre="Curso de actas", creditos=3,
                    horas_teoricas=3, horas_practicas=0,
                )
                period = PeriodoAcademico(
                    anio=2026, ciclo="ACTA",
                    fecha_inicio=datetime.date(2026, 1, 1),
                    fecha_fin=datetime.date(2026, 6, 30),
                    estado="ACTIVO",
                )
                student = Estudiante(
                    carne="ACTA-ST-1", dpi="1234567890124",
                    nombres="Alma", apellidos="Actas",
                    correo_institucional="alma.actas@example.com",
                )
                session.add_all([course, period, student])
                session.flush()

                section = Seccion(
                    id_curso=course.id_curso, id_periodo=period.id_periodo,
                    codigo="ACTA-A", modalidad="PRESENCIAL",
                    cupo_maximo=10, cupo_disponible=9, estado="ABIERTA",
                )
                session.add(section)
                session.flush()

                attempt = IntentoAsignacion(
                    id_estudiante=student.id_estudiante, id_seccion=section.id_seccion,
                    fecha_hora=datetime.datetime(2026, 1, 2), resultado="ACEPTADO",
                )
                session.add(attempt)
                session.flush()
                assignment = Asignacion(
                    id_estudiante=student.id_estudiante, id_seccion=section.id_seccion,
                    id_intento=attempt.id_intento,
                    fecha_asignacion=datetime.datetime(2026, 1, 2), estado="ACTIVA",
                )
                session.add(assignment)
                session.flush()

                first = ActividadEvaluativa(
                    id_seccion=section.id_seccion, tipo="TAREA", nombre="Tarea 1",
                    ponderacion=60, fecha_entrega=datetime.datetime(2026, 2, 1),
                )
                second = ActividadEvaluativa(
                    id_seccion=section.id_seccion, tipo="EXAMEN_PARCIAL", nombre="Parcial",
                    ponderacion=40, fecha_entrega=datetime.datetime(2026, 6, 1),
                )
                session.add_all([first, second])
                session.flush()

                class_session = SesionClase(
                    id_seccion=section.id_seccion,
                    fecha=datetime.datetime(2026, 2, 3), tema="Repaso",
                )
                session.add(class_session)
                session.flush()
                session.add(Asistencia(
                    id_asignacion=assignment.id_asignacion,
                    id_sesion=class_session.id_sesion, estado="PRESENTE",
                ))
                session.add(NotaActividad(
                    id_asignacion=assignment.id_asignacion,
                    id_actividad=first.id_actividad, nota_obtenida=45,
                ))

                # Segunda sección con ponderaciones incompletas (60) para probar
                # el bloqueo de ORA-20012 antes de llegar a la base de datos.
                other_section = Seccion(
                    id_curso=course.id_curso, id_periodo=period.id_periodo,
                    codigo="ACTA-B", modalidad="PRESENCIAL",
                    cupo_maximo=5, cupo_disponible=5, estado="ABIERTA",
                )
                session.add(other_section)
                session.flush()
                session.add(ActividadEvaluativa(
                    id_seccion=other_section.id_seccion, tipo="TAREA", nombre="Única",
                    ponderacion=60, fecha_entrega=datetime.datetime(2026, 2, 1),
                ))

                session.commit()
                cls.section_id = section.id_seccion
                cls.assignment_id = assignment.id_asignacion
                cls.other_section_id = other_section.id_seccion
                cls.activity_id = first.id_actividad
            finally:
                session.close()

        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.app.extensions["db_engine"].dispose()

    def setUp(self):
        """Cada prueba parte de un acta inexistente para no depender del orden."""
        with self.app.app_context():
            session = self.app.extensions["db_session_factory"]()
            try:
                session.query(DetalleActa).delete()
                session.query(ActaSeccion).delete()
                session.commit()
            finally:
                session.close()

    def _session(self):
        return self.app.extensions["db_session_factory"]()

    def _cerrar_acta(self):
        acta_service.preparar_acta(self.section_id)
        acta_service.guardar_detalle(self.assignment_id, 88, 95)
        return acta_service.cerrar_acta(self.section_id)

    def test_acta_se_crea_abierta_y_se_consulta(self):
        with self.app.app_context():
            payload = acta_service.preparar_acta(self.section_id)
            self.assertEqual(payload["estado_acta"], "ABIERTA")
            self.assertEqual(payload["pendientes"], 1)
            self.assertEqual(len(payload["filas"]), 1)
            fila = payload["filas"][0]
            self.assertEqual(fila["carne"], "ACTA-ST-1")
            self.assertEqual(float(fila["zona"]), 45.0)
            self.assertFalse(fila["tiene_detalle"])
            self.assertIsNone(fila["nota_final"])

            consulta = acta_service.consultar_acta(self.section_id)
            self.assertEqual(consulta["estado_acta"], "ABIERTA")
            self.assertEqual(float(consulta["ponderacion_total"]), 100.0)

    def test_detalle_deriva_el_estado_resultado_con_la_regla_61_80(self):
        with self.app.app_context():
            acta_service.preparar_acta(self.section_id)
            acta_service.guardar_detalle(self.assignment_id, 61, 80)
            payload = acta_service.consultar_acta(self.section_id)
            self.assertEqual(payload["filas"][0]["estado_resultado"], "APROBADO")

            acta_service.guardar_detalle(self.assignment_id, 60.5, 80)
            payload = acta_service.consultar_acta(self.section_id)
            self.assertEqual(payload["filas"][0]["estado_resultado"], "REPROBADO")

            acta_service.guardar_detalle(self.assignment_id, 90, 79.99)
            payload = acta_service.consultar_acta(self.section_id)
            self.assertEqual(payload["filas"][0]["estado_resultado"], "REPROBADO")

    def test_detalle_rechaza_valores_fuera_de_rango(self):
        with self.app.app_context():
            acta_service.preparar_acta(self.section_id)
            with self.assertRaises(ValueError):
                acta_service.guardar_detalle(self.assignment_id, 101, 80)
            with self.assertRaises(ValueError):
                acta_service.guardar_detalle(self.assignment_id, 50, -1)

    def test_cierre_exige_ponderaciones_de_100(self):
        with self.app.app_context():
            acta_service.preparar_acta(self.other_section_id)
            with self.assertRaises(ValueError) as ctx:
                acta_service.cerrar_acta(self.other_section_id)
            self.assertIn("100 puntos", str(ctx.exception))
            payload = acta_service.consultar_acta(self.other_section_id)
            self.assertEqual(payload["estado_acta"], "ABIERTA")
            self.assertFalse(payload["puede_cerrar"])

    def test_cierre_exige_un_detalle_por_asignacion_no_anulada(self):
        with self.app.app_context():
            acta_service.preparar_acta(self.section_id)
            with self.assertRaises(ValueError) as ctx:
                acta_service.cerrar_acta(self.section_id)
            self.assertIn("detalle", str(ctx.exception))
            payload = acta_service.consultar_acta(self.section_id)
            self.assertEqual(payload["estado_acta"], "ABIERTA")
            self.assertEqual(payload["pendientes"], 1)

    def test_cierre_valido_deja_el_acta_cerrada_y_definitiva(self):
        with self.app.app_context():
            payload = self._cerrar_acta()
            self.assertEqual(payload["estado_acta"], "CERRADA")
            self.assertIsNotNone(payload["acta"]["fecha_cierre"])
            self.assertFalse(payload["puede_cerrar"])

            consulta = acta_service.consultar_acta(self.section_id)
            self.assertEqual(consulta["estado_acta"], "CERRADA")
            self.assertEqual(consulta["filas"][0]["estado_resultado"], "APROBADO")

    def test_no_se_puede_modificar_el_detalle_tras_el_cierre(self):
        with self.app.app_context():
            self._cerrar_acta()
            with self.assertRaises(ValueError) as ctx:
                acta_service.guardar_detalle(self.assignment_id, 10, 10)
            self.assertIn("cerrada", str(ctx.exception).lower())

    def test_no_se_puede_reabrir_un_acta_cerrada(self):
        with self.app.app_context():
            self._cerrar_acta()
            with self.assertRaises(ValueError) as ctx:
                acta_service.cerrar_acta(self.section_id)
            self.assertIn("definitiva", str(ctx.exception).lower())

    def test_rollback_no_deja_el_acta_cerrada_ni_pierde_detalles(self):
        with self.app.app_context():
            acta_service.preparar_acta(self.section_id)
            acta_service.guardar_detalle(self.assignment_id, 88, 95)
            session = self._session()
            try:
                acta_service.cerrar_acta(self.section_id, db_session=session)
                session.flush()
                session.rollback()
            finally:
                session.close()

            payload = acta_service.consultar_acta(self.section_id)
            self.assertEqual(payload["estado_acta"], "ABIERTA")
            self.assertEqual(float(payload["filas"][0]["nota_final"]), 88.0)
            self.assertEqual(payload["filas"][0]["estado_resultado"], "APROBADO")

    def test_ruta_de_acta_consulta_guarda_y_cierra(self):
        with self.app.app_context():
            response = self.client.get(f"/operaciones/secciones/{self.section_id}/acta")
            self.assertEqual(response.status_code, 200)

            # El detalle exige un acta ABIERTA: primero se crea.
            response = self.client.post(
                f"/operaciones/secciones/{self.section_id}/acta/crear"
            )
            self.assertEqual(response.status_code, 302)

            response = self.client.post(
                f"/operaciones/secciones/{self.section_id}/acta/detalle",
                data={
                    "id_asignacion": self.assignment_id,
                    "nota_final": "77",
                    "porcentaje_asistencia": "90",
                },
            )
            self.assertEqual(response.status_code, 302)

            session = self._session()
            try:
                detalle = session.get(DetalleActa, self.assignment_id)
                self.assertEqual(float(detalle.nota_final), 77.0)
                self.assertEqual(detalle.estado_resultado, "APROBADO")
            finally:
                session.close()

            response = self.client.get(f"/operaciones/secciones/{self.section_id}/acta/cerrar")
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"Cerrar acta definitivamente", response.data)

    def test_ruta_de_acta_de_una_seccion_inexistente(self):
        with self.app.app_context():
            response = self.client.get("/operaciones/secciones/999999/acta")
            self.assertEqual(response.status_code, 302)


if __name__ == "__main__":
    unittest.main()
