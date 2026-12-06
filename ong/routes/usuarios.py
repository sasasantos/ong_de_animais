from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for

from .. import forms
from ..constants import PERFIS
from ..db import get_db, transacao
from ..errors import RegraNegocio
from ..security import login_required, permissao_required
from ..services import atividades, fotos
from ..services import usuarios as svc
from ._util import arg_opcao, arg_texto

bp = Blueprint("usuarios", __name__)


@bp.route("/usuarios")
@permissao_required("usuarios:gerenciar")
def lista():
    f = {"q": arg_texto("q"), "tipo": arg_opcao("tipo", PERFIS), "status": arg_opcao("status", ("ativo", "inativo"))}
    return render_template("usuarios.html", itens=svc.listar(get_db(), **f), f=f)


@bp.route("/usuarios/novo", methods=["GET", "POST"])
@permissao_required("usuarios:gerenciar")
def novo():
    dados, erros = {"tipo": "voluntario", "status": "ativo"}, {}
    if request.method == "POST":
        dados, erros = forms.usuario_admin(request.form, criando=True)
        if not erros:
            try:
                with transacao() as db:
                    novo_id = svc.criar(db, dados["nome"], dados["email"], dados["senha"], dados["tipo"], dados["cargo"], dados["status"], exigir_troca=True)
                    atividades.registrar(db, g.usuario["id_usuario"], "usuario", "usuario", novo_id, f"Criou o usuário {dados['nome']}")
                flash("Usuário criado.", "success")
                return redirect(url_for("usuarios.lista"))
            except RegraNegocio as e:
                erros["email"] = str(e)
        flash("Confira os campos destacados.", "error")
        dados = request.form
    return render_template("usuario_form.html", u=None, dados=dados, erros=erros)


@bp.route("/usuarios/<int:id_usuario>/editar", methods=["GET", "POST"])
@permissao_required("usuarios:gerenciar")
def editar(id_usuario: int):
    u = svc.obter(get_db(), id_usuario)
    if not u:
        abort(404)
    dados, erros = u, {}
    if request.method == "POST":
        dados, erros = forms.usuario_admin(request.form, criando=False)
        if not erros:
            try:
                with transacao() as db:
                    svc.atualizar_admin(db, id_usuario, dados, g.usuario["id_usuario"])
                flash("Usuário atualizado.", "success")
                return redirect(url_for("usuarios.lista"))
            except RegraNegocio as e:
                flash(str(e), "error")
        else:
            flash("Confira os campos destacados.", "error")
        dados = request.form
    return render_template("usuario_form.html", u=u, dados=dados, erros=erros)


# ---------- Perfil do próprio usuário ----------
@bp.route("/perfil", methods=["GET", "POST"])
@login_required
def perfil():
    db = get_db()
    dados, erros = g.usuario, {}
    if request.method == "POST":
        dados, erros = forms.perfil(request.form)
        if not erros:
            try:
                with transacao() as conn:
                    svc.atualizar_perfil(conn, g.usuario["id_usuario"], dados)
                flash("Dados atualizados.", "success")
                return redirect(url_for("usuarios.perfil"))
            except RegraNegocio as e:
                erros["email"] = str(e)
        flash("Confira os campos destacados.", "error")
        dados = request.form
    return render_template("perfil.html", dados=dados, erros={"perfil": erros}, erros_senha={},
                           minhas=atividades.recentes(db, 6, g.usuario["id_usuario"]))


@bp.route("/perfil/senha", methods=["POST"])
@login_required
def trocar_senha():
    dados, erros = forms.troca_senha(request.form)
    if not erros:
        try:
            with transacao() as db:
                nova_versao = svc.alterar_senha(db, g.usuario["id_usuario"], dados["atual"], dados["nova"])
            session["sv"] = nova_versao  # mantém ESTE dispositivo logado; os demais caem
            flash("Senha alterada. Os outros dispositivos foram desconectados.", "success")
            return redirect(url_for("usuarios.perfil"))
        except RegraNegocio as e:
            erros["senha_atual"] = str(e)
    flash("Não foi possível alterar a senha.", "error")
    return render_template("perfil.html", dados=g.usuario, erros={}, erros_senha=erros,
                           minhas=atividades.recentes(get_db(), 6, g.usuario["id_usuario"]))


@bp.route("/perfil/encerrar-sessoes", methods=["POST"])
@login_required
def encerrar_sessoes():
    with transacao() as db:
        session["sv"] = svc.encerrar_sessoes(db, g.usuario["id_usuario"])
    flash("Todos os outros dispositivos foram desconectados.", "success")
    return redirect(url_for("usuarios.perfil"))


@bp.route("/perfil/foto", methods=["POST"])
@login_required
def trocar_foto():
    pasta = current_app.config["UPLOAD_USUARIOS_DIR"]
    nova = None
    try:
        nova = fotos.salvar_foto(request.files.get("foto"), pasta, lado=600)
        if not nova:
            raise RegraNegocio("Escolha uma imagem para enviar.")
        with transacao() as db:
            antiga = svc.definir_foto(db, g.usuario["id_usuario"], nova)
        fotos.remover_foto(antiga, pasta)
        flash("Foto de perfil atualizada. Ela já aparece no menu.", "success")
    except RegraNegocio as e:
        flash(str(e), "error")
    except Exception:
        fotos.remover_foto(nova, pasta)
        raise
    return redirect(url_for("usuarios.perfil"))


@bp.route("/perfil/foto/remover", methods=["POST"])
@login_required
def remover_foto():
    with transacao() as db:
        antiga = svc.definir_foto(db, g.usuario["id_usuario"], None)
    fotos.remover_foto(antiga, current_app.config["UPLOAD_USUARIOS_DIR"])
    flash("Foto de perfil removida.", "info")
    return redirect(url_for("usuarios.perfil"))
