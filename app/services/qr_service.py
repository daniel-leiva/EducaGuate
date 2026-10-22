"""Generación de imágenes QR verificables (HU-EDU-04).

El código QR se produce con ``segno`` (puro Python, MIT, sin dependencias
binarias) y codifica la **URL pública de verificación** de la certificación.
La imagen se genera en el servidor en formato SVG: no depende de la red ni de
servicios externos, y el contenido queda auditable en el repositorio.
"""

from __future__ import annotations

import io

import segno
from flask import url_for

# Endpoint público que confirma la autenticidad del documento.
VERIFICATION_ENDPOINT = "financial.verificar_certificacion"

# Nivel de corrección de errores: "m" (~15 %) tolera impresión con tinta
# limitada sin agrandar el módulo del QR.
ERROR_CORRECTION = "m"

# Escala del SVG: cada módulo del QR se dibuja con este tamaño en píxeles.
DEFAULT_SCALE = 6


def verification_url(token: str) -> str:
    """URL absoluta de verificación pública para el token de una certificación.

    Requiere contexto de petición (``url_for``); la usan las rutas que
    generan la imagen QR y las que muestran la URL pública.
    """
    return url_for(VERIFICATION_ENDPOINT, token=token, _external=True)


def build_qr_svg(url: str, scale: int = DEFAULT_SCALE) -> str:
    """SVG del código QR que codifica la URL indicada."""
    qr = segno.make(url, error=ERROR_CORRECTION)
    buffer = io.BytesIO()
    qr.save(buffer, kind="svg", scale=scale, xmldecl=False, svgclass="educaguate-qr")
    return buffer.getvalue().decode("utf-8")
