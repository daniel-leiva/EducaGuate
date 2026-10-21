import re
import unittest
from unittest.mock import MagicMock, patch

from app import create_app


class TestPensumRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.app.config["TESTING"] = True
        cls.client = cls.app.test_client()

    @staticmethod
    def _fake_pensum(
        id_pensum=7,
        version="2025-A",
        anio_vigencia=2025,
        estado="VIGENTE",
    ):
        pensum = MagicMock()
        pensum.id_pensum = id_pensum
        pensum.version = version
        pensum.anio_vigencia = anio_vigencia
        pensum.estado = estado

        programa = MagicMock()
        programa.id_programa = 3
        programa.codigo = "CAR-SIS"
        programa.nombre = "Ingeniería de Sistemas"
        pensum.programa = programa
        return pensum

    @staticmethod
    def _payload(items, total=None, page=1, total_pages=1):
        return {
            "items": items,
            "total": len(items) if total is None else total,
            "page": page,
            "per_page": 10,
            "total_pages": total_pages,
        }

    @staticmethod
    def _fake_career(id_programa, codigo, nombre):
        career = MagicMock()
        career.id_programa = id_programa
        career.codigo = codigo
        career.nombre = nombre
        return career

    @staticmethod
    def _career_payload(items, page=1, total_pages=1):
        return {
            "items": items,
            "total": len(items),
            "page": page,
            "per_page": 100,
            "total_pages": total_pages,
        }

    def _create_form_csrf(self, career_payload=None):
        career_payload = career_payload or self._career_payload(
            [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
        )
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=career_payload,
        ):
            response = self.client.get("/pensums/new")

        match = re.search(
            r'name="csrf_token"\s+type="hidden"\s+value="([^"]+)"',
            response.get_data(as_text=True),
        )
        self.assertIsNotNone(match, "El formulario debe incluir un token CSRF")
        return match.group(1)

    # Creación ---------------------------------------------------------------
    def test_create_form_returns_200(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ):
            response = self.client.get("/pensums/new")

        self.assertEqual(response.status_code, 200)

    def test_create_form_starts_with_placeholder_without_selected_career(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [
                    self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas"),
                    self._fake_career(4, "CAR-ADM", "Administración"),
                ]
            ),
        ):
            response = self.client.get("/pensums/new")

        from html.parser import HTMLParser

        class OptionParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.options = []

            def handle_starttag(self, tag, attrs):
                if tag == "option":
                    self.options.append(dict(attrs))

        parser = OptionParser()
        parser.feed(response.get_data(as_text=True))
        self.assertEqual(parser.options[0]["value"], "0")
        self.assertFalse(parser.options[0].get("selected"))
        self.assertTrue(all("selected" not in option for option in parser.options[1:]))
        self.assertIn(
            "Seleccione una carrera o programa académico",
            response.get_data(as_text=True),
        )

    def test_create_form_renders_active_career_options(self):
        careers = [
            self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas"),
            self._fake_career(4, "CAR-ADM", "Administración"),
        ]
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(careers),
        ):
            response = self.client.get("/pensums/new")

        body = response.get_data(as_text=True)
        self.assertIn("CAR-SIS", body)
        self.assertIn("Ingeniería de Sistemas", body)
        self.assertIn("CAR-ADM", body)
        self.assertIn("Administración", body)

    def test_create_form_excludes_inactive_careers(self):
        active = self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload([active]),
        ) as list_careers:
            response = self.client.get("/pensums/new")

        body = response.get_data(as_text=True)
        self.assertIn("CAR-SIS", body)
        self.assertNotIn("CAR-OLD", body)
        list_careers.assert_called_once_with(
            page=1,
            per_page=100,
            include_inactive=False,
        )

    def test_create_form_loads_careers_from_all_service_pages(self):
        first = self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")
        second = self._fake_career(4, "CAR-ADM", "Administración")
        pages = [
            self._career_payload([first], page=1, total_pages=2),
            self._career_payload([second], page=2, total_pages=2),
        ]
        with patch(
            "app.routes.pensums.career_service.list_careers",
            side_effect=pages,
        ) as list_careers:
            response = self.client.get("/pensums/new")

        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("CAR-SIS", body)
        self.assertIn("CAR-ADM", body)
        self.assertEqual(list_careers.call_count, 2)
        self.assertEqual(list_careers.call_args_list[1].kwargs["page"], 2)

    def test_create_valid_post_sends_only_expected_fields(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
            return_value=7,
        ) as create_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/new",
                data={
                    "csrf_token": csrf_token,
                    "id_programa": "3",
                    "version": "2025-A",
                    "anio_vigencia": "2025",
                },
            )

        self.assertEqual(response.status_code, 302)
        create_pensum.assert_called_once_with(
            {
                "id_programa": 3,
                "version": "2025-A",
                "anio_vigencia": 2025,
            }
        )

    def test_create_success_redirects_to_detail(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
            return_value=42,
        ):
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/new",
                data={
                    "csrf_token": csrf_token,
                    "id_programa": "3",
                    "version": "2025-A",
                    "anio_vigencia": "2025",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/42", response.headers["Location"])

    def test_create_without_csrf_is_rejected_without_service_call(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
        ) as create_pensum:
            response = self.client.post(
                "/pensums/new",
                data={
                    "id_programa": "3",
                    "version": "2025-A",
                    "anio_vigencia": "2025",
                },
            )

        self.assertEqual(response.status_code, 400)
        create_pensum.assert_not_called()

    def test_create_with_zero_career_is_rejected(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
        ) as create_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/new",
                data={
                    "csrf_token": csrf_token,
                    "id_programa": "0",
                    "version": "2025-A",
                    "anio_vigencia": "2025",
                },
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("Debe seleccionar una carrera", response.get_data(as_text=True))
        create_pensum.assert_not_called()

    def test_create_without_selected_career_is_rejected(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
        ) as create_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/new",
                data={
                    "csrf_token": csrf_token,
                    "version": "2025-A",
                    "anio_vigencia": "2025",
                },
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("Debe seleccionar una carrera", response.get_data(as_text=True))
        create_pensum.assert_not_called()

    def test_create_invalid_other_field_preserves_selected_career(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
        ) as create_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/new",
                data={
                    "csrf_token": csrf_token,
                    "id_programa": "3",
                    "version": "",
                    "anio_vigencia": "2025",
                },
            )

        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 422)
        self.assertIn("La versión del pensum es obligatoria.", body)
        self.assertRegex(
            body,
            r'<option(?=[^>]*value="3")(?=[^>]*selected)[^>]*>',
        )
        create_pensum.assert_not_called()

    def test_invalid_required_and_range_fields_prevent_creation(self):
        invalid_data = (
            {"id_programa": "", "version": "", "anio_vigencia": "1999"},
            {"id_programa": "3", "version": "", "anio_vigencia": "2101"},
            {"id_programa": "", "version": "2025-A", "anio_vigencia": "2025"},
        )
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
        ) as create_pensum:
            for data in invalid_data:
                csrf_token = self._create_form_csrf()
                response = self.client.post(
                    "/pensums/new",
                    data={**data, "csrf_token": csrf_token},
                )
                self.assertEqual(response.status_code, 422)

        create_pensum.assert_not_called()

    def test_unavailable_career_is_rejected(self):
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
        ) as create_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/new",
                data={
                    "csrf_token": csrf_token,
                    "id_programa": "999",
                    "version": "2025-A",
                    "anio_vigencia": "2025",
                },
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("Not a valid choice", response.get_data(as_text=True))
        create_pensum.assert_not_called()

    def test_service_value_error_shows_message_and_preserves_input(self):
        message = "Ya existe un pensum con esa versión para la carrera."
        with patch(
            "app.routes.pensums.career_service.list_careers",
            return_value=self._career_payload(
                [self._fake_career(3, "CAR-SIS", "Ingeniería de Sistemas")]
            ),
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
            side_effect=ValueError(message),
        ):
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/new",
                data={
                    "csrf_token": csrf_token,
                    "id_programa": "3",
                    "version": "2025-A",
                    "anio_vigencia": "2025",
                },
            )

        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(message, body)
        self.assertIn('value="2025-A"', body)
        self.assertIn('value="2025"', body)
        self.assertRegex(
            body,
            r'<option(?=[^>]*value="3")(?=[^>]*selected)[^>]*>',
        )

    # Edición ----------------------------------------------------------------
    def test_edit_returns_200_for_existing_pensum(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ):
            response = self.client.get("/pensums/7/edit")

        self.assertEqual(response.status_code, 200)

    def test_edit_missing_pensum_returns_404(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=None,
        ):
            response = self.client.get("/pensums/999/edit")

        self.assertEqual(response.status_code, 404)

    def test_edit_form_loads_current_version_and_year(self):
        pensum = self._fake_pensum(version="2024-B", anio_vigencia=2024)
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=pensum,
        ):
            response = self.client.get("/pensums/7/edit")

        body = response.get_data(as_text=True)
        self.assertIn('value="2024-B"', body)
        self.assertIn('value="2024"', body)

    def test_edit_shows_read_only_program_without_program_field(self):
        pensum = self._fake_pensum()
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=pensum,
        ):
            response = self.client.get("/pensums/7/edit")

        body = response.get_data(as_text=True)
        self.assertIn("CAR-SIS", body)
        self.assertIn("Ingeniería de Sistemas", body)
        self.assertNotIn('name="id_programa"', body)

    def test_edit_valid_post_sends_only_version_and_year(self):
        pensum = self._fake_pensum()
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=pensum,
        ), patch(
            "app.routes.pensums.pensum_service.update_pensum",
            return_value=7,
        ) as update_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/edit",
                data={
                    "csrf_token": csrf_token,
                    "version": "2026-A",
                    "anio_vigencia": "2026",
                },
            )

        self.assertEqual(response.status_code, 302)
        update_pensum.assert_called_once_with(
            7,
            {
                "version": "2026-A",
                "anio_vigencia": 2026,
            },
        )

    def test_edit_success_redirects_to_detail(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.update_pensum",
            return_value=7,
        ):
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/edit",
                data={
                    "csrf_token": csrf_token,
                    "version": "2026-A",
                    "anio_vigencia": "2026",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/7", response.headers["Location"])

    def test_edit_without_csrf_is_rejected_without_service_call(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.update_pensum",
        ) as update_pensum:
            response = self.client.post(
                "/pensums/7/edit",
                data={"version": "2026-A", "anio_vigencia": "2026"},
            )

        self.assertEqual(response.status_code, 400)
        update_pensum.assert_not_called()

    def test_edit_invalid_fields_prevent_update(self):
        invalid_data = (
            {"version": "", "anio_vigencia": "2025"},
            {"version": "V" * 31, "anio_vigencia": "2025"},
            {"version": "2026-A", "anio_vigencia": "1999"},
            {"version": "2026-A", "anio_vigencia": "2101"},
        )
        csrf_token = self._create_form_csrf()
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.update_pensum",
        ) as update_pensum:
            for data in invalid_data:
                response = self.client.post(
                    "/pensums/7/edit",
                    data={**data, "csrf_token": csrf_token},
                )
                self.assertEqual(response.status_code, 422)

        update_pensum.assert_not_called()

    def test_edit_value_error_shows_message_and_preserves_input(self):
        message = "La versión de pensum ya existe para la carrera seleccionada."
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.update_pensum",
            side_effect=ValueError(message),
        ):
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/edit",
                data={
                    "csrf_token": csrf_token,
                    "version": "2026-B",
                    "anio_vigencia": "2026",
                },
            )

        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(message, body)
        self.assertIn('value="2026-B"', body)
        self.assertIn('value="2026"', body)

    def test_edit_ignores_manually_submitted_program(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.update_pensum",
            return_value=7,
        ) as update_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/edit",
                data={
                    "csrf_token": csrf_token,
                    "id_programa": "999",
                    "version": "2026-A",
                    "anio_vigencia": "2026",
                },
            )

        self.assertEqual(response.status_code, 302)
        update_pensum.assert_called_once_with(
            7,
            {
                "version": "2026-A",
                "anio_vigencia": 2026,
            },
        )

    # Activación y desactivación --------------------------------------------
    def test_activate_with_csrf_calls_service_and_redirects(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.activate_pensum",
        ) as activate_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/activate",
                data={"csrf_token": csrf_token},
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/7", response.headers["Location"])
        activate_pensum.assert_called_once_with(7)

    def test_deactivate_with_csrf_calls_service_and_redirects(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.deactivate_pensum",
        ) as deactivate_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/deactivate",
                data={"csrf_token": csrf_token},
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/7", response.headers["Location"])
        deactivate_pensum.assert_called_once_with(7)

    def test_state_endpoints_do_not_allow_get(self):
        activate_response = self.client.get("/pensums/7/activate")
        deactivate_response = self.client.get("/pensums/7/deactivate")

        self.assertEqual(activate_response.status_code, 405)
        self.assertEqual(deactivate_response.status_code, 405)

    def test_state_endpoints_without_csrf_are_rejected(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.activate_pensum",
        ) as activate_pensum, patch(
            "app.routes.pensums.pensum_service.deactivate_pensum",
        ) as deactivate_pensum:
            activate_response = self.client.post("/pensums/7/activate")
            deactivate_response = self.client.post("/pensums/7/deactivate")

        self.assertEqual(activate_response.status_code, 400)
        self.assertEqual(deactivate_response.status_code, 400)
        activate_pensum.assert_not_called()
        deactivate_pensum.assert_not_called()

    def test_activate_missing_pensum_returns_404(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=None,
        ), patch(
            "app.routes.pensums.pensum_service.activate_pensum",
        ) as activate_pensum:
            response = self.client.post(
                "/pensums/999/activate",
                data={"csrf_token": self._create_form_csrf()},
            )

        self.assertEqual(response.status_code, 404)
        activate_pensum.assert_not_called()

    def test_deactivate_missing_pensum_returns_404(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=None,
        ), patch(
            "app.routes.pensums.pensum_service.deactivate_pensum",
        ) as deactivate_pensum:
            response = self.client.post(
                "/pensums/999/deactivate",
                data={"csrf_token": self._create_form_csrf()},
            )

        self.assertEqual(response.status_code, 404)
        deactivate_pensum.assert_not_called()

    def test_state_service_value_error_redirects_without_500(self):
        message = "El Pensum no puede cambiar de estado."
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.activate_pensum",
            side_effect=ValueError(message),
        ):
            response = self.client.post(
                "/pensums/7/activate",
                data={"csrf_token": self._create_form_csrf()},
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/7", response.headers["Location"])

    def test_state_routes_do_not_call_creation_or_edit_services(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.activate_pensum",
        ), patch(
            "app.routes.pensums.pensum_service.deactivate_pensum",
        ), patch(
            "app.routes.pensums.pensum_service.create_pensum",
        ) as create_pensum, patch(
            "app.routes.pensums.pensum_service.update_pensum",
        ) as update_pensum:
            csrf_token = self._create_form_csrf()
            self.client.post(
                "/pensums/7/activate",
                data={"csrf_token": csrf_token},
            )
            self.client.post(
                "/pensums/7/deactivate",
                data={"csrf_token": csrf_token},
            )

        create_pensum.assert_not_called()
        update_pensum.assert_not_called()

    def test_repeated_activate_request_preserves_idempotent_service_contract(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(estado="VIGENTE"),
        ), patch(
            "app.routes.pensums.pensum_service.activate_pensum",
        ) as activate_pensum:
            csrf_token = self._create_form_csrf()
            first_response = self.client.post(
                "/pensums/7/activate",
                data={"csrf_token": csrf_token},
            )
            second_response = self.client.post(
                "/pensums/7/activate",
                data={"csrf_token": csrf_token},
            )

        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(second_response.status_code, 302)
        self.assertEqual(activate_pensum.call_count, 2)
        self.assertEqual(activate_pensum.call_args_list[0].args, (7,))
        self.assertEqual(activate_pensum.call_args_list[1].args, (7,))

    def test_repeated_deactivate_request_preserves_idempotent_service_contract(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(estado="INACTIVO"),
        ), patch(
            "app.routes.pensums.pensum_service.deactivate_pensum",
        ) as deactivate_pensum:
            csrf_token = self._create_form_csrf()
            first_response = self.client.post(
                "/pensums/7/deactivate",
                data={"csrf_token": csrf_token},
            )
            second_response = self.client.post(
                "/pensums/7/deactivate",
                data={"csrf_token": csrf_token},
            )

        self.assertEqual(first_response.status_code, 302)
        self.assertEqual(second_response.status_code, 302)
        self.assertEqual(deactivate_pensum.call_count, 2)
        self.assertEqual(deactivate_pensum.call_args_list[0].args, (7,))
        self.assertEqual(deactivate_pensum.call_args_list[1].args, (7,))

    # Eliminación excepcional -----------------------------------------------
    def test_delete_endpoint_does_not_allow_get(self):
        response = self.client.get("/pensums/7/delete")

        self.assertEqual(response.status_code, 405)

    def test_delete_valid_confirmation_removes_pensum(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(True, None),
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
        ) as delete_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/delete",
                data={
                    "csrf_token": csrf_token,
                    "confirmar_eliminacion": "y",
                },
            )

        self.assertEqual(response.status_code, 302)
        delete_pensum.assert_called_once_with(7)

    def test_delete_success_redirects_to_list(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(True, None),
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
        ):
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/delete",
                data={
                    "csrf_token": csrf_token,
                    "confirmar_eliminacion": "y",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/", response.headers["Location"])

    def test_delete_without_csrf_is_rejected_without_service_call(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
        ) as delete_pensum:
            response = self.client.post(
                "/pensums/7/delete",
                data={"confirmar_eliminacion": "y"},
            )

        self.assertEqual(response.status_code, 400)
        delete_pensum.assert_not_called()

    def test_delete_without_confirmation_returns_422(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(True, None),
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
        ) as delete_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/delete",
                data={"csrf_token": csrf_token},
            )

        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 422)
        self.assertIn("confirmación", body.lower())
        self.assertIn('name="csrf_token"', body)
        delete_pensum.assert_not_called()

    def test_delete_missing_pensum_returns_404_with_valid_csrf(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=None,
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
        ) as delete_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/999/delete",
                data={
                    "csrf_token": csrf_token,
                    "confirmar_eliminacion": "y",
                },
            )

        self.assertEqual(response.status_code, 404)
        delete_pensum.assert_not_called()

    def test_delete_blocked_by_students_shows_reason(self):
        reason = (
            "El pensum '2025-A' no puede eliminarse porque posee "
            "dependencias registradas: 2 estudiante(s) matriculado(s)."
        )
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(False, reason),
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
        ) as delete_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/delete",
                data={
                    "csrf_token": csrf_token,
                    "confirmar_eliminacion": "y",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/7", response.headers["Location"])
        with self.client.session_transaction() as session:
            messages = [message for _, message in session.get("_flashes", [])]
        self.assertIn(reason, messages)
        delete_pensum.assert_not_called()

    def test_delete_blocked_by_courses_shows_reason(self):
        reason = (
            "El pensum '2025-A' no puede eliminarse porque posee "
            "dependencias registradas: 3 curso(s) en la malla curricular."
        )
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(False, reason),
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
        ) as delete_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/delete",
                data={
                    "csrf_token": csrf_token,
                    "confirmar_eliminacion": "y",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/7", response.headers["Location"])
        with self.client.session_transaction() as session:
            messages = [message for _, message in session.get("_flashes", [])]
        self.assertIn(reason, messages)
        delete_pensum.assert_not_called()

    def test_delete_value_error_redirects_without_500(self):
        message = "El pensum no puede eliminarse porque posee dependencias."
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(True, None),
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
            side_effect=ValueError(message),
        ):
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/delete",
                data={
                    "csrf_token": csrf_token,
                    "confirmar_eliminacion": "y",
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/pensums/7", response.headers["Location"])

    def test_delete_confirmation_error_renders_complete_detail_context(self):
        pensum = self._fake_pensum()
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=pensum,
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(False, "Tiene dependencias académicas."),
        ):
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/delete",
                data={"csrf_token": csrf_token},
            )

        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 422)
        self.assertIn("Ingeniería de Sistemas", body)
        self.assertIn("CAR-SIS", body)
        self.assertIn("Tiene dependencias académicas.", body)
        self.assertIn('name="csrf_token"', body)

    def test_delete_route_only_calls_deletion_service(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=self._fake_pensum(),
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(True, None),
        ), patch(
            "app.routes.pensums.pensum_service.delete_pensum_exceptional",
        ) as delete_pensum, patch(
            "app.routes.pensums.pensum_service.create_pensum",
        ) as create_pensum, patch(
            "app.routes.pensums.pensum_service.update_pensum",
        ) as update_pensum, patch(
            "app.routes.pensums.pensum_service.activate_pensum",
        ) as activate_pensum, patch(
            "app.routes.pensums.pensum_service.deactivate_pensum",
        ) as deactivate_pensum:
            csrf_token = self._create_form_csrf()
            response = self.client.post(
                "/pensums/7/delete",
                data={
                    "csrf_token": csrf_token,
                    "confirmar_eliminacion": "y",
                },
            )

        self.assertEqual(response.status_code, 302)
        delete_pensum.assert_called_once_with(7)
        create_pensum.assert_not_called()
        update_pensum.assert_not_called()
        activate_pensum.assert_not_called()
        deactivate_pensum.assert_not_called()

    def test_list_returns_200(self):
        with patch(
            "app.routes.pensums.pensum_service.list_pensums",
            return_value=self._payload([]),
        ):
            response = self.client.get("/pensums/")

        self.assertEqual(response.status_code, 200)

    def test_list_renders_pensum_and_program(self):
        pensum = self._fake_pensum()
        with patch(
            "app.routes.pensums.pensum_service.list_pensums",
            return_value=self._payload([pensum]),
        ):
            response = self.client.get("/pensums/")

        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Ingeniería de Sistemas", body)
        self.assertIn("CAR-SIS", body)
        self.assertIn("2025-A", body)
        self.assertIn("2025", body)
        self.assertIn("VIGENTE", body)

    def test_empty_list_shows_message(self):
        with patch(
            "app.routes.pensums.pensum_service.list_pensums",
            return_value=self._payload([], total=0),
        ):
            response = self.client.get("/pensums/")

        self.assertIn("No se encontraron pensums", response.get_data(as_text=True))

    def test_search_is_sent_to_service(self):
        with patch(
            "app.routes.pensums.pensum_service.list_pensums",
            return_value=self._payload([]),
        ) as list_pensums:
            response = self.client.get("/pensums/?search=%202025-a%20")

        self.assertEqual(response.status_code, 200)
        list_pensums.assert_called_once_with(
            page=1,
            per_page=10,
            search="2025-a",
            id_programa=None,
            estado=None,
        )

    def test_state_and_career_filters_are_processed(self):
        with patch(
            "app.routes.pensums.pensum_service.list_pensums",
            return_value=self._payload([]),
        ) as list_pensums:
            response = self.client.get(
                "/pensums/?id_programa=3&estado=inactivo"
            )

        self.assertEqual(response.status_code, 200)
        list_pensums.assert_called_once_with(
            page=1,
            per_page=10,
            search=None,
            id_programa=3,
            estado="INACTIVO",
        )

    def test_pagination_preserves_filters(self):
        with patch(
            "app.routes.pensums.pensum_service.list_pensums",
            return_value=self._payload(
                [self._fake_pensum()],
                total=21,
                page=2,
                total_pages=3,
            ),
        ):
            response = self.client.get(
                "/pensums/?page=2&search=2025&estado=VIGENTE&id_programa=3"
            )

        body = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("page=1", body)
        self.assertIn("page=3", body)
        self.assertIn("search=2025", body)
        self.assertIn("estado=VIGENTE", body)
        self.assertIn("id_programa=3", body)

    def test_invalid_get_parameters_do_not_return_500(self):
        with patch(
            "app.routes.pensums.pensum_service.list_pensums",
            return_value=self._payload([]),
        ) as list_pensums:
            response = self.client.get(
                "/pensums/?page=not-a-number&id_programa=invalid&estado=unknown"
            )

        self.assertEqual(response.status_code, 200)
        list_pensums.assert_called_once_with(
            page=1,
            per_page=10,
            search=None,
            id_programa=None,
            estado=None,
        )

    def test_detail_returns_200_for_existing_pensum(self):
        pensum = self._fake_pensum()
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=pensum,
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(True, None),
        ):
            response = self.client.get("/pensums/7")

        self.assertEqual(response.status_code, 200)

    def test_detail_renders_academic_data_and_state(self):
        pensum = self._fake_pensum()
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=pensum,
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(True, None),
        ):
            response = self.client.get("/pensums/7")

        body = response.get_data(as_text=True)
        self.assertIn("Ingeniería de Sistemas", body)
        self.assertIn("CAR-SIS", body)
        self.assertIn("2025-A", body)
        self.assertIn("2025", body)
        self.assertIn("VIGENTE", body)

    def test_detail_renders_dependency_reason(self):
        pensum = self._fake_pensum()
        reason = "Posee 2 estudiante(s) matriculado(s)."
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=pensum,
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability",
            return_value=(False, reason),
        ):
            response = self.client.get("/pensums/7")

        self.assertIn(reason, response.get_data(as_text=True))

    def test_detail_missing_pensum_returns_404(self):
        with patch(
            "app.routes.pensums.pensum_service.get_pensum_by_id",
            return_value=None,
        ), patch(
            "app.routes.pensums.pensum_service.check_pensum_deletability"
        ) as check_deletability:
            response = self.client.get("/pensums/999")

        self.assertEqual(response.status_code, 404)
        check_deletability.assert_not_called()


if __name__ == "__main__":
    unittest.main()
