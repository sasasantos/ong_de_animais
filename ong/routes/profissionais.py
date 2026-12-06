from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from ..db import get_db, transacao
from ..errors import RegraNegocio
from ..security import login_required, permissao_required
from ..services import profissionais as svc

bp = Blueprint("profissionais", __name__, url_prefix="/profissionais")


@bp.route("/")
@login_required
def lista():
    itens = svc.listar(get_db())
    ativos = sum(1 for item in itens if item["status"] == "ativo")
    disponiveis = sum(
        1 for item in itens
        if item["status"] == "ativo" and item["disponibilidade"] == "Disponível"
    )
    return render_template("profissionais.html", itens=itens, ativos=ativos, disponiveis=disponiveis)


@bp.route("/novo", methods=["GET", "POST"])
@permissao_required("profissionais:gerenciar")
def novo():
    dados = {
        "nome": "",
        "especialidade": "",
        "tipo_registro": "CRMV",
        "registro": "",
        "telefone": "",
        "disponibilidade": "Disponível",
        "status": "ativo",
    }
    erros = {}
    if request.method == "POST":
        dados = request.form
        limpos, erros = svc.validar(dados)
        if not erros:
            try:
                with transacao() as db:
                    svc.criar(db, limpos)
                flash("Profissional cadastrado com sucesso.", "success")
                return redirect(url_for("profissionais.lista"))
            except RegraNegocio as e:
                erros["registro"] = str(e)
                flash(str(e), "error")
        else:
            flash("Confira os campos destacados e tente novamente.", "error")
    return render_template("profissional_form.html", profissional=None, dados=dados, erros=erros)


@bp.route("/<int:id_profissional>/editar", methods=["GET", "POST"])
@permissao_required("profissionais:gerenciar")
def editar(id_profissional: int):
    profissional = svc.obter(get_db(), id_profissional)
    if not profissional:
        abort(404)
    dados, erros = profissional, {}
    if request.method == "POST":
        dados = request.form
        limpos, erros = svc.validar(dados)
        if not erros:
            try:
                with transacao() as db:
                    svc.atualizar(db, id_profissional, limpos)
                flash("Cadastro do profissional atualizado.", "success")
                return redirect(url_for("profissionais.lista"))
            except RegraNegocio as e:
                erros["registro"] = str(e)
                flash(str(e), "error")
        else:
            flash("Confira os campos destacados e tente novamente.", "error")
    return render_template(
        "profissional_form.html", profissional=profissional, dados=dados, erros=erros
    )


@bp.route("/<int:id_profissional>/status", methods=["POST"])
@permissao_required("profissionais:gerenciar")
def status(id_profissional: int):
    try:
        with transacao() as db:
            novo_status = svc.trocar_status(db, id_profissional)
        acao = "ativado" if novo_status == "ativo" else "inativado"
        flash(f"Profissional {acao}.", "success")
    except RegraNegocio as e:
        if str(e) == "Profissional não encontrado.":
            abort(404)
        flash(str(e), "error")
    return redirect(url_for("profissionais.lista"))
