"""Paginas HTML: painel de operacao e documentacao da API (Swagger UI)."""
from flask import Blueprint, render_template

bp = Blueprint("paginas", __name__)


@bp.get("/")
def painel():
    return render_template("index.html")


@bp.get("/docs")
def docs():
    return render_template("swagger.html")
