from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from .. import forms
from ..constants import ESPECIES, PORTES, SEXOS
from ..db import get_db, transacao
from ..errors import RegraNegocio
from ..services import animais as svc_animais
from ..services import adocoes as svc_adocoes
from ._util import arg_int, arg_opcao, arg_texto

bp = Blueprint("publico", __name__)


@bp.route("/")
def home():
    db = get_db()
    destaques, _ = svc_animais.listar(db, {}, 1, 8, so_disponiveis=True)
    c = svc_animais.contagem_por_status(db)
    return render_template("home.html", destaques=destaques, contagem=c, especies=svc_animais.disponiveis_por_especie(db))


@bp.route("/adote")
def vitrine():
    filtros = {
        "q": arg_texto("q"),
        "especie": arg_opcao("especie", ESPECIES),
        "porte": arg_opcao("porte", PORTES),
        "sexo": arg_opcao("sexo", SEXOS),
    }
    itens, pg = svc_animais.listar(get_db(), filtros, arg_int("pagina", 1), 9, so_disponiveis=True)
    return render_template("vitrine.html", animais=itens, pg=pg, f=filtros, especies=svc_animais.disponiveis_por_especie(get_db()))


def _animal_publico(id_animal: int):
    a = svc_animais.obter(get_db(), id_animal)
    if not a or a["arquivado"] or a["status"] != "disponivel":
        abort(404)
    return a


@bp.route("/adote/<int:id_animal>", methods=["GET", "POST"])
def animal(id_animal: int):
    a = _animal_publico(id_animal)
    dados, erros = {}, {}
    if request.method == "POST":
        if request.form.get("website"):  # honeypot
            return redirect(url_for("publico.vitrine"))
        dados, erros = forms.solicitacao(request.form)
        dados["id_animal"] = id_animal
        if not erros:
            try:
                with transacao() as db:
                    svc_adocoes.criar_solicitacao(db, dados, "site", None)
                flash(f"Recebemos seu interesse em adotar {a['nome']}! Nossa equipe entrará em contato em breve.", "success")
                return redirect(url_for("publico.animal", id_animal=id_animal))
            except RegraNegocio as e:
                flash(str(e), "error")
        else:
            flash("Confira os campos destacados.", "error")
    return render_template("animal_publico.html", a=a, dados=request.form if request.method == "POST" else {}, erros=erros)
