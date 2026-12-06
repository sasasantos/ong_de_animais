from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

from .. import forms
from ..constants import STATUS_SOLICITACAO
from ..db import get_db, transacao
from ..errors import RegraNegocio
from ..security import login_required, permissao_required
from ..services import adocoes as svc
from ..validators import parse_data, texto
from ._util import arg_int, arg_opcao, arg_texto

bp = Blueprint("adocoes", __name__, url_prefix="/adocoes")


@bp.route("/")
@login_required
def lista():
    data = arg_texto("data", 10)
    filtros = {
        "status": arg_opcao("status", STATUS_SOLICITACAO),
        "animal": arg_int("animal"),
        "data": data if parse_data(data) else "",
        "q": arg_texto("q"),
    }
    db = get_db()
    itens, pg = svc.listar(db, filtros, arg_int("pagina", 1), current_app.config["ITENS_POR_PAGINA"])
    animais_filtro = db.execute(
        "SELECT DISTINCT a.id_animal, a.nome FROM animais a JOIN solicitacoes_adocao s ON s.id_animal=a.id_animal ORDER BY a.nome"
    ).fetchall()
    return render_template("adocoes.html", itens=itens, pg=pg, f=filtros, k=svc.kpis(db), animais=animais_filtro)


@bp.route("/nova", methods=["GET", "POST"])
@permissao_required("adocoes:escrever")
def nova():
    db = get_db()
    dados, erros = {"id_animal": request.args.get("animal", "")}, {}
    if request.method == "POST":
        dados, erros = forms.solicitacao(request.form, exige_animal=True)
        if not erros:
            try:
                with transacao() as conn:
                    novo_id = svc.criar_solicitacao(conn, dados, "interno", g.usuario["id_usuario"])
                flash("Solicitação registrada.", "success")
                return redirect(url_for("adocoes.detalhe", id_solicitacao=novo_id))
            except RegraNegocio as e:
                flash(str(e), "error")
        else:
            flash("Confira os campos destacados.", "error")
        dados = request.form
    return render_template("adocao_form.html", dados=dados, erros=erros, animais=svc.animais_para_solicitacao(db))


@bp.route("/<int:id_solicitacao>")
@login_required
def detalhe(id_solicitacao: int):
    s = svc.obter(get_db(), id_solicitacao)
    if not s:
        abort(404)
    return render_template("adocao_detalhe.html", s=s, acoes=svc.proximas_acoes(s["status"], g.usuario["tipo"]))


@bp.route("/<int:id_solicitacao>/status", methods=["POST"])
@login_required
def mudar_status(id_solicitacao: int):
    novo = request.form.get("novo", "")
    data = request.form.get("data_adocao", "").strip()
    try:
        if data and not parse_data(data):
            raise RegraNegocio("Data da adoção inválida.")
        with transacao() as db:
            svc.mudar_status(db, id_solicitacao, novo, g.usuario,
                             parecer=texto(request.form.get("parecer"), 800),
                             data_adocao=data or None,
                             responsavel_entrega=texto(request.form.get("responsavel_entrega"), 80))
        flash(f"Solicitação atualizada para “{STATUS_SOLICITACAO.get(novo, novo)}”. O status do animal foi ajustado.", "success")
    except RegraNegocio as e:
        flash(str(e), "error")
    return redirect(url_for("adocoes.detalhe", id_solicitacao=id_solicitacao))
