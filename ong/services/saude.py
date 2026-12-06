from datetime import date, timedelta

from ..errors import RegraNegocio
from ..constants import TIPOS_REGISTRO_SAUDE
from . import atividades
from .animais import obter_ou_erro
from .status import recalcular_status

# Uma vacina só gera pendência se sua "próxima dose" ainda não foi cumprida, isto é,
# NÃO existe aplicação posterior da mesma vacina para o mesmo animal.
_SQL_PROXIMAS = """
    SELECT v.*, a.nome AS animal_nome, a.id_animal AS animal_id
      FROM vacinas v JOIN animais a ON a.id_animal = v.id_animal
     WHERE a.arquivado = 0 AND a.status != 'adotado'
       AND v.proxima_dose IS NOT NULL AND v.proxima_dose >= :de AND v.proxima_dose <= :ate
       AND NOT EXISTS (SELECT 1 FROM vacinas v2
                        WHERE v2.id_animal = v.id_animal
                          AND v2.nome_vacina = v.nome_vacina COLLATE NOCASE
                          AND v2.data_aplicacao > v.data_aplicacao)
     ORDER BY v.proxima_dose ASC"""


def _iso(dias: int) -> str:
    return (date.today() + timedelta(days=dias)).isoformat()


def vacinas_pendentes(db):
    """Atrasadas ou vencendo em até 7 dias."""
    return db.execute(_SQL_PROXIMAS, {"de": "0000-01-01", "ate": _iso(7)}).fetchall()


def vacinas_proximas(db):
    """Vencem entre 8 e 30 dias."""
    return db.execute(_SQL_PROXIMAS, {"de": _iso(8), "ate": _iso(30)}).fetchall()


def _superada(v, todas) -> bool:
    nome = v["nome_vacina"].lower()
    return any(o["nome_vacina"].lower() == nome and o["data_aplicacao"] > v["data_aplicacao"] for o in todas)


def _situacao(v, todas) -> str:
    if not v["proxima_dose"] or _superada(v, todas):
        return "em_dia"
    if v["proxima_dose"] < date.today().isoformat():
        return "atrasada"
    return "vence_em_breve" if v["proxima_dose"] <= _iso(7) else "em_dia"


def prontuario(db, id_animal: int) -> dict:
    profissional = "p.nome AS profissional_nome, p.especialidade AS profissional_especialidade, p.tipo_registro, p.registro"
    vac = db.execute(f"SELECT v.*, {profissional} FROM vacinas v LEFT JOIN profissionais_saude p USING(id_profissional) WHERE v.id_animal=? ORDER BY v.data_aplicacao DESC, v.id_vacina DESC", (id_animal,)).fetchall()
    con = db.execute(f"SELECT c.*, {profissional} FROM consultas c LEFT JOIN profissionais_saude p USING(id_profissional) WHERE c.id_animal=? ORDER BY c.data_consulta DESC, c.id_consulta DESC", (id_animal,)).fetchall()
    tra = db.execute(f"SELECT t.*, {profissional} FROM tratamentos t LEFT JOIN profissionais_saude p USING(id_profissional) WHERE t.id_animal=? ORDER BY (t.status='em_andamento') DESC, t.data_inicio DESC", (id_animal,)).fetchall()
    registros = db.execute(
        f"SELECT r.*, {profissional} FROM registros_saude r LEFT JOIN profissionais_saude p USING(id_profissional) "
        "WHERE r.id_animal=? ORDER BY r.data_registro DESC, r.id_registro DESC", (id_animal,)
    ).fetchall()

    vacinas = [{**dict(v), "situacao": _situacao(v, vac)} for v in vac]
    validas = [v for v in vac if v["proxima_dose"] and not _superada(v, vac)]
    proxima = min(validas, key=lambda v: v["proxima_dose"]) if validas else None
    hoje = date.today().isoformat()
    com_peso = next((c for c in con if c["peso_kg"]), None)
    retornos = [c for c in con if c["retorno_em"] and c["retorno_em"] >= hoje]
    return {
        "vacinas": vacinas,
        "consultas": con,
        "tratamentos": tra,
        "registros": registros,
        "resumo": {
            "vacinas": len(vac),
            "consultas": len(con),
            "tratamentos_ativos": sum(1 for t in tra if t["status"] == "em_andamento"),
            "outros_registros": len(registros),
            "pendencias": sum(1 for v in vacinas if v["situacao"] in ("atrasada", "vence_em_breve")),
            "ultima_vacina": vac[0] if vac else None,
            "proxima_vacina": proxima,
            "ultimo_peso": com_peso,
            "proximo_retorno": min(retornos, key=lambda c: c["retorno_em"]) if retornos else None,
        },
    }


def resumo_geral(db) -> dict:
    hoje = date.today().isoformat()
    return {
        "em_tratamento": db.execute(
            """SELECT t.*, a.nome AS animal_nome, a.id_animal AS animal_id, a.foto, a.especie
                 FROM tratamentos t JOIN animais a ON a.id_animal = t.id_animal
                WHERE t.status = 'em_andamento' AND a.arquivado = 0
                ORDER BY t.data_inicio ASC"""
        ).fetchall(),
        "vacinas_pendentes": vacinas_pendentes(db),
        "vacinas_proximas": vacinas_proximas(db),
        "consultas_recentes": db.execute(
            """SELECT c.*, a.nome AS animal_nome, a.id_animal AS animal_id
                 FROM consultas c JOIN animais a ON a.id_animal = c.id_animal
                WHERE a.arquivado = 0
                ORDER BY c.data_consulta DESC, c.id_consulta DESC LIMIT 6"""
        ).fetchall(),
        "retornos": db.execute(
            """SELECT c.*, a.nome AS animal_nome, a.id_animal AS animal_id
                 FROM consultas c JOIN animais a ON a.id_animal = c.id_animal
                WHERE a.arquivado = 0 AND c.retorno_em >= ?
                ORDER BY c.retorno_em ASC LIMIT 6""", (hoje,)
        ).fetchall(),
        "consultas_30d": db.execute(
            "SELECT COUNT(*) FROM consultas WHERE data_consulta >= ?", (_iso(-30),)
        ).fetchone()[0],
    }


def _checar_editavel(db, id_animal: int):
    a = obter_ou_erro(db, id_animal)
    if a["arquivado"]:
        raise RegraNegocio("Animal arquivado: restaure-o antes de registrar novos dados de saúde.")
    return a


def _profissional_selecionado(db, d):
    id_profissional = d.get("id_profissional")
    if not id_profissional:
        return None
    profissional = db.execute(
        "SELECT * FROM profissionais_saude WHERE id_profissional=? AND status='ativo'", (id_profissional,)
    ).fetchone()
    if not profissional:
        raise RegraNegocio("O profissional selecionado não está cadastrado ou está inativo.")
    return profissional


def registrar_vacina(db, id_animal, d, id_usuario):
    a = _checar_editavel(db, id_animal)
    profissional = _profissional_selecionado(db, d)
    veterinario = profissional["nome"] if profissional else d.get("veterinario", "")
    cur = db.execute(
        """INSERT INTO vacinas (id_animal, id_profissional, nome_vacina, dose, lote, data_aplicacao, proxima_dose, veterinario, observacoes)
           VALUES (:id_animal,:id_profissional,:nome_vacina,:dose,:lote,:data_aplicacao,:proxima_dose,:veterinario,:observacoes)""",
        {**d, "id_animal": id_animal, "id_profissional": profissional["id_profissional"] if profissional else None,
         "veterinario": veterinario},
    )
    atividades.registrar(db, id_usuario, "saude", "vacina", cur.lastrowid, f"Registrou vacina {d['nome_vacina']} para {a['nome']}")


def registrar_consulta(db, id_animal, d, id_usuario):
    a = _checar_editavel(db, id_animal)
    profissional = _profissional_selecionado(db, d)
    veterinario = profissional["nome"] if profissional else d.get("veterinario", "")
    cur = db.execute(
        """INSERT INTO consultas (id_animal, id_profissional, data_consulta, veterinario, motivo, diagnostico, observacoes, peso_kg, retorno_em)
           VALUES (:id_animal,:id_profissional,:data_consulta,:veterinario,:motivo,:diagnostico,:observacoes,:peso_kg,:retorno_em)""",
        {**d, "id_animal": id_animal, "id_profissional": profissional["id_profissional"] if profissional else None,
         "veterinario": veterinario},
    )
    atividades.registrar(db, id_usuario, "saude", "consulta", cur.lastrowid, f"Registrou consulta de {a['nome']}")


def registrar_tratamento(db, id_animal, d, id_usuario):
    a = _checar_editavel(db, id_animal)
    profissional = _profissional_selecionado(db, d)
    if a["status"] == "adotado":
        raise RegraNegocio("Este animal já foi adotado; novos tratamentos devem ser acompanhados pelo adotante.")
    status = "concluido" if d["data_fim"] and d["data_fim"] < date.today().isoformat() else "em_andamento"
    cur = db.execute(
        """INSERT INTO tratamentos (id_animal, id_profissional, descricao, medicamento, dosagem, frequencia, data_inicio, data_fim, status, observacoes)
           VALUES (:id_animal,:id_profissional,:descricao,:medicamento,:dosagem,:frequencia,:data_inicio,:data_fim,:status,:observacoes)""",
        {**d, "id_animal": id_animal, "id_profissional": profissional["id_profissional"] if profissional else None,
         "status": status},
    )
    recalcular_status(db, id_animal)
    atividades.registrar(db, id_usuario, "saude", "tratamento", cur.lastrowid, f"Iniciou tratamento de {a['nome']}: {d['descricao']}")


def registrar_registro(db, id_animal, d, id_usuario):
    a = _checar_editavel(db, id_animal)
    if a["status"] == "adotado":
        raise RegraNegocio("Este animal já foi adotado; registros clínicos devem ser acompanhados pelo adotante.")
    if d.get("tipo") not in TIPOS_REGISTRO_SAUDE:
        raise RegraNegocio("Tipo de registro de saúde inválido.")
    profissional = _profissional_selecionado(db, d)
    cur = db.execute(
        """INSERT INTO registros_saude
           (id_animal, id_profissional, tipo, titulo, data_registro, detalhes, produto, dosagem, frequencia, resultado, proxima_data)
           VALUES (:id_animal, :id_profissional, :tipo, :titulo, :data_registro, :detalhes, :produto, :dosagem, :frequencia, :resultado, :proxima_data)""",
        {**d, "id_animal": id_animal, "id_profissional": profissional["id_profissional"] if profissional else None},
    )
    atividades.registrar(db, id_usuario, "saude", "registro_saude", cur.lastrowid,
                         f"Registrou {TIPOS_REGISTRO_SAUDE[d['tipo']].lower()} para {a['nome']}: {d['titulo']}")


def mudar_status_tratamento(db, id_tratamento: int, novo: str, id_usuario: int) -> int:
    t = db.execute("SELECT * FROM tratamentos WHERE id_tratamento=?", (id_tratamento,)).fetchone()
    if not t:
        raise RegraNegocio("Tratamento não encontrado.")
    fim = date.today().isoformat() if novo == "concluido" else (t["data_fim"] if novo == "suspenso" else None)
    db.execute("UPDATE tratamentos SET status=?, data_fim=? WHERE id_tratamento=?", (novo, fim, id_tratamento))
    recalcular_status(db, t["id_animal"])
    atividades.registrar(db, id_usuario, "saude", "tratamento", id_tratamento, f"Marcou tratamento '{t['descricao']}' como {novo.replace('_', ' ')}")
    return t["id_animal"]


TABELAS_REMOVIVEIS = {
    "vacina": ("vacinas", "id_vacina"),
    "consulta": ("consultas", "id_consulta"),
    "tratamento": ("tratamentos", "id_tratamento"),
    "registro_saude": ("registros_saude", "id_registro"),
}


def remover_registro(db, tipo: str, id_registro: int, id_usuario: int) -> int:
    if tipo not in TABELAS_REMOVIVEIS:
        raise RegraNegocio("Tipo de registro inválido.")
    tabela, pk = TABELAS_REMOVIVEIS[tipo]  # nomes vêm de whitelist, nunca do usuário
    r = db.execute(f"SELECT id_animal FROM {tabela} WHERE {pk} = ?", (id_registro,)).fetchone()
    if not r:
        raise RegraNegocio("Registro não encontrado.")
    db.execute(f"DELETE FROM {tabela} WHERE {pk} = ?", (id_registro,))
    recalcular_status(db, r["id_animal"])
    atividades.registrar(db, id_usuario, "saude", tipo, id_registro, f"Removeu registro de {tipo}")
    return r["id_animal"]
