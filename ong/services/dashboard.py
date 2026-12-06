from datetime import date

from ..constants import STATUS_ANIMAL
from . import adocoes as svc_adocoes
from . import atividades, saude

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def _ultimos_meses(n: int = 6):
    hoje = date.today()
    ano, mes = hoje.year, hoje.month
    meses = []
    for _ in range(n):
        meses.append((ano, mes))
        mes -= 1
        if mes == 0:
            ano, mes = ano - 1, 12
    return list(reversed(meses))


def montar(db) -> dict:
    por_status = {r["status"]: r["n"] for r in db.execute(
        "SELECT status, COUNT(*) n FROM animais WHERE arquivado = 0 GROUP BY status")}
    total = sum(por_status.values())
    vac_pend = saude.vacinas_pendentes(db)
    sol = svc_adocoes.kpis(db)

    kpis = {
        "total": total,
        "disponiveis": por_status.get("disponivel", 0),
        "em_processo": por_status.get("em_processo", 0),
        "adotados": por_status.get("adotado", 0),
        "em_tratamento": por_status.get("em_tratamento", 0),
        "vacinas_pendentes": len(vac_pend),
        "solicitacoes_abertas": sol["pendentes"] + sol["em_analise"] + sol["aprovadas"],
    }

    situacao = [{"chave": k, "rotulo": STATUS_ANIMAL[k], "valor": por_status.get(k, 0)} for k in STATUS_ANIMAL]
    especies = [dict(r) for r in db.execute(
        "SELECT especie AS rotulo, COUNT(*) AS valor FROM animais WHERE arquivado=0 GROUP BY especie ORDER BY valor DESC")]

    inicio = f"{_ultimos_meses()[0][0]:04d}-{_ultimos_meses()[0][1]:02d}-01"
    contagem = {r["ym"]: r["n"] for r in db.execute(
        "SELECT substr(data_resgate,1,7) ym, COUNT(*) n FROM resgates WHERE data_resgate >= ? GROUP BY ym", (inicio,))}
    resgates = [{"rotulo": MESES[m - 1], "valor": contagem.get(f"{a:04d}-{m:02d}", 0)} for a, m in _ultimos_meses()]

    pendencias = []
    for v in vac_pend[:5]:
        atrasada = v["proxima_dose"] < date.today().isoformat()
        pendencias.append({
            "tipo": "vacina", "urgente": atrasada, "animal_id": v["animal_id"],
            "texto": f"Vacina {v['nome_vacina']} — {v['animal_nome']}",
            "prazo": v["proxima_dose"], "atrasada": atrasada,
        })
    for s in db.execute(
        """SELECT s.id_solicitacao, s.status, s.data_solicitacao, a.nome FROM solicitacoes_adocao s
             JOIN animais a ON a.id_animal = s.id_animal
            WHERE s.status IN ('pendente','em_analise','aprovada')
            ORDER BY s.data_solicitacao ASC LIMIT 5"""):
        pendencias.append({
            "tipo": "adocao", "urgente": False, "solicitacao_id": s["id_solicitacao"],
            "texto": f"Solicitação de adoção — {s['nome']}", "prazo": s["data_solicitacao"], "atrasada": False,
        })

    return {
        "kpis": kpis,
        "situacao": situacao,
        "especies": especies,
        "resgates": resgates,
        "resgates_max": max([r["valor"] for r in resgates] + [1]),
        "pendencias": pendencias,
        "atividades": atividades.recentes(db, 8),
        "tratamentos_ativos": db.execute(
            """SELECT t.descricao, a.nome, a.id_animal FROM tratamentos t JOIN animais a ON a.id_animal=t.id_animal
                WHERE t.status='em_andamento' AND a.arquivado=0 ORDER BY t.data_inicio LIMIT 5""").fetchall(),
    }
