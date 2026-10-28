"""Garante que a especificacao (static/openapi.yaml) e as rotas do Flask nao divergem."""
import re
import unittest
from pathlib import Path

import yaml
from werkzeug.exceptions import NotFound

from tests.falsos import criar_cliente_teste

CAMINHO_ESPECIFICACAO = Path(__file__).resolve().parent.parent / "server_cv" / "painel_web" / "static" / "openapi.yaml"
# Paginas HTML e arquivos estaticos nao fazem parte da API documentada.
ENDPOINTS_FORA_DA_API = {"static", "paginas.painel", "paginas.docs"}
METODOS_HTTP = {"get", "post", "put", "patch", "delete"}


class TestEspecificacaoOpenAPI(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        app, _, _ = criar_cliente_teste()
        cls.rotas = app.url_map
        cls.especificacao = yaml.safe_load(CAMINHO_ESPECIFICACAO.read_text(encoding="utf-8"))
        cls.documentadas = {
            (caminho, metodo.upper())
            for caminho, operacoes in cls.especificacao["paths"].items()
            for metodo in operacoes if metodo in METODOS_HTTP
        }

    def _endpoint(self, caminho, metodo):
        # Parametros de caminho do OpenAPI ({id}) viram um valor de exemplo para casar com o Flask.
        concreto = re.sub(r"\{[^}]+\}", "1", caminho)
        return self.rotas.bind("localhost").match(concreto, method=metodo)[0]

    def test_tudo_que_esta_documentado_existe_no_codigo(self):
        for caminho, metodo in sorted(self.documentadas):
            with self.subTest(rota=f"{metodo} {caminho}"):
                try:
                    self._endpoint(caminho, metodo)
                except NotFound:
                    self.fail(f"{metodo} {caminho} esta no openapi.yaml mas nao existe no Flask")

    def test_toda_rota_da_api_esta_documentada(self):
        cobertas = {(self._endpoint(caminho, metodo), metodo) for caminho, metodo in self.documentadas}
        for regra in self.rotas.iter_rules():
            if regra.endpoint in ENDPOINTS_FORA_DA_API:
                continue
            for metodo in regra.methods - {"HEAD", "OPTIONS"}:
                with self.subTest(rota=f"{metodo} {regra.rule}"):
                    self.assertIn((regra.endpoint, metodo), cobertas,
                                  f"{metodo} {regra.rule} existe no Flask mas nao esta no openapi.yaml")


if __name__ == "__main__":
    unittest.main()
