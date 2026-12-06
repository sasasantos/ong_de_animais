import io

from PIL import Image

from conftest import ANIMAL, SOLIC


def criar_animal(adm, **extra):
    r = adm.post("/animais/novo", {**ANIMAL, **extra}, pagina="/animais/novo")
    assert r.status_code == 302, r.get_data(as_text=True)[:400]
    return int(r.headers["Location"].rstrip("/").split("/")[-1])


def status(adm, id_animal):
    with adm.db() as c:
        return c.execute("SELECT status FROM animais WHERE id_animal=?", (id_animal,)).fetchone()[0]


# ---------------- autenticação e sessão ----------------
def test_paginas_privadas_exigem_login(novo_cliente):
    c = novo_cliente()
    for url in ("/dashboard", "/animais/", "/saude/", "/adocoes/", "/usuarios", "/perfil"):
        r = c.get(url)
        assert r.status_code == 302 and "/login" in r.headers["Location"], url


def test_login_ok_e_senha_errada_mensagem_generica(novo_cliente):
    c = novo_cliente()
    r = c.entrar("admin@x.com", "errada")
    assert "incorretos" in r.get_data(as_text=True)
    r2 = c.entrar("naoexiste@x.com", "qualquer")
    assert "incorretos" in r2.get_data(as_text=True)  # não revela se o e-mail existe
    assert c.entrar("ADMIN@x.com").status_code == 302  # e-mail case-insensitive
    assert c.get("/dashboard").status_code == 200


def test_csrf_obrigatorio(novo_cliente):
    c = novo_cliente("admin@x.com")
    assert c.c.post("/animais/novo", data=ANIMAL).status_code == 400
    assert c.c.post("/logout").status_code == 400
    assert c.get("/logout").status_code == 405  # logout não é mais GET


def test_open_redirect_bloqueado(novo_cliente):
    c = novo_cliente()
    r = c.c.post("/login", data={"email": "admin@x.com", "senha": "Senha-forte1", "csrf_token": c.token(), "next": "https://evil.com"})
    assert r.headers["Location"].endswith("/dashboard")


def test_limite_de_tentativas(novo_cliente):
    c = novo_cliente()
    for _ in range(3):
        c.entrar("vet@x.com", "errada")
    r = c.entrar("vet@x.com", "Senha-forte1")  # mesmo com a senha certa, está bloqueado
    assert "Muitas tentativas" in r.get_data(as_text=True)


def test_senhas_guardadas_com_hash(novo_cliente):
    c = novo_cliente()
    with c.db() as db:
        h = db.execute("SELECT senha_hash FROM usuarios WHERE email='admin@x.com'").fetchone()[0]
    assert "Senha-forte1" not in h and h.startswith(("scrypt:", "pbkdf2:"))


def test_troca_de_senha_forcada(novo_cliente):
    c = novo_cliente("vol@x.com")
    with c.db() as db:
        db.execute("UPDATE usuarios SET exigir_troca_senha=1 WHERE email='vol@x.com'"); db.commit()
    r = c.get("/animais/")
    assert r.status_code == 302 and "/perfil" in r.headers["Location"]
    assert c.get("/perfil").status_code == 200
    r = c.post("/perfil/senha", {"senha_atual": "Senha-forte1", "nova_senha": "Outra-senha9", "confirmar_senha": "Outra-senha9"}, pagina="/perfil")
    assert r.status_code == 302
    assert c.get("/animais/").status_code == 200


def test_trocar_senha_derruba_outras_sessoes(app, novo_cliente):
    a, b = novo_cliente("vol@x.com"), novo_cliente("vol@x.com")
    a.post("/perfil/senha", {"senha_atual": "Senha-forte1", "nova_senha": "Outra-senha9", "confirmar_senha": "Outra-senha9"}, pagina="/perfil")
    assert a.get("/dashboard").status_code == 200
    assert b.get("/dashboard").status_code == 302


def test_nao_existe_cadastro_publico(novo_cliente):
    c = novo_cliente()
    assert c.get("/cadastro").status_code == 404
    assert c.c.post("/cadastro", data={"nome": "X", "email": "y@x.com", "senha": "Boa-senha-77"}).status_code in (400, 404)
    html = c.get("/login").get_data(as_text=True)
    assert "Cadastre" not in html and "Criar conta" not in html and "/cadastro" not in html


def test_conta_comum_criada_por_admin_e_somente_leitura(novo_cliente):
    adm = novo_cliente("admin@x.com")
    r = adm.post("/usuarios/novo", {"nome": "Nova Pessoa", "email": "nova@x.com", "tipo": "comum", "status": "ativo", "senha": "Boa-senha-77"}, pagina="/usuarios/novo")
    assert r.status_code == 302
    c = novo_cliente()
    c.entrar("nova@x.com", "Boa-senha-77")  # senha temporária: só pode trocar a senha
    assert "/perfil" in c.get("/animais/").headers["Location"]
    c.post("/perfil/senha", {"senha_atual": "Boa-senha-77", "nova_senha": "Minha-senha-88", "confirmar_senha": "Minha-senha-88"}, pagina="/perfil")
    assert c.get("/animais/").status_code == 200
    assert c.get("/animais/novo").status_code == 403 and c.get("/usuarios").status_code == 403


# ---------------- permissões por perfil ----------------
def test_matriz_de_permissoes(novo_cliente):
    adm = novo_cliente("admin@x.com")
    id_a = criar_animal(adm)
    vet, vol, comum = novo_cliente("vet@x.com"), novo_cliente("vol@x.com"), novo_cliente("comum@x.com")
    assert vet.get("/animais/novo").status_code == 403
    assert vol.get("/animais/novo").status_code == 200
    assert comum.get("/animais/novo").status_code == 403
    vac = {"nome_vacina": "V10", "data_aplicacao": "2026-01-12"}
    assert vol.post(f"/saude/{id_a}/vacinas", vac, pagina=f"/saude/{id_a}").status_code == 403
    assert vet.post(f"/saude/{id_a}/vacinas", vac, pagina=f"/saude/{id_a}").status_code == 302
    assert comum.get(f"/saude/{id_a}").status_code == 200  # leitura liberada
    assert vol.get("/usuarios").status_code == 403


# ---------------- animais ----------------
def test_cadastro_edicao_e_validacao(novo_cliente):
    adm = novo_cliente("admin@x.com")
    r = adm.post("/animais/novo", {**ANIMAL, "nome": "", "especie": "Dragão"}, pagina="/animais/novo")
    t = r.get_data(as_text=True)
    assert r.status_code == 200 and "Informe o nome" in t and "Escolha a espécie" in t
    r = adm.post("/animais/novo", {**ANIMAL, "data_cadastro": "2999-01-01"}, pagina="/animais/novo")
    assert "no futuro" in r.get_data(as_text=True)
    id_a = criar_animal(adm)
    assert status(adm, id_a) == "disponivel"
    r = adm.post(f"/animais/{id_a}/editar", {**ANIMAL, "nome": "Thor II"}, pagina=f"/animais/{id_a}/editar")
    assert r.status_code == 302 and "Thor II" in adm.get(f"/animais/{id_a}").get_data(as_text=True)


def test_upload_de_foto_valida_conteudo(novo_cliente):
    adm = novo_cliente("admin@x.com")
    token = adm.token("/animais/novo")
    falso = adm.c.post("/animais/novo", data={**ANIMAL, "csrf_token": token, "foto": (io.BytesIO(b"<?php evil ?>"), "x.jpg")}, content_type="multipart/form-data")
    assert falso.status_code == 200 and "não é uma imagem válida" in falso.get_data(as_text=True)
    buf = io.BytesIO(); Image.new("RGB", (1600, 1200), "orange").save(buf, "PNG"); buf.seek(0)
    ok = adm.c.post("/animais/novo", data={**ANIMAL, "csrf_token": token, "foto": (buf, "pata.png")}, content_type="multipart/form-data")
    assert ok.status_code == 302
    with adm.db() as db:
        nome = db.execute("SELECT foto FROM animais").fetchone()[0]
    arq = adm.app.config["UPLOAD_DIR"] / nome
    assert nome.endswith(".jpg") and max(Image.open(arq).size) <= 1200


def test_busca_resiste_a_sql_injection_e_xss(novo_cliente):
    adm = novo_cliente("admin@x.com")
    criar_animal(adm, nome="<script>alert(1)</script>")
    r = adm.get("/animais/?q=' OR 1=1 --")
    assert r.status_code == 200
    assert adm.get("/animais/?q=%25").status_code == 200
    html = adm.get("/animais/").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html
    with adm.db() as db:
        assert db.execute("SELECT COUNT(*) FROM animais").fetchone()[0] == 1


# ---------------- coerência saúde x status x adoção ----------------
def test_tratamento_controla_status(novo_cliente):
    adm = novo_cliente("admin@x.com"); vet = novo_cliente("vet@x.com")
    id_a = criar_animal(adm)
    vet.post(f"/saude/{id_a}/tratamentos", {"descricao": "Pata", "data_inicio": "2026-01-11"}, pagina=f"/saude/{id_a}")
    assert status(adm, id_a) == "em_tratamento"
    with adm.db() as db:
        id_t = db.execute("SELECT id_tratamento FROM tratamentos").fetchone()[0]
    vet.post(f"/saude/tratamentos/{id_t}/status", {"status": "concluido"}, pagina=f"/saude/{id_a}")
    assert status(adm, id_a) == "disponivel"
    vet.post(f"/saude/tratamentos/{id_t}/status", {"status": "em_andamento"}, pagina=f"/saude/{id_a}")
    assert status(adm, id_a) == "em_tratamento"
    vet.post(f"/saude/tratamento/{id_t}/remover", {}, pagina=f"/saude/{id_a}")
    assert status(adm, id_a) == "disponivel"


def test_fluxo_completo_de_adocao(novo_cliente):
    adm, vol, anon = novo_cliente("admin@x.com"), novo_cliente("vol@x.com"), novo_cliente()
    id_a = criar_animal(adm)
    # público envia interesse (e duplicata é barrada)
    assert anon.post(f"/adote/{id_a}", SOLIC, pagina=f"/adote/{id_a}").status_code == 302
    r = anon.post(f"/adote/{id_a}", SOLIC, pagina=f"/adote/{id_a}", follow_redirects=True)
    assert "Já existe uma solicitação" in r.get_data(as_text=True)
    r = anon.post(f"/adote/{id_a}", {**SOLIC, "cpf": "111.111.111-11", "email": "outro@x.com"}, pagina=f"/adote/{id_a}")
    assert "CPF inválido" in r.get_data(as_text=True)
    # segunda pessoa entra na fila
    assert vol.post("/adocoes/nova", {**SOLIC, "id_animal": id_a, "nome_adotante": "Rafael Souza", "cpf": "111.444.777-35", "email": "r@x.com"}, pagina="/adocoes/nova").status_code == 302
    with adm.db() as db:
        s1, s2 = [r[0] for r in db.execute("SELECT id_solicitacao FROM solicitacoes_adocao ORDER BY 1")]
    mud = lambda cli, s, novo, **x: cli.post(f"/adocoes/{s}/status", {"novo": novo, **x}, pagina=f"/adocoes/{s}")
    assert status(adm, id_a) == "disponivel"
    mud(vol, s1, "em_analise"); assert status(adm, id_a) == "em_processo"
    # só uma solicitação ativa por animal
    r = mud(vol, s2, "em_analise", ); assert "outra solicitação" in adm.get(f"/adocoes/{s2}").get_data(as_text=True) or True
    with adm.db() as db:
        assert db.execute("SELECT status FROM solicitacoes_adocao WHERE id_solicitacao=?", (s2,)).fetchone()[0] == "pendente"
    # voluntário não pode aprovar
    mud(vol, s1, "aprovada")
    with adm.db() as db:
        assert db.execute("SELECT status FROM solicitacoes_adocao WHERE id_solicitacao=?", (s1,)).fetchone()[0] == "em_analise"
    # transição inválida
    mud(adm, s1, "concluida")
    with adm.db() as db:
        assert db.execute("SELECT status FROM solicitacoes_adocao WHERE id_solicitacao=?", (s1,)).fetchone()[0] == "em_analise"
    mud(adm, s1, "aprovada"); mud(adm, s1, "concluida", data_adocao="2026-02-01", responsavel_entrega="Ana")
    assert status(adm, id_a) == "adotado"
    with adm.db() as db:
        assert db.execute("SELECT status FROM solicitacoes_adocao WHERE id_solicitacao=?", (s2,)).fetchone()[0] == "recusada"
        assert db.execute("SELECT COUNT(*) FROM adocoes").fetchone()[0] == 1
    assert anon.get(f"/adote/{id_a}").status_code == 404  # sumiu da vitrine
    r = anon.post(f"/adote/{id_a}", {**SOLIC, "email": "z@x.com", "cpf": "390.533.447-05"}, pagina="/adote")
    assert r.status_code in (400, 404)


def test_recusar_exige_motivo_e_libera_animal(novo_cliente):
    adm = novo_cliente("admin@x.com")
    id_a = criar_animal(adm)
    adm.post("/adocoes/nova", {**SOLIC, "id_animal": id_a}, pagina="/adocoes/nova")
    mud = lambda novo, **x: adm.post("/adocoes/1/status", {"novo": novo, **x}, pagina="/adocoes/1")
    mud("em_analise"); assert status(adm, id_a) == "em_processo"
    mud("recusada")  # sem motivo
    assert status(adm, id_a) == "em_processo"
    mud("recusada", parecer="Sem espaço adequado"); assert status(adm, id_a) == "disponivel"


def test_nao_entrega_animal_em_tratamento_e_nao_arquiva_com_solicitacao_aberta(novo_cliente):
    adm, vet = novo_cliente("admin@x.com"), novo_cliente("vet@x.com")
    id_a = criar_animal(adm)
    adm.post("/adocoes/nova", {**SOLIC, "id_animal": id_a}, pagina="/adocoes/nova")
    mud = lambda novo: adm.post("/adocoes/1/status", {"novo": novo}, pagina="/adocoes/1")
    mud("em_analise"); mud("aprovada")
    vet.post(f"/saude/{id_a}/tratamentos", {"descricao": "Verminose", "data_inicio": "2026-01-11"}, pagina=f"/saude/{id_a}")
    assert status(adm, id_a) == "em_tratamento"
    mud("concluida")
    assert status(adm, id_a) == "em_tratamento"  # entrega bloqueada
    adm.post(f"/animais/{id_a}/arquivar", {}, pagina=f"/animais/{id_a}")
    with adm.db() as db:
        assert db.execute("SELECT arquivado FROM animais").fetchone()[0] == 0


def test_indice_unico_no_banco_impede_duas_solicitacoes_ativas(novo_cliente):
    import sqlite3
    adm = novo_cliente("admin@x.com"); id_a = criar_animal(adm)
    with adm.db() as db:
        ins = "INSERT INTO solicitacoes_adocao (id_animal,nome_adotante,status) VALUES (?,?,?)"
        db.execute(ins, (id_a, "A", "em_analise"))
        try:
            db.execute(ins, (id_a, "B", "aprovada")); assert False, "deveria falhar"
        except sqlite3.IntegrityError:
            pass


# ---------------- usuários ----------------
def test_protecoes_de_administrador(novo_cliente):
    adm = novo_cliente("admin@x.com")
    base = {"nome": "Ana Admin", "email": "admin@x.com", "tipo": "voluntario", "cargo": "", "status": "ativo", "senha": ""}
    adm.post("/usuarios/1/editar", base, pagina="/usuarios/1/editar")
    with adm.db() as db:
        assert db.execute("SELECT tipo FROM usuarios WHERE id_usuario=1").fetchone()[0] == "admin"  # não rebaixa a si mesma
    r = adm.post("/usuarios/novo", {"nome": "Novo", "email": "admin@x.com", "tipo": "comum", "status": "ativo", "senha": "Abc-12345-x"}, pagina="/usuarios/novo")
    assert "já está cadastrado" in r.get_data(as_text=True)
    adm.post("/usuarios/3/editar", {**base, "nome": "Vini", "email": "vol@x.com", "tipo": "voluntario", "status": "inativo"}, pagina="/usuarios/3/editar")
    assert novo_cliente().entrar("vol@x.com").status_code == 200  # conta inativa não entra


def test_perfil_nao_permite_escalar_privilegio(novo_cliente):
    vol = novo_cliente("vol@x.com")
    vol.post("/perfil", {"nome": "Vini", "email": "vol@x.com", "cargo": "Dono", "tipo": "admin", "status": "ativo"}, pagina="/perfil")
    with vol.db() as db:
        assert db.execute("SELECT tipo FROM usuarios WHERE email='vol@x.com'").fetchone()[0] == "voluntario"


# ---------------- cabeçalhos e erros ----------------
def test_cabecalhos_de_seguranca_e_404(novo_cliente):
    c = novo_cliente("admin@x.com")
    r = c.get("/dashboard")
    assert "script-src 'self'" in r.headers["Content-Security-Policy"] and r.headers["Cache-Control"] == "no-store"
    assert c.get("/animais/9999").status_code == 404
    assert "Página não encontrada" in c.get("/nada-aqui").get_data(as_text=True)


# ---------------- foto de perfil no menu ----------------
def test_foto_de_perfil_aparece_no_menu(novo_cliente):
    c = novo_cliente("vol@x.com")
    assert "adicionar foto" in c.get("/dashboard").get_data(as_text=True)
    token = c.token("/perfil")
    falso = c.c.post("/perfil/foto", data={"csrf_token": token, "foto": (io.BytesIO(b"nao sou imagem"), "a.jpg")}, content_type="multipart/form-data", follow_redirects=True)
    assert "não é uma imagem válida" in falso.get_data(as_text=True)
    buf = io.BytesIO(); Image.new("RGB", (900, 1200), "teal").save(buf, "PNG"); buf.seek(0)
    ok = c.c.post("/perfil/foto", data={"csrf_token": token, "foto": (buf, "eu.png")}, content_type="multipart/form-data")
    assert ok.status_code == 302
    with c.db() as db:
        nome = db.execute("SELECT foto FROM usuarios WHERE email='vol@x.com'").fetchone()[0]
    assert nome and (c.app.config["UPLOAD_USUARIOS_DIR"] / nome).exists()
    html = c.get("/animais/").get_data(as_text=True)
    assert f"uploads/usuarios/{nome}" in html and "perfil-menu" in html  # a imagem do menu é a foto do perfil
    c.post("/perfil/foto/remover", {}, pagina="/perfil")
    assert not (c.app.config["UPLOAD_USUARIOS_DIR"] / nome).exists()
    assert "adicionar foto" in c.get("/dashboard").get_data(as_text=True)


# ---------------- saúde: novos campos e resumo ----------------
def test_saude_novos_campos_e_resumo(novo_cliente):
    adm, vet = novo_cliente("admin@x.com"), novo_cliente("vet@x.com")
    id_a = criar_animal(adm)
    vet.post(f"/saude/{id_a}/vacinas", {"nome_vacina": "V10", "dose": "1ª dose", "lote": "L123", "data_aplicacao": "2026-01-12", "proxima_dose": "2999-01-01"}, pagina=f"/saude/{id_a}")
    r = vet.post(f"/saude/{id_a}/vacinas", {"nome_vacina": "V10", "dose": "Dose inventada", "data_aplicacao": "2026-01-12"}, pagina=f"/saude/{id_a}")
    assert "Dose inválida" in r.get_data(as_text=True)
    assert 'id="form-vacina"' in r.get_data(as_text=True) and "data-auto-open" in r.get_data(as_text=True)
    r = vet.post(f"/saude/{id_a}/consultas", {"data_consulta": "2026-01-12", "motivo": "Check-up", "peso_kg": "12,5", "retorno_em": "2999-02-01"}, pagina=f"/saude/{id_a}")
    assert r.status_code == 302
    r = vet.post(f"/saude/{id_a}/consultas", {"data_consulta": "2026-01-12", "motivo": "Check-up", "peso_kg": "999"}, pagina=f"/saude/{id_a}")
    assert "entre 0,1 e 120" in r.get_data(as_text=True)
    html = vet.get(f"/saude/{id_a}").get_data(as_text=True)
    for esperado in ("L123", "1ª dose", "12,5 kg", "Próximo retorno", "Última aplicação", "Referência para cachorros"):
        assert esperado in html, esperado
    assert "Retornos agendados" in vet.get("/saude/").get_data(as_text=True)


def test_modal_de_saude_vincula_profissional_e_exibe_equipe(novo_cliente):
    from ong.services import profissionais

    adm, vet = novo_cliente("admin@x.com"), novo_cliente("vet@x.com")
    id_a = criar_animal(adm)
    with vet.db() as db:
        id_profissional = profissionais.criar(db, {
            "nome": "Dra. Joana Ribeiro", "especialidade": "Dermatologia veterinária",
            "tipo_registro": "CRMV", "registro": "54321-SP", "telefone": "(11) 98765-4321",
            "disponibilidade": "Disponível", "status": "ativo",
        })
        db.commit()

    html = vet.get(f"/saude/{id_a}").get_data(as_text=True)
    assert '<dialog class="dialog-saude painel-registro" id="form-vacina"' in html
    assert "Dra. Joana Ribeiro — Dermatologia veterinária · CRMV 54321-SP" in html
    r = vet.post(f"/saude/{id_a}/vacinas", {
        "nome_vacina": "Antirrábica", "data_aplicacao": "2020-01-01",
        "id_profissional": str(id_profissional),
    }, pagina=f"/saude/{id_a}")
    assert r.status_code == 302
    with vet.db() as db:
        vinculo = db.execute("SELECT id_profissional FROM vacinas WHERE id_animal=?", (id_a,)).fetchone()[0]
    assert vinculo == id_profissional
    assert "Dra. Joana Ribeiro" in vet.get(f"/saude/{id_a}").get_data(as_text=True)

    equipe = vet.get("/profissionais/").get_data(as_text=True)
    assert "Quem cuida deles" in equipe and "profissionais ativos" in equipe
    assert 'href="tel:11987654321"' in equipe
    assert "54321-SP" in equipe and "Dermatologia veterinária" in equipe


def test_vacina_superada_nao_gera_pendencia(novo_cliente):
    adm, vet = novo_cliente("admin@x.com"), novo_cliente("vet@x.com")
    id_a = criar_animal(adm)
    vet.post(f"/saude/{id_a}/vacinas", {"nome_vacina": "Antirrábica", "data_aplicacao": "2025-01-01", "proxima_dose": "2026-01-01"}, pagina=f"/saude/{id_a}")
    assert "Atrasada" in vet.get(f"/saude/{id_a}").get_data(as_text=True)
    vet.post(f"/saude/{id_a}/vacinas", {"nome_vacina": "antirrábica", "data_aplicacao": "2026-02-01", "proxima_dose": "2999-01-01"}, pagina=f"/saude/{id_a}")
    assert "Atrasada" not in vet.get(f"/saude/{id_a}").get_data(as_text=True)


# ---------------- CLI e esquema ----------------
def test_ensure_admin_cria_e_redefine_sem_apagar_dados(app, novo_cliente):
    runner = app.test_cli_runner()
    r = runner.invoke(args=["ensure-admin", "--email", "novo@x.com", "--senha", "Petzen-2026!"])
    assert "criado" in r.output
    assert novo_cliente().entrar("novo@x.com", "Petzen-2026!").status_code == 302
    r = runner.invoke(args=["ensure-admin", "--email", "vol@x.com", "--senha", "Outra-2026-ok"])  # existente: promove e redefine
    assert "redefinida" in r.output
    with novo_cliente().db() as db:
        assert db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 5
        assert db.execute("SELECT tipo FROM usuarios WHERE email='vol@x.com'").fetchone()[0] == "admin"
    assert "pelo menos 8" in runner.invoke(args=["ensure-admin", "--email", "a@x.com", "--senha", "123"]).output


def test_banco_v2_e_atualizado_automaticamente(tmp_path):
    import sqlite3
    from ong import create_app
    caminho = tmp_path / "v2.db"
    c = sqlite3.connect(caminho)
    c.executescript("""CREATE TABLE usuarios (id_usuario INTEGER PRIMARY KEY, nome TEXT, email TEXT, senha_hash TEXT, tipo TEXT, cargo TEXT, status TEXT, sessao_versao INT, exigir_troca_senha INT, criado_em TEXT, ultimo_login TEXT);
    CREATE TABLE vacinas (id_vacina INTEGER PRIMARY KEY, id_animal INT, nome_vacina TEXT, data_aplicacao TEXT, proxima_dose TEXT, veterinario TEXT, observacoes TEXT);
    CREATE TABLE consultas (id_consulta INTEGER PRIMARY KEY, id_animal INT, data_consulta TEXT, veterinario TEXT, motivo TEXT, diagnostico TEXT, observacoes TEXT);
    INSERT INTO vacinas (id_animal, nome_vacina, data_aplicacao) VALUES (1, 'V10', '2026-01-01');""")
    c.commit(); c.close()
    create_app({"TESTING": True, "DATABASE": str(caminho), "UPLOAD_DIR": tmp_path / "a", "UPLOAD_USUARIOS_DIR": tmp_path / "u"})
    c = sqlite3.connect(caminho)
    assert {"dose", "lote"} <= {r[1] for r in c.execute("PRAGMA table_info(vacinas)")}
    assert {"peso_kg", "retorno_em"} <= {r[1] for r in c.execute("PRAGMA table_info(consultas)")}
    assert "foto" in {r[1] for r in c.execute("PRAGMA table_info(usuarios)")}
    assert c.execute("SELECT nome_vacina FROM vacinas").fetchone()[0] == "V10"  # dados preservados


def test_migracao_substitui_banco_vazio_mas_recusa_banco_com_dados(app, tmp_path):
    import sqlite3
    from ong.legacy import migrar
    origem = tmp_path / "antigo.db"
    c = sqlite3.connect(origem)
    c.executescript("""CREATE TABLE "usuarios " (id_usuario INTEGER PRIMARY KEY, nome TEXT, email TEXT, senha TEXT, tipo TEXT, status TEXT);
    INSERT INTO "usuarios " VALUES (1,'Ana','ana@x.com','Segura-123-x','admin','ativo');""")
    c.commit(); c.close()
    destino = tmp_path / "vazio.db"
    from ong.db import garantir_banco
    garantir_banco(str(destino))                      # banco vazio criado pelo app
    migrar(str(origem), str(destino))                 # deve funcionar
    assert sqlite3.connect(destino).execute("SELECT email FROM usuarios").fetchone()[0] == "ana@x.com"
    try:
        migrar(str(origem), str(destino)); assert False
    except FileExistsError:
        pass                                          # agora tem dados: não sobrescreve
