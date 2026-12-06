import sqlite3
from datetime import date

from ..constants import (PERMISSAO_TRANSICAO, STATUS_SOLICITACAO,
                         TRANSICOES_SOLICITACAO, tem_permissao)
from ..db import escapar_like, paginar
from ..errors import RegraNegocio
from . import atividades
from .animais import obter_ou_erro
from .status import recalcular_status


def criar_solicitacao(db, d: dict, origem: str, id_usuario: int | None) -> int:
    animal = obter_ou_erro(db, d["id_animal"])
    if animal["arquivado"] or animal["status"] not in ("disponivel", "em_processo"):
        raise RegraNegocio(
            f"{animal['nome']} não está disponível para adoção no momento."
        )
    duplicada = db.execute(
        """SELECT 1 FROM solicitacoes_adocao
            WHERE id_animal = ? AND status IN ('pendente','em_analise','aprovada')
              AND (cpf = ? OR lower(email) = ?)""",
        (d["id_animal"], d["cpf"], d["email"]),
    ).fetchone()
    if duplicada:
        raise RegraNegocio("Já existe uma solicitação em aberto para este animal com esse CPF ou e-mail.")
    cur = db.execute(
        """INSERT INTO solicitacoes_adocao
             (id_animal, nome_adotante, cpf, telefone, email, endereco, observacoes, origem, id_usuario)
           VALUES (:id_animal,:nome_adotante,:cpf,:telefone,:email,:endereco,:observacoes,:origem,:id_usuario)""",
        {**d, "origem": origem, "id_usuario": id_usuario},
    )
    atividades.registrar(
        db, id_usuario, "adocao", "solicitacao", cur.lastrowid,
        f"Nova solicitação de adoção de {animal['nome']} ({'site' if origem == 'site' else 'interna'})",
    )
    return cur.lastrowid


def obter(db, id_solicitacao: int):
    return db.execute(
        """SELECT s.*, a.nome AS animal_nome, a.especie, a.raca, a.sexo, a.foto, a.status AS animal_status,
                  ad.id_adocao, ad.data_adocao, ad.responsavel_entrega, ad.observacoes AS obs_entrega
             FROM solicitacoes_adocao s
             JOIN animais a ON a.id_animal = s.id_animal
             LEFT JOIN adocoes ad ON ad.id_solicitacao = s.id_solicitacao
            WHERE s.id_solicitacao = ?""",
        (id_solicitacao,),
    ).fetchone()


def listar(db, f: dict, pagina: int, por_pagina: int):
    where, params = [], []
    if f.get("status"):
        where.append("s.status = ?")
        params.append(f["status"])
    if f.get("animal"):
        where.append("s.id_animal = ?")
        params.append(f["animal"])
    if f.get("data"):
        where.append("s.data_solicitacao = ?")
        params.append(f["data"])
    if f.get("q"):
        like = f"%{escapar_like(f['q'])}%"
        where.append("(s.nome_adotante LIKE ? ESCAPE '\\' OR s.email LIKE ? ESCAPE '\\' OR s.cpf LIKE ? ESCAPE '\\')")
        params += [like, like, like]
    w = (" WHERE " + " AND ".join(where)) if where else ""
    total = db.execute(f"SELECT COUNT(*) FROM solicitacoes_adocao s{w}", params).fetchone()[0]
    pg = paginar(total, pagina, por_pagina)
    itens = db.execute(
        f"""SELECT s.*, a.nome AS animal_nome, a.especie, a.foto
              FROM solicitacoes_adocao s JOIN animais a ON a.id_animal = s.id_animal{w}
             ORDER BY (s.status IN ('pendente','em_analise','aprovada')) DESC,
                      s.data_solicitacao DESC, s.id_solicitacao DESC
             LIMIT ? OFFSET ?""",
        params + [por_pagina, pg["offset"]],
    ).fetchall()
    return itens, pg


def kpis(db) -> dict:
    linhas = db.execute("SELECT status, COUNT(*) n FROM solicitacoes_adocao GROUP BY status").fetchall()
    c = {r["status"]: r["n"] for r in linhas}
    return {
        "concluidas": c.get("concluida", 0),
        "pendentes": c.get("pendente", 0),
        "em_analise": c.get("em_analise", 0),
        "aprovadas": c.get("aprovada", 0),
    }


def animais_para_solicitacao(db):
    return db.execute(
        """SELECT id_animal, nome, especie, status FROM animais
            WHERE arquivado = 0 AND status IN ('disponivel','em_processo') ORDER BY nome"""
    ).fetchall()


def proximas_acoes(status: str, tipo_usuario: str) -> list[str]:
    """Ações que o usuário pode executar a partir do estado atual."""
    return [
        novo for novo in sorted(TRANSICOES_SOLICITACAO.get(status, ()),
                                key=lambda x: ["em_analise", "aprovada", "concluida", "recusada", "cancelada"].index(x))
        if tem_permissao(tipo_usuario, PERMISSAO_TRANSICAO[novo])
    ]


def mudar_status(db, id_solicitacao: int, novo: str, usuario, parecer: str = "",
                 data_adocao: str | None = None, responsavel_entrega: str = "") -> None:
    s = obter(db, id_solicitacao)
    if not s:
        raise RegraNegocio("Solicitação não encontrada.")
    if novo not in TRANSICOES_SOLICITACAO.get(s["status"], set()):
        raise RegraNegocio(
            f"Não é possível mudar de “{STATUS_SOLICITACAO[s['status']]}” para “{STATUS_SOLICITACAO.get(novo, novo)}”."
        )
    if not tem_permissao(usuario["tipo"], PERMISSAO_TRANSICAO[novo]):
        raise RegraNegocio("Seu perfil não pode executar esta ação.")
    if novo == "recusada" and len(parecer) < 3:
        raise RegraNegocio("Informe o motivo da recusa.")

    id_animal = s["id_animal"]
    animal = obter_ou_erro(db, id_animal)

    if novo == "em_analise":
        if animal["status"] in ("adotado", "em_tratamento"):
            raise RegraNegocio(f"{animal['nome']} está {animal['status'].replace('_', ' ')} e não pode entrar em análise agora.")
        outra = db.execute(
            "SELECT 1 FROM solicitacoes_adocao WHERE id_animal=? AND status IN ('em_analise','aprovada') AND id_solicitacao!=?",
            (id_animal, id_solicitacao),
        ).fetchone()
        if outra:
            raise RegraNegocio("Já existe outra solicitação em análise ou aprovada para este animal.")

    if novo == "concluida":
        if animal["status"] == "em_tratamento":
            raise RegraNegocio("Conclua o tratamento veterinário antes de entregar o animal.")
        d_ado = data_adocao or date.today().isoformat()
        if d_ado > date.today().isoformat():
            raise RegraNegocio("A data da adoção não pode ser no futuro.")
        db.execute(
            "INSERT INTO adocoes (id_animal, id_solicitacao, data_adocao, responsavel_entrega, observacoes) VALUES (?,?,?,?,?)",
            (id_animal, id_solicitacao, d_ado, responsavel_entrega or usuario["nome"], parecer),
        )
        # Outras solicitações abertas do mesmo animal ficam sem efeito.
        db.execute(
            """UPDATE solicitacoes_adocao
                  SET status='recusada', parecer='Animal adotado por meio de outra solicitação.',
                      atualizado_em=datetime('now','localtime')
                WHERE id_animal=? AND id_solicitacao!=? AND status IN ('pendente','em_analise','aprovada')""",
            (id_animal, id_solicitacao),
        )

    novo_parecer = (f"{s['parecer']}\n{parecer}".strip() if parecer and s["parecer"] else (parecer or s["parecer"]))
    try:
        db.execute(
            """UPDATE solicitacoes_adocao SET status=?, parecer=?, atualizado_em=datetime('now','localtime'),
                      id_usuario=? WHERE id_solicitacao=?""",
            (novo, novo_parecer, usuario["id_usuario"], id_solicitacao),
        )
    except sqlite3.IntegrityError:
        raise RegraNegocio("Já existe outra solicitação em análise ou aprovada para este animal.")
    recalcular_status(db, id_animal)
    atividades.registrar(
        db, usuario["id_usuario"], "adocao", "solicitacao", id_solicitacao,
        f"Solicitação de {s['nome_adotante']} para {s['animal_nome']}: {STATUS_SOLICITACAO[novo].lower()}",
    )
