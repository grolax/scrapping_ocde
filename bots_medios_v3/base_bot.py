"""
Base Bot - Clase base para bots específicos de cada medio.
Define la estructura común para descubrir URLs y extraer datos.
"""

from abc import ABC, abstractmethod
from http.client import IncompleteRead as HTTPIncompleteRead
from typing import List, Dict, Optional
import time
import requests
from requests.exceptions import ChunkedEncodingError
from datetime import datetime


class BaseBot(ABC):
    """Clase abstracta base para todos los bots de medios."""

    def __init__(self, medio_nombre: str, timeout: float = 15.0, sleep_seconds: float = 0.1):
        """
        Args:
            medio_nombre: Nombre del medio (ej: 'La Tercera', 'El Mostrador')
            timeout: Timeout para requests en segundos
            sleep_seconds: Delay entre requests
        """
        self.medio_nombre = medio_nombre
        self.timeout = timeout
        self.sleep_seconds = sleep_seconds
        self.session = self._create_session()
        self.urls_descubiertas = set()

    def _create_session(self) -> requests.Session:
        """Crea una sesión HTTP con headers estándar."""
        session = requests.Session()
        session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
            "Accept-Language": "es-CL,es;q=0.9,en;q=0.8"
        })
        return session

    @abstractmethod
    def descubrir_urls(self, keyword: str = "ocde") -> List[str]:
        """
        Descubre URLs que mencionen el keyword en el medio.

        Args:
            keyword: Palabra clave a buscar (default: 'ocde')

        Returns:
            Lista de URLs descubiertas
        """
        pass

    def guardar_urls(self, filepath: str) -> None:
        """Guarda las URLs descubiertas en un archivo."""
        with open(filepath, 'w', encoding='utf-8') as f:
            for url in sorted(self.urls_descubiertas):
                f.write(f"{url}\n")
        print(f"[{self.medio_nombre}] URLs guardadas en {filepath} ({len(self.urls_descubiertas)} total)")

    def _log(self, message: str) -> None:
        """Log formateado con timestamp."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] [{self.medio_nombre}] {message}")

    def _request_con_retry(self, url: str, method: str = "GET",
                          max_retries: int = 3, **kwargs) -> Optional[requests.Response]:
        """
        Realiza un request con reintentos automáticos.

        Args:
            url: URL a solicitar
            method: GET, POST, etc.
            max_retries: Número de reintentos
            **kwargs: Argumentos adicionales para requests

        Returns:
            Response object o None si falla
        """
        for attempt in range(1, max_retries + 1):
            try:
                time.sleep(self.sleep_seconds)
                response = self.session.request(
                    method, url, timeout=self.timeout, **kwargs
                )
                response.raise_for_status()
                return response
            except (requests.RequestException, ChunkedEncodingError, HTTPIncompleteRead, ConnectionError) as e:
                if attempt < max_retries:
                    wait_time = 2 ** (attempt - 1)
                    self._log(f"Request falló (intento {attempt}/{max_retries}). Reintentando en {wait_time}s...")
                    time.sleep(wait_time)
                else:
                    self._log(f"Error después de {max_retries} intentos: {e}")
                    return None
        return None
