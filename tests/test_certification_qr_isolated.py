"""Pruebas aisladas de la certificación con QR verificable (HU-EDU-04).

Se ejecutan sobre SQLite en memoria para no tocar el Oracle principal.
"""

import unittest
from datetime import date, datetime
from decimal import Decimal

from app import create_app
from app.config import Config
from app.models.academic import Curso, Estudiante
from app.models.base import Base
from app.models.evaluation import ActaSeccion, DetalleActa
from app.models.financial import Cuota, Pago
from app.models.operations import (
    Asignacion,
    IntentoAsignacion,
    PeriodoAcademico,
    Seccion,
)
from app.services import certification_service, qr_service


class TestConfig(Config):
    """SQLite en memoria: las pruebas de servicio nunca tocan Oracle."""

    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class TestCertificationQrIsolated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app(TestConfig)
        cls.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        Base.metadata.create_all(cls.app.extensions["db_engine"])

        with cls.app.app_context():
            session = cls.app.extensions["db_session_factory"]()
            try:
                periodo = PeriodoAcademico(
                    anio=2026, ciclo="PRIM",
                    fecha_inicio=date(2026, 1, 1),
                    fecha_fin=date(2026, 6, 30),
                    estado="ACTIVO",
                )
                session.add(periodo)
                session.flush()

                curso_aprobado = Curso(
                    codigo="C-APRO", nombre="Curso Aprobado", creditos=3,
                    horas_teoricas=3, horas_practicas=0,
                )
                curso_reprobado = Curso(
                    codigo="C-REPR", nombre="Curso No Aprobado", creditos=3,
                    horas_teoricas=3, horas_practicas=0,
                )
                session.add_all([curso_aprobado, curso_reprobado])
                session.flush()

                seccion_aprobada = Seccion(
                    id_curso=curso_aprobado.id_curso, id_periodo=periodo.id_periodo,
                    codigo="C-APRO-A", modalidad="PRESENCIAL",
                    cupo_maximo=20, cupo_disponible=20, estado="CERRADA",
                )
                seccion_reprobada = Seccion(
                    id_curso=curso_reprobado.id_curso, id_periodo=periodo.id_periodo,
                    codigo="C-REPR-A", modalidad="PRESENCIAL",
                    cupo_maximo=20, cupo_disponible=20, estado="CERRADA",
                )
                session.add_all([seccion_aprobada, seccion_reprobada])
                session.flush()

                # Datos personales sensibles: no pueden aparecer en la vista pública.
                estudiante = Estudiante(
                    carne="CERT0001", dpi="999988887777",
                    nombres="Certificación", apellidos="Prueba",
                    correo_institucional="dato.sensible@example.com",
                    telefono="+50255556666",
                    direccion="Calle Datos Sensibles 123",
                )
                session.add(estudiante)
                session.flush()

                def crear_asignacion(seccion, codigo):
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
                    acta = ActaSeccion(
                        id_seccion=seccion.id_seccion,
                        estado="CERRADA",
                        fecha_cierre=datetime(2026, 6, 30, 12, 0, 0),
                    )
                    session.add(acta)
                    session.flush()
                    session.add(DetalleActa(
                        id_asignacion=asignacion.id_asignacion,
                        id_acta=acta.id_acta,
                        nota_final=85 if codigo == "C-APRO" else 40,
                        porcentaje_asistencia=90 if codigo == "C-APRO" else 55,
                        estado_resultado="APROBADO" if codigo == "C-APRO" else "REPROBADO",
                    ))
                    session.flush()
                    return asignacion

                crear_asignacion(seccion_aprobada, "C-APRO")
                crear_asignacion(seccion_reprobada, "C-REPR")
                session.commit()

                # Estudiante solvente con una cuota vencida pero pagada.
                estudiante_solvente_cuota = Estudiante(
                    carne="CERT0002", dpi="999988887778",
                    nombres="Solvente", apellidos="Con Cuota",
                    correo_institucional="solvente@example.com",
                )
                session.add(estudiante_solvente_cuota)
                session.flush()
                cuota_pagada = Cuota(
                    id_estudiante=estudiante_solvente_cuota.id_estudiante,
                    periodo_cobro="2026-01", monto=Decimal("500.00"),
                    fecha_vencimiento=date(2026, 1, 31), estado="PENDIENTE",
                )
                session.add(cuota_pagada)
                session.flush()
                session.add(Pago(
                    id_cuota=cuota_pagada.id_cuota, monto=Decimal("500.00"),
                    referencia="PAGO-SOLVENTE-001", medio="TRANSFERENCIA",
                ))

                # Estudiante insolvente: cuota vencida sin pagar.
                estudiante_insolvente = Estudiante(
                    carne="CERT0003", dpi="999988887779",
                    nombres="Insolvente", apellidos="Con Cuota",
                    correo_institucional="insolvente@example.com",
                )
                session.add(estudiante_insolvente)
                session.flush()
                session.add(Cuota(
                    id_estudiante=estudiante_insolvente.id_estudiante,
                    periodo_cobro="2026-01", monto=Decimal("750.00"),
                    fecha_vencimiento=date(2026, 1, 31), estado="PENDIENTE",
                ))
                session.flush()
                session.commit()

                cls.id_estudiante = estudiante.id_estudiante
                cls.id_estudiante_solvente_cuota = estudiante_solvente_cuota.id_estudiante
                cls.id_estudiante_insolvente = estudiante_insolvente.id_estudiante
            finally:
                session.close()

        cls.client = cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.app.extensions["db_engine"].dispose()

    def setUp(self):
        with self.app.app_context():
            self.id_certificacion = certification_service.create_certificacion(
                self.id_estudiante, {"tipo": "Certificación de estudios"}
            )
            self.certificacion = certification_service.get_certificacion(
                self.id_certificacion
            )

    def test_emision_genera_codigo_y_token_unicos(self):
        self.assertEqual(self.certificacion.estado, "EMITIDA")
        self.assertTrue(self.certificacion.codigo_verificacion.startswith("CERT-"))
        self.assertTrue(self.certificacion.token_qr.startswith("EG-CERT-"))
        self.assertNotEqual(self.certificacion.codigo_verificacion, self.certificacion.token_qr)

    def test_estudiante_solvente_con_cuota_pagada_puede_emitir(self):
        with self.app.app_context():
            id_cert = certification_service.create_certificacion(
                self.id_estudiante_solvente_cuota, {"tipo": "Certificación de estudios"}
            )
            cert = certification_service.get_certificacion(id_cert)
        self.assertEqual(cert.estado, "EMITIDA")

    def test_estudiante_insolvente_no_puede_emitir(self):
        with self.app.app_context():
            with self.assertRaises(ValueError) as ctx:
                certification_service.create_certificacion(
                    self.id_estudiante_insolvente, {"tipo": "Certificación de estudios"}
                )
        self.assertIn("No se puede emitir la certificación", str(ctx.exception))
        self.assertIn("cuotas vencidas", str(ctx.exception))

    def test_rechazo_por_insolvencia_no_crea_certificacion(self):
        with self.app.app_context():
            antes = len(certification_service.list_certificaciones(
                id_estudiante=self.id_estudiante_insolvente
            ))
            try:
                certification_service.create_certificacion(
                    self.id_estudiante_insolvente, {"tipo": "Certificación de estudios"}
                )
            except ValueError:
                pass
            despues = len(certification_service.list_certificaciones(
                id_estudiante=self.id_estudiante_insolvente
            ))
        self.assertEqual(antes, despues)
        self.assertEqual(despues, 0)

    def test_el_qr_codifica_la_url_publica_de_verificacion(self):
        with self.app.test_request_context():
            url = qr_service.verification_url(self.certificacion.token_qr)
        self.assertIn(self.certificacion.token_qr, url)
        self.assertIn("/financiero/verificar/", url)
        svg = qr_service.build_qr_svg(url)
        self.assertIn("<svg", svg)
        self.assertIn("</svg>", svg)

    def test_el_qr_cambia_con_el_contenido_codificado(self):
        """El QR es una imagen real: depende del contenido y es determinista."""
        url = "http://localhost/financiero/verificar/EG-CERT-UNO"
        svg_url = qr_service.build_qr_svg(url)
        svg_otro = qr_service.build_qr_svg(
            "http://localhost/financiero/verificar/EG-CERT-DOS"
        )
        self.assertNotEqual(svg_url, svg_otro)
        self.assertEqual(svg_url, qr_service.build_qr_svg(url))

    def test_la_imagen_qr_se_sirve_como_svg(self):
        response = self.client.get(
            f"/financiero/certificaciones/{self.id_certificacion}/qr.svg"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/svg+xml")
        self.assertIn(b"<svg", response.data)

    def test_verificacion_de_un_token_valido(self):
        response = self.client.get(
            f"/financiero/verificar/{self.certificacion.token_qr}"
        )
        self.assertEqual(response.status_code, 200)
        html = response.data.decode("utf-8")
        self.assertIn("DOCUMENTO VÁLIDO", html)
        self.assertIn(self.certificacion.codigo_verificacion, html)
        self.assertIn("CERT0001", html)
        self.assertIn("Curso Aprobado", html)
        self.assertIn("85.00", html)

    def test_verificacion_de_un_token_inexistente(self):
        response = self.client.get("/financiero/verificar/EG-CERT-INEXISTENTE")
        self.assertEqual(response.status_code, 404)
        self.assertIn("NO ENCONTRADA", response.data.decode("utf-8"))

    def test_verificacion_de_una_certificacion_anulada(self):
        with self.app.app_context():
            certification_service.anular_certificacion(self.id_certificacion)
        response = self.client.get(
            f"/financiero/verificar/{self.certificacion.token_qr}"
        )
        self.assertEqual(response.status_code, 200)
        html = response.data.decode("utf-8")
        self.assertIn("DOCUMENTO ANULADO", html)
        self.assertNotIn("DOCUMENTO VÁLIDO", html)

    def test_el_formulario_publico_redirige_al_documento(self):
        response = self.client.get(
            f"/financiero/verificar?codigo={self.certificacion.codigo_verificacion}"
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn(self.certificacion.token_qr, response.headers["Location"])

    def test_listado_de_cursos_aprobados(self):
        with self.app.app_context():
            cursos = certification_service.list_cursos_aprobados(self.id_estudiante)
        self.assertEqual(len(cursos), 1)
        self.assertEqual(cursos[0]["codigo_asignatura"], "C-APRO")
        self.assertEqual(cursos[0]["nombre_curso"], "Curso Aprobado")
        self.assertEqual(cursos[0]["nota_final"], 85.0)
        self.assertEqual(cursos[0]["estado_resultado"], "APROBADO")

    def test_vista_imprimible_muestra_el_qr_y_el_documento(self):
        response = self.client.get(
            f"/financiero/certificaciones/{self.id_certificacion}/imprimir"
        )
        self.assertEqual(response.status_code, 200)
        html = response.data.decode("utf-8")
        self.assertIn(self.certificacion.codigo_verificacion, html)
        self.assertIn(f"/financiero/certificaciones/{self.id_certificacion}/qr.svg", html)
        self.assertIn("@media print", html)

    def test_la_verificacion_no_expone_datos_sensibles(self):
        response = self.client.get(
            f"/financiero/verificar/{self.certificacion.token_qr}"
        )
        html = response.data.decode("utf-8")
        for sensible in (
            "999988887777",
            "dato.sensible@example.com",
            "+50255556666",
            "Calle Datos Sensibles 123",
        ):
            self.assertNotIn(sensible, html)

    def test_la_vista_imprimible_no_expone_datos_sensibles(self):
        response = self.client.get(
            f"/financiero/certificaciones/{self.id_certificacion}/imprimir"
        )
        html = response.data.decode("utf-8")
        for sensible in (
            "999988887777",
            "dato.sensible@example.com",
            "+50255556666",
            "Calle Datos Sensibles 123",
        ):
            self.assertNotIn(sensible, html)


if __name__ == "__main__":
    unittest.main()
