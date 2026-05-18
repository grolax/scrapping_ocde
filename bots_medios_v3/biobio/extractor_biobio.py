"""
Extractor BioBío - Stub de compatibilidad.

El bot BotBiobio ahora escribe el CSV directamente desde la API interna,
por lo que este extractor ya no necesita hacer requests HTTP individuales.

Se mantiene para compatibilidad con run_all.py y posibles usos futuros.
"""

import sys
from pathlib import Path
from typing import List

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from base_bot import BaseBot


class ExtractorBiobio(BaseBot):
    """
    Stub de compatibilidad. El CSV ya fue escrito por BotBiobio.

    procesar_urls() es un no-op: simplemente registra que los datos
    ya están disponibles sin hacer requests adicionales.
    """

    def __init__(self):
        super().__init__(medio_nombre="BioBío", timeout=20.0, sleep_seconds=0.0)
        self._log("ExtractorBiobio: modo passthrough (datos ya escritos por BotBiobio)")

    def descubrir_urls(self, keyword: str = "ocde") -> List[str]:
        raise NotImplementedError("Usa BotBiobio.descubrir_urls() directamente.")

    def procesar_urls(self, urls: List[str], output_csv: str = "") -> None:
        """No-op: el CSV ya fue generado por BotBiobio durante el descubrimiento."""
        self._log(
            f"procesar_urls() llamado con {len(urls)} URLs — "
            "sin acción (datos ya en CSV desde BotBiobio)"
        )
