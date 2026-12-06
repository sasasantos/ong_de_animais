from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for, g

from .. import forms
from ..constants import ESPECIES, PORTES, SEXOS, STATUS_ANIMAL
from ..db import get_db, transacao
from ..errors import RegraNegocio
from ..security import login_required, permissao_required
from ..services import animais as svc
from ..services import fotos, saude
from ._util import arg_int, arg_opcao, arg_texto

bp = Blueprint("animais", __name__, url_prefix="/animais")


@bp.route("/")
@login_required
def lista():
    filtros = {
        "q": arg_texto("q"),
        "especie": arg_opcao("especie", ESPECIES),
        "porte": arg_opcao("porte", PORTES),
        "sexo": arg_opcao("sexo", SEXOS),
        "status": arg_opcao("status", STATUS_ANIMAL),
        "arquivados": request.args.get("arquivados") == "1",
    }
    db = get_db()
    itens, pg = svc.listar(db, filtros, arg_int("pagina", 1), current_app.config["ITENS_POR_PAGINA"])
    return render_template("animais.html", animais=itens, pg=pg, f=filtros,
                           contagem=svc.contagem_por_status(db))


@bp.route("/cadastro")
@login_required
def cadastro_antigo():
    return redirect(url_for("animais.novo"), code=301)


def _processar_form(animal=None):
    """Compartilha validação/gravação entre cadastro e edição."""
    dados, erros = forms.animal(request.form)
    nova_foto = None
    if not erros:
        try:
            nova_foto = fotos.salvar_foto(request.files.get("foto"), current_app.config["UPLOAD_DIR"])
            with transacao() as db:
                if animal is None:
                    id_animal = svc.criar(db, dados, nova_foto, g.usuario["id_usuario"])
                else:
                    id_animal = animal["id_animal"]
                    svc.atualizar(db, id_animal, dados, nova_foto, g.usuario["id_usuario"])
            if animal is not None and nova_foto:
                fotos.remover_foto(animal["foto"], current_app.config["UPLOAD_DIR"])
            return id_animal, dados, erros
        except RegraNegocio as e:
            if nova_foto:
                fotos.remover_foto(nova_foto, current_app.config["UPLOAD_DIR"])
            flash(str(e), "error")
            return None, dados, erros
    flash("Confira os campos destacados.", "error")
    return None, dados, erros


@bp.route("/novo", methods=["GET", "POST"])
@permissao_required("animais:escrever")
def novo():
    dados, erros = {"data_cadastro": ""}, {}
    if request.method == "POST":
        id_animal, dados, erros = _processar_form()
        if id_animal:
            flash(f"{dados['nome']} foi cadastrado com sucesso.", "success")
            return redirect(url_for("animais.detalhe", id_animal=id_animal))
        dados = request.form
    return render_template("cadastro_animal.html", animal=None, dados=dados, erros=erros)


@bp.route("/<int:id_animal>")
@login_required
def detalhe(id_animal: int):
    db = get_db()
    a = svc.obter(db, id_animal)
    if not a:
        abort(404)
    pront = saude.prontuario(db, id_animal)
    solicitacoes = db.execute(
        "SELECT * FROM solicitacoes_adocao WHERE id_animal=? ORDER BY data_solicitacao DESC, id_solicitacao DESC", (id_animal,)
    ).fetchall()
    resgate = db.execute("SELECT * FROM resgates WHERE id_animal=? ORDER BY data_resgate LIMIT 1", (id_animal,)).fetchone()
    return render_template("animal_detalhe.html", a=a, resumo=pront["resumo"], solicitacoes=solicitacoes,
                           resgate=resgate, linha=svc.linha_do_tempo(db, id_animal))


@bp.route("/<int:id_animal>/editar", methods=["GET", "POST"])
@permissao_required("animais:escrever")
def editar(id_animal: int):
    a = svc.obter(get_db(), id_animal)
    if not a:
        abort(404)
    dados, erros = a, {}
    if request.method == "POST":
        ok, dados, erros = _processar_form(a)
        if ok:
            flash("Dados do animal atualizados.", "success")
            return redirect(url_for("animais.detalhe", id_animal=id_animal))
        dados = request.form
    return render_template("cadastro_animal.html", animal=a, dados=dados, erros=erros)


@bp.route("/<int:id_animal>/arquivar", methods=["POST"])
@permissao_required("animais:arquivar")
def arquivar(id_animal: int):
    try:
        with transacao() as db:
            svc.arquivar(db, id_animal, g.usuario["id_usuario"])
        flash("Animal arquivado. Ele deixa de aparecer nas listas e na vitrine.", "success")
        return redirect(url_for("animais.lista"))
    except RegraNegocio as e:
        flash(str(e), "error")
        return redirect(url_for("animais.detalhe", id_animal=id_animal))


@bp.route("/<int:id_animal>/restaurar", methods=["POST"])
@permissao_required("animais:arquivar")
def restaurar(id_animal: int):
    try:
        with transacao() as db:
            svc.restaurar(db, id_animal, g.usuario["id_usuario"])
        flash("Animal restaurado.", "success")
    except RegraNegocio as e:
        flash(str(e), "error")
    return redirect(url_for("animais.detalhe", id_animal=id_animal))
