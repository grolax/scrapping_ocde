"""
Bots de Medios Específicos - OCDE Scraping

Módulo para descubrir y extraer noticias sobre OCDE de medios chilenos.
"""

__version__ = "1.0.0"
__author__ = "Francisco Eduardo"

from .base_bot import BaseBot
from .latercera.bot_latercera import BotLatercera
from .latercera.extractor_latercera import ExtractorLatercera
from .emol.bot_emol import BotEmol
from .emol.extractor_emol import ExtractorEmol

__all__ = [
    "BaseBot",
    "BotLatercera",
    "ExtractorLatercera",
    "BotEmol",
    "ExtractorEmol",
]
