import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import logging

_logger = logging.getLogger(__name__)

class SpoolmanAPI:
    def __init__(self, url):
        """
        Constructor de la clase SpoolmanAPI.

        :param url: La URL base de la API de Spoolman.
        :type url: str
        """
        self.base_url = url.rstrip('/') + '/api/v1'
        self.headers = {
            'Content-Type': 'application/json',
        }
        
        # Configurar sesión con estrategia de reintentos
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        
        retry_strategy = Retry(
            total=3,  # Número total de reintentos
            backoff_factor=1,  # Factor de espera (1s, 2s, 4s...)
            status_forcelist=[429, 500, 502, 503, 504],  # Códigos de error a reintentar
            allowed_methods=["HEAD", "GET", "OPTIONS", "POST", "PUT", "DELETE"]
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

    def _request(self, method, endpoint, data=None):
        """
        Realiza una petición a la API de Spoolman.

        :param method: Método HTTP a utilizar (GET, POST, PUT, DELETE)
        :type method: str
        :param endpoint: Endpoint de la API de Spoolman
        :type endpoint: str
        :param data: Diccionario con los datos a enviar en la petición
        :type data: dict or None
        :return: JSON con la respuesta de la petición
        :rtype: dict or None
        """
        url = f"{self.base_url}{endpoint}"
        try:
            response = self.session.request(method, url, json=data, timeout=10)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            _logger.error(f"Error en petición a Spoolman ({method} {url}): {str(e)}")
            return None
        
    def list_spools(self):
        """
        Devuelve una lista de bobinas de Spoolman.

        :return: JSON con la lista de bobinas de Spoolman
        :rtype: dict or None
        """
        return self._request('GET', '/spool?allow_archived=true')

    def get_spool(self, spool_id):
        """
        Devuelve una bobina de Spoolman por su ID.

        :param spool_id: ID de la bobina en Spoolman
        :type spool_id: int
        :return: JSON con la bobina de Spoolman
        :rtype: dict or None
        """
        return self._request('GET', f'/spool/{spool_id}')
