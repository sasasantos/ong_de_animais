"""Migração SEGURA do banco original ("ong de animais.db") para o esquema v2.

- Nunca altera o arquivo original: faz um backup e grava em um arquivo NOVO.
- Senhas em texto puro são convertidas para hash (scrypt/pbkdf2 do Werkzeug).
- Corrige tabelas com espaço no nome ("animais ", "usuarios "), absorve `login` e `funcionarios`.
- Mantém a coerência: animais legados "Adotado"/"Em tratamento" ganham o registro que sustenta o status.
"""
import sqlite3
from datetime import datetime
from pathlib import Path

from werkzeug.security import generate_password_hash

from .db import conectar, criar_esquema
from .validators import normalizar, senha_forte

RELATORIO = list[str]


def _tabelas(conn) -> dict[str, str]:
    """Mapeia nome limpo -> nome real (o original tem 'animais ' e 'usuarios ' com espaço)."""
    return {r[0].strip().lower(): r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def _linhas(conn, tabelas, nome):
    real = tabelas.get(nome)
    if not real:
        return []
    return conn.execute(f'SELECT * FROM "{real}"').fetchall()


def _val(row, *chaves, padrao=""):
    for k in chaves:
        if k in row.keys() and row[k] not in (None, ""):
            return row[k]
    return padrao


def _tipo(valor) -> str:
    n = normalizar(valor)
    if n.startswith("admin"):
        return "admin"
    if n.startswith("vet"):
        return "veterinario"
    if n.startswith("volunt"):
        return "voluntario"
    return "comum"


def _status_animal_legado(valor) -> str:
    n = normalizar(valor)
    if "adot" in n:
        return "adotado"
    if "trat" in n:
        return "em_tratamento"
    if "process" in n or "anal" in n:
        return "em_processo"
    return "disponivel"


def _status_tratamento(valor) -> str:
    n = normalizar(valor)
    if any(x in n for x in ("conclu", "finaliz", "encerr", "curado")):
        return "concluido"
    if "suspen" in n:
        return "suspenso"
    return "em_andamento"


def _status_solicitacao(valor) -> str:
    n = normalizar(valor)
    mapa = {"pendente": "pendente", "em analise": "em_analise", "analise": "em_analise", "aprovada": "aprovada",
            "aprovado": "aprovada", "recusada": "recusada", "recusado": "recusada", "concluida": "concluida",
            "cancelada": "cancelada", "aguardando": "pendente"}
    return mapa.get(n, "pendente")


def _especie(v):
    n = normalizar(v)
    return "Cachorro" if n in ("cachorro", "cao", "cão", "canino") else ("Gato" if n in ("gato", "felino") else "Outro")


def _porte(v):
    n = normalizar(v)
    return "Pequeno" if n.startswith("peq") else ("Grande" if n.startswith("gra") else "Médio")


def _sexo(v):
    n = normalizar(v)
    return "Macho" if n.startswith("m") else ("Fêmea" if n.startswith("f") else "Não informado")


def _hash(senha: str) -> str:
    s = str(senha)
    return s if s.startswith(("scrypt:", "pbkdf2:")) else generate_password_hash(s)


def _banco_vazio(caminho: Path) -> bool:
    """True se o banco não tem nenhum usuário nem animal (ex.: o criado automaticamente na 1ª execução)."""
    try:
        conn = sqlite3.connect(caminho)
        try:
            return all(conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0 for t in ("usuarios", "animais"))
        finally:
            conn.close()
    except sqlite3.Error:
        return False


def migrar(origem: str, destino: str, admin_email: str | None = None) -> RELATORIO:
    origem_p, destino_p = Path(origem), Path(destino)
    if not origem_p.exists():
        raise FileNotFoundError(f"Banco original não encontrado: {origem}")
    if destino_p.exists() and destino_p.stat().st_size > 0:
        if not _banco_vazio(destino_p):
            raise FileExistsError(f"O destino já tem dados: {destino}. Apague-o ou escolha outro caminho (--destino).")
        for ext in ("", "-wal", "-shm"):  # o app cria um banco vazio ao iniciar; ele pode ser substituído com segurança
            Path(str(destino_p) + ext).unlink(missing_ok=True)

    rel: RELATORIO = []
    # 1) Backup físico do original (API de backup do SQLite — seguro mesmo com WAL)
    backup = origem_p.with_name(f"{origem_p.stem}.backup-{datetime.now():%Y%m%d-%H%M%S}.db")
    src = sqlite3.connect(origem)
    with sqlite3.connect(backup) as dst:
        src.backup(dst)
    rel.append(f"Backup do original: {backup}")
    src.row_factory = sqlite3.Row
    tab = _tabelas(src)

    destino_p.parent.mkdir(parents=True, exist_ok=True)
    novo = conectar(destino)
    try:
        criar_esquema(novo)
        novo.execute("BEGIN")

        # ---- usuários (usuarios + login + funcionarios) ----
        vistos: set[str] = set()
        n_hash = fracas = duplicados = 0
        for r in _linhas(src, tab, "usuarios"):
            email = str(_val(r, "email")).strip().lower()
            if not email:
                continue
            if email in vistos:
                duplicados += 1
                rel.append(f"AVISO: e-mail duplicado ignorado em usuarios: {email} (id {_val(r, 'id_usuario')}).")
                continue
            vistos.add(email)
            senha = str(_val(r, "senha", padrao=""))
            fraca = bool(senha) and not senha.startswith(("scrypt:", "pbkdf2:")) and senha_forte(senha) is not None
            fracas += fraca
            if not senha:
                rel.append(f"AVISO: usuário {email} sem senha — conta criada inativa.")
            novo.execute(
                "INSERT INTO usuarios (id_usuario, nome, email, senha_hash, tipo, cargo, status, exigir_troca_senha) VALUES (?,?,?,?,?,?,?,?)",
                (r["id_usuario"] if "id_usuario" in r.keys() else None,
                 str(_val(r, "nome", padrao=email.split("@")[0])).strip() or email.split("@")[0], email,
                 _hash(senha or "!"), _tipo(_val(r, "tipo")), str(_val(r, "cargo")),
                 "ativo" if senha and normalizar(_val(r, "status", padrao="ativo")) != "inativo" else "inativo",
                 1 if fraca else 0),
            )
            n_hash += 1
        extras = 0
        for nome_tab in ("login", "funcionarios"):
            for r in _linhas(src, tab, nome_tab):
                email = str(_val(r, "email")).strip().lower()
                if not email or email in vistos:
                    continue
                vistos.add(email)
                senha = str(_val(r, "senha", padrao=""))
                fraca = bool(senha) and not senha.startswith(("scrypt:", "pbkdf2:")) and senha_forte(senha) is not None
                fracas += fraca
                novo.execute(
                    "INSERT INTO usuarios (nome, email, senha_hash, tipo, status, exigir_troca_senha) VALUES (?,?,?,?,?,?)",
                    (str(_val(r, "nome", padrao=email.split("@")[0])), email, _hash(senha or "!"), "comum",
                     "inativo" if (not senha or normalizar(_val(r, "status", padrao="ativo")) == "inativo") else "ativo",
                     1 if fraca else 0),
                )
                extras += 1
        rel.append(f"Usuários migrados: {n_hash} (+{extras} vindos de login/funcionarios). Senhas convertidas para hash.")
        if fracas:
            rel.append(f"AVISO: {fracas} conta(s) com senha fraca — será exigida troca de senha no próximo login.")

        if admin_email:
            alvo = novo.execute("SELECT id_usuario FROM usuarios WHERE email = ?", (admin_email.strip().lower(),)).fetchone()
            if not alvo:
                raise ValueError(f"--admin: o e-mail {admin_email} não existe no banco original.")
            novo.execute("UPDATE usuarios SET tipo='admin', status='ativo' WHERE id_usuario=?", (alvo[0],))
            rel.append(f"{admin_email} definido(a) como Administrador.")

        if novo.execute("SELECT COUNT(*) FROM usuarios WHERE tipo='admin' AND status='ativo'").fetchone()[0] == 0:
            primeiro = novo.execute("SELECT id_usuario, email FROM usuarios WHERE status='ativo' ORDER BY id_usuario LIMIT 1").fetchone()
            if primeiro:
                novo.execute("UPDATE usuarios SET tipo='admin' WHERE id_usuario=?", (primeiro[0],))
                rel.append(f"AVISO: nenhum --admin informado. {primeiro[1]} (primeiro usuário ativo) foi promovido(a) a Administrador — revise em Usuários.")
            else:
                rel.append("AVISO: nenhum usuário ativo. Rode `flask --app app create-admin`.")

        # ---- animais ----
        ids_animais: set[int] = set()
        status_legado: dict[int, str] = {}
        for r in _linhas(src, tab, "animais"):
            ida = r["id_animal"]
            ids_animais.add(ida)
            status_legado[ida] = _status_animal_legado(_val(r, "status"))
            novo.execute(
                """INSERT INTO animais (id_animal, nome, especie, raca, sexo, data_nasc, porte, status, data_cadastro, observacoes)
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (ida, str(_val(r, "nome", padrao="Sem nome")), _especie(_val(r, "especie")),
                 str(_val(r, "raca", padrao="SRD")), _sexo(_val(r, "sexo")),
                 _val(r, "data de nasc", "data_nasc", padrao=None), _porte(_val(r, "porte")),
                 "disponivel", str(_val(r, "data_cadastro", padrao=datetime.now().strftime("%Y-%m-%d"))),
                 str(_val(r, "observacoes"))),
            )
        rel.append(f"Animais migrados: {len(ids_animais)}")

        def filhos(nome_tab, sql, extrair):
            ok = pulados = 0
            for r in _linhas(src, tab, nome_tab):
                if r["id_animal"] not in ids_animais:
                    pulados += 1
                    continue
                novo.execute(sql, extrair(r))
                ok += 1
            rel.append(f"{nome_tab}: {ok} migrados" + (f", {pulados} ignorados (animal inexistente)" if pulados else ""))

        filhos("resgates",
               "INSERT INTO resgates (id_animal,data_resgate,local_resgate,responsavel,condicao_inicial,observacoes) VALUES (?,?,?,?,?,?)",
               lambda r: (r["id_animal"], r["data_resgate"], _val(r, "local_resgate", "local"), _val(r, "responsavel"),
                          _val(r, "condicao_inicial"), _val(r, "observacoes")))
        filhos("consultas",
               "INSERT INTO consultas (id_animal,data_consulta,veterinario,motivo,diagnostico,observacoes) VALUES (?,?,?,?,?,?)",
               lambda r: (r["id_animal"], r["data_consulta"], _val(r, "veterinario"), _val(r, "motivo"),
                          _val(r, "diagnostico"), _val(r, "observacoes")))
        filhos("vacinas",
               "INSERT INTO vacinas (id_animal,nome_vacina,data_aplicacao,proxima_dose,observacoes) VALUES (?,?,?,?,?)",
               lambda r: (r["id_animal"], _val(r, "nome_vacina", "vacina"), r["data_aplicacao"],
                          _val(r, "proxima_dose", padrao=None), _val(r, "observacoes")))
        filhos("tratamento",
               "INSERT INTO tratamentos (id_animal,descricao,medicamento,data_inicio,data_fim,status,observacoes) VALUES (?,?,?,?,?,?,?)",
               lambda r: (r["id_animal"], _val(r, "descricao", padrao="Tratamento"), _val(r, "medicamento"), r["data_inicio"],
                          _val(r, "data_fim", padrao=None), _status_tratamento(_val(r, "status")), _val(r, "observacoes")))

        # solicitações (status legado era INTEGER; texto reconhecido, o resto vira 'pendente')
        mapa_sol: dict[int, int] = {}
        for r in _linhas(src, tab, "solicitacoes_adocao"):
            if r["id_animal"] not in ids_animais:
                rel.append(f"AVISO: solicitação {r['id_solicitacao']} ignorada (animal inexistente).")
                continue
            st = _status_solicitacao(_val(r, "status"))
            if isinstance(r["status"], int) or str(r["status"]).isdigit():
                rel.append(f"AVISO: solicitação {r['id_solicitacao']} tinha status numérico ambíguo; definido como 'pendente'.")
            if st in ("em_analise", "aprovada") and novo.execute(
                    "SELECT 1 FROM solicitacoes_adocao WHERE id_animal=? AND status IN ('em_analise','aprovada')", (r["id_animal"],)).fetchone():
                st = "pendente"
            cur = novo.execute(
                """INSERT INTO solicitacoes_adocao (id_solicitacao,id_animal,nome_adotante,cpf,telefone,email,endereco,data_solicitacao,status)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (r["id_solicitacao"], r["id_animal"], str(_val(r, "nome_adotante", padrao="Não informado")), _val(r, "cpf"),
                 _val(r, "telefone"), _val(r, "email"), _val(r, "endereco"),
                 _val(r, "data_solicitacao", padrao=datetime.now().strftime("%Y-%m-%d")), st))
            mapa_sol[r["id_solicitacao"]] = cur.lastrowid
        rel.append(f"solicitacoes_adocao: {len(mapa_sol)} migradas")

        n_ad = 0
        for r in _linhas(src, tab, "adocoes"):
            if r["id_animal"] not in ids_animais or r["id_solicitacao"] not in mapa_sol:
                rel.append(f"AVISO: adoção {r['id_adocao']} ignorada (animal/solicitação inexistente).")
                continue
            novo.execute("UPDATE solicitacoes_adocao SET status='concluida' WHERE id_solicitacao=?", (r["id_solicitacao"],))
            novo.execute("INSERT INTO adocoes (id_animal,id_solicitacao,data_adocao,responsavel_entrega,observacoes) VALUES (?,?,?,?,?)",
                         (r["id_animal"], r["id_solicitacao"], r["data_adocao"], _val(r, "responsavel_entrega"), _val(r, "observacoes")))
            n_ad += 1
        rel.append(f"adocoes: {n_ad} migradas")

        for nome_tab, sql, cols in (
            ("doacoes", "INSERT INTO doacoes (nome_doador,tipo,valor,data_doacao,descricao,observacoes) VALUES (?,?,?,?,?,?)",
             ("nome_doador", "tipo", "valor", "data_doacao", "descricao", "observacoes")),
            ("responsaveis", "INSERT INTO responsaveis (nome,cpf,telefone,email,endereco,tipo,status) VALUES (?,?,?,?,?,?,?)",
             ("nome", "cpf", "telefone", "email", "endereco", "tipo", "status")),
        ):
            linhas = _linhas(src, tab, nome_tab)
            for r in linhas:
                novo.execute(sql, tuple(_val(r, c, padrao=0 if c == "valor" else "") for c in cols))
            rel.append(f"{nome_tab}: {len(linhas)} migrados")

        # ---- coerência de status: o status legado precisa ser sustentado por registros ----
        hoje = datetime.now().strftime("%Y-%m-%d")
        for ida, st in status_legado.items():
            if st == "adotado" and not novo.execute("SELECT 1 FROM adocoes WHERE id_animal=?", (ida,)).fetchone():
                cur = novo.execute(
                    """INSERT INTO solicitacoes_adocao (id_animal,nome_adotante,observacoes,origem,status,data_solicitacao)
                       VALUES (?,?,?,'interno','concluida',?)""",
                    (ida, "Adotante não informado (registro legado)", "Criado na migração para sustentar o status 'Adotado'.", hoje))
                novo.execute("INSERT INTO adocoes (id_animal,id_solicitacao,data_adocao,responsavel_entrega,observacoes) VALUES (?,?,?,?,?)",
                             (ida, cur.lastrowid, hoje, "Migração", "Completar dados do adotante."))
                rel.append(f"AVISO: animal #{ida} estava 'Adotado' sem registro de adoção — criado registro legado para completar.")
            if st == "em_tratamento" and not novo.execute("SELECT 1 FROM tratamentos WHERE id_animal=? AND status='em_andamento'", (ida,)).fetchone():
                novo.execute("INSERT INTO tratamentos (id_animal,descricao,data_inicio,status,observacoes) VALUES (?,?,?,'em_andamento',?)",
                             (ida, "Tratamento em andamento (registro legado)", hoje, "Criado na migração para sustentar o status 'Em tratamento'."))
                rel.append(f"AVISO: animal #{ida} estava 'Em tratamento' sem registro — criado tratamento legado para completar.")
        from .services.status import recalcular_status
        for ida in ids_animais:
            recalcular_status(novo, ida)

        novo.commit()
        problemas = novo.execute("PRAGMA foreign_key_check").fetchall()
        integridade = novo.execute("PRAGMA integrity_check").fetchone()[0]
        rel.append(f"Verificação: integrity_check={integridade}; violações de chave estrangeira={len(problemas)}")
        if problemas or integridade != "ok":
            raise RuntimeError("Falha na verificação de integridade pós-migração.")
    except Exception:
        novo.rollback()
        novo.close()
        for ext in ("", "-wal", "-shm"):
            Path(str(destino_p) + ext).unlink(missing_ok=True)  # não deixa banco pela metade
        raise
    finally:
        src.close()
        try:
            novo.close()
        except Exception:
            pass
    return rel
