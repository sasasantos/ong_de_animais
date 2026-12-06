from ..db import escapar_like, paginar
from ..errors import RegraNegocio
from . import atividades
from .status import recalcular_status


def _filtros_sql(f: dict, so_disponiveis: bool = False):
    where, params = [], []
    if so_disponiveis:
        where.append("a.status = 'disponivel'")
        where.append("a.arquivado = 0")
    else:
        where.append("a.arquivado = ?")
        params.append(1 if f.get("arquivados") else 0)
        if f.get("status"):
            where.append("a.status = ?")
            params.append(f["status"])
    for campo in ("especie", "porte", "sexo"):
        if f.get(campo):
            where.append(f"a.{campo} = ?")
            params.append(f[campo])
    if f.get("q"):
        like = f"%{escapar_like(f['q'])}%"
        where.append("(a.nome LIKE ? ESCAPE '\\' OR a.raca LIKE ? ESCAPE '\\')")
        params += [like, like]
    return (" WHERE " + " AND ".join(where)) if where else "", params


def listar(db, filtros: dict, pagina: int, por_pagina: int, so_disponiveis: bool = False):
    where, params = _filtros_sql(filtros, so_disponiveis)
    total = db.execute(f"SELECT COUNT(*) FROM animais a{where}", params).fetchone()[0]
    pg = paginar(total, pagina, por_pagina)
    itens = db.execute(
        f"""SELECT a.* FROM animais a{where}
            ORDER BY a.data_cadastro DESC, a.id_animal DESC LIMIT ? OFFSET ?""",
        params + [por_pagina, pg["offset"]],
    ).fetchall()
    return itens, pg


def disponiveis_por_especie(db) -> dict:
    """Quantos animais disponíveis há por espécie, com o nome e a foto de um exemplo (para a home e a vitrine)."""
    linhas = db.execute(
        """SELECT especie, COUNT(*) AS n, MAX(id_animal) AS ultimo FROM animais
           WHERE status = 'disponivel' AND arquivado = 0 GROUP BY especie"""
    ).fetchall()
    saida = {}
    for r in linhas:
        ex = db.execute("SELECT nome, foto FROM animais WHERE id_animal = ?", (r["ultimo"],)).fetchone()
        saida[r["especie"]] = {"n": r["n"], "nome": ex["nome"], "foto": ex["foto"]}
    return saida


def obter(db, id_animal: int):
    return db.execute("SELECT * FROM animais WHERE id_animal = ?", (id_animal,)).fetchone()


def obter_ou_erro(db, id_animal: int):
    a = obter(db, id_animal)
    if not a:
        raise RegraNegocio("Animal não encontrado.")
    return a


def contagem_por_status(db) -> dict:
    linhas = db.execute(
        "SELECT status, COUNT(*) AS n FROM animais WHERE arquivado = 0 GROUP BY status"
    ).fetchall()
    return {r["status"]: r["n"] for r in linhas}


def criar(db, d: dict, foto: str | None, id_usuario: int) -> int:
    cur = db.execute(
        """INSERT INTO animais (nome, especie, raca, sexo, data_nasc, porte, data_cadastro, foto, observacoes)
           VALUES (:nome,:especie,:raca,:sexo,:data_nasc,:porte,:data_cadastro,:foto,:observacoes)""",
        {**d, "foto": foto},
    )
    id_animal = cur.lastrowid
    if d.get("resgate_local"):
        db.execute(
            """INSERT INTO resgates (id_animal, data_resgate, local_resgate, condicao_inicial)
               VALUES (?,?,?,?)""",
            (id_animal, d["resgate_data"], d["resgate_local"], d.get("resgate_condicao", "")),
        )
    if d.get("precisa_tratamento"):
        db.execute(
            """INSERT INTO tratamentos (id_animal, descricao, data_inicio, status)
               VALUES (?,?,?, 'em_andamento')""",
            (id_animal, "Avaliação veterinária inicial", d["data_cadastro"]),
        )
    recalcular_status(db, id_animal)
    atividades.registrar(db, id_usuario, "cadastro", "animal", id_animal, f"Cadastrou o animal {d['nome']}")
    return id_animal


def atualizar(db, id_animal: int, d: dict, foto: str | None, id_usuario: int) -> None:
    campos = {k: d[k] for k in ("nome", "especie", "raca", "sexo", "data_nasc", "porte", "data_cadastro", "observacoes")}
    sql = """UPDATE animais SET nome=:nome, especie=:especie, raca=:raca, sexo=:sexo, data_nasc=:data_nasc,
             porte=:porte, data_cadastro=:data_cadastro, observacoes=:observacoes"""
    if foto:
        sql += ", foto=:foto"
        campos["foto"] = foto
    campos["id"] = id_animal
    db.execute(sql + " WHERE id_animal=:id", campos)
    atividades.registrar(db, id_usuario, "edicao", "animal", id_animal, f"Editou o animal {d['nome']}")


def arquivar(db, id_animal: int, id_usuario: int) -> None:
    a = obter_ou_erro(db, id_animal)
    ativa = db.execute(
        "SELECT 1 FROM solicitacoes_adocao WHERE id_animal=? AND status IN ('pendente','em_analise','aprovada')",
        (id_animal,),
    ).fetchone()
    if ativa:
        raise RegraNegocio("Há solicitações de adoção em aberto para este animal. Resolva-as antes de arquivar.")
    db.execute("UPDATE animais SET arquivado = 1 WHERE id_animal = ?", (id_animal,))
    atividades.registrar(db, id_usuario, "arquivo", "animal", id_animal, f"Arquivou o animal {a['nome']}")


def restaurar(db, id_animal: int, id_usuario: int) -> None:
    a = obter_ou_erro(db, id_animal)
    db.execute("UPDATE animais SET arquivado = 0 WHERE id_animal = ?", (id_animal,))
    atividades.registrar(db, id_usuario, "restauro", "animal", id_animal, f"Restaurou o animal {a['nome']}")


def linha_do_tempo(db, id_animal: int) -> list[dict]:
    """Eventos do animal (resgate, saúde, adoção) em ordem cronológica decrescente."""
    ev = []
    for r in db.execute("SELECT * FROM resgates WHERE id_animal=?", (id_animal,)):
        ev.append({"data": r["data_resgate"], "tipo": "resgate", "titulo": "Resgatado",
                   "detalhe": r["local_resgate"] + (f" — {r['condicao_inicial']}" if r["condicao_inicial"] else "")})
    for r in db.execute("SELECT * FROM consultas WHERE id_animal=?", (id_animal,)):
        ev.append({"data": r["data_consulta"], "tipo": "consulta", "titulo": "Consulta veterinária",
                   "detalhe": r["motivo"] + (f" — {r['diagnostico']}" if r["diagnostico"] else "")})
    for r in db.execute("SELECT * FROM vacinas WHERE id_animal=?", (id_animal,)):
        ev.append({"data": r["data_aplicacao"], "tipo": "vacina", "titulo": "Vacina aplicada", "detalhe": r["nome_vacina"]})
    for r in db.execute("SELECT * FROM tratamentos WHERE id_animal=?", (id_animal,)):
        ev.append({"data": r["data_inicio"], "tipo": "tratamento", "titulo": "Tratamento iniciado", "detalhe": r["descricao"]})
        if r["status"] == "concluido" and r["data_fim"]:
            ev.append({"data": r["data_fim"], "tipo": "tratamento", "titulo": "Tratamento concluído", "detalhe": r["descricao"]})
    for r in db.execute("SELECT * FROM solicitacoes_adocao WHERE id_animal=?", (id_animal,)):
        ev.append({"data": r["data_solicitacao"], "tipo": "adocao", "titulo": "Solicitação de adoção",
                   "detalhe": r["nome_adotante"]})
    for r in db.execute("SELECT * FROM adocoes WHERE id_animal=?", (id_animal,)):
        ev.append({"data": r["data_adocao"], "tipo": "adocao", "titulo": "Adoção concluída", "detalhe": r["responsavel_entrega"]})
    ev.sort(key=lambda e: e["data"] or "", reverse=True)
    return ev

