/* PetZEN — melhorias progressivas. Tudo funciona sem JS; isto só deixa mais agradável. */
(function () {
  "use strict";
  const $ = (sel, ctx = document) => ctx.querySelector(sel);
  const $$ = (sel, ctx = document) => Array.from(ctx.querySelectorAll(sel));

  /* Menu lateral (mobile) */
  const body = document.body;
  const fecharMenu = () => body.classList.remove("menu-aberto");
  $$("[data-menu-toggle]").forEach((b) =>
    b.addEventListener("click", () => {
      const aberto = body.classList.toggle("menu-aberto");
      b.setAttribute("aria-expanded", String(aberto));
    })
  );
  document.addEventListener("click", (e) => {
    if (body.classList.contains("menu-aberto") && !e.target.closest(".sidebar") && !e.target.closest("[data-menu-toggle]")) fecharMenu();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") fecharMenu(); });

  /* Toasts: fechar e sumir sozinhos (erros ficam até serem fechados) */
  $$(".toast").forEach((t) => {
    $("button", t)?.addEventListener("click", () => t.remove());
    if (!t.classList.contains("toast--error") && !t.classList.contains("toast--warning")) setTimeout(() => t.remove(), 7000);
  });

  /* Confirmação de ações importantes: <form data-confirm="Mensagem"> */
  const dlg = $("#dlgConfirma");
  if (dlg && typeof dlg.showModal === "function") {
    let formPendente = null;
    document.addEventListener("submit", (e) => {
      const f = e.target;
      if (!f.matches || !f.matches("form[data-confirm]") || f.dataset.confirmado) return;
      e.preventDefault();
      formPendente = f;
      $("#dlgTitulo").textContent = f.dataset.confirmTitulo || "Confirmar ação";
      $("#dlgTexto").textContent = f.dataset.confirm;
      const ok = $("#dlgOk");
      ok.textContent = f.dataset.confirmOk || "Confirmar";
      ok.className = "btn " + (f.dataset.confirmPerigo === "1" ? "btn--perigo" : "");
      dlg.showModal();
    }, true);
    $("#dlgOk").addEventListener("click", () => {
      if (formPendente) { formPendente.dataset.confirmado = "1"; dlg.close(); formPendente.requestSubmit(); }
    });
    $("#dlgCancela").addEventListener("click", () => { formPendente = null; dlg.close(); });
  }

  /* Evita envio duplicado */
  document.addEventListener("submit", (e) => {
    const f = e.target;
    if (e.defaultPrevented || !f.matches || !f.matches("form[method=post], form[method=POST]")) return;
    setTimeout(() => $$("button[type=submit]:not([data-sem-bloqueio])", f).forEach((b) => {
      b.setAttribute("aria-busy", "true"); b.disabled = true;
    }), 0);
  });

  /* Filtros que aplicam ao mudar */
  $$("select[data-auto-submit]").forEach((s) => s.addEventListener("change", () => s.form.submit()));

  /* Mostrar/ocultar senha */
  $$("[data-toggle-senha]").forEach((b) =>
    b.addEventListener("click", () => {
      const campo = b.parentElement.querySelector("input");
      const mostrar = campo.type === "password";
      campo.type = mostrar ? "text" : "password";
      b.setAttribute("aria-label", mostrar ? "Ocultar senha" : "Mostrar senha");
      b.setAttribute("aria-pressed", String(mostrar));
    })
  );

  /* Máscaras leves (o servidor valida de verdade) */
  const mascaras = {
    cpf: (v) => v.replace(/\D/g, "").slice(0, 11).replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d)/, "$1.$2").replace(/(\d{3})(\d{1,2})$/, "$1-$2"),
    tel: (v) => {
      const d = v.replace(/\D/g, "").slice(0, 11);
      return d.length > 10 ? d.replace(/(\d{2})(\d{5})(\d{4})/, "($1) $2-$3") : d.replace(/(\d{2})(\d{4})(\d{0,4})/, "($1) $2-$3").replace(/-$/, "");
    },
  };
  $$("input[data-mask]").forEach((i) => {
    const m = mascaras[i.dataset.mask];
    if (!m) return;
    i.value = m(i.value);
    i.addEventListener("input", () => { i.value = m(i.value); });
  });

  /* Atalhos da ficha de saúde: abrir diálogos e levar o foco ao primeiro campo */
  $$('[data-abrir-saude]').forEach((botao) => {
    botao.addEventListener("click", () => {
      const painel = document.getElementById(botao.dataset.abrirSaude);
      if (!painel || !painel.matches("dialog")) return;
      if (typeof painel.showModal === "function") painel.showModal();
      else painel.setAttribute("open", "");
      $("input:not([type=hidden]), select, textarea", painel)?.focus({ preventScroll: true });
    });
  });
  $$("dialog.dialog-saude").forEach((painel) => {
    $("[data-fechar-saude]", painel)?.addEventListener("click", () => painel.close());
    painel.addEventListener("click", (e) => { if (e.target === painel) painel.close(); });
    if (painel.hasAttribute("data-auto-open")) {
      if (typeof painel.showModal === "function") painel.showModal();
      else painel.setAttribute("open", "");
      $("[aria-invalid=true]", painel)?.focus({ preventScroll: true });
    }
  });

  /* Pré-visualização da foto no formulário de animal */
  const arq = $("input[type=file][data-preview]");
  if (arq) {
    const alvo = $(arq.dataset.preview);
    arq.addEventListener("change", () => {
      const f = arq.files[0];
      const msg = $("#fotoMsg");
      if (!f) return;
      if (!/^image\/(jpeg|png|webp)$/.test(f.type) || f.size > 5 * 1024 * 1024) {
        arq.value = "";
        if (msg) msg.textContent = "Use uma imagem JPG, PNG ou WebP de até 5 MB.";
        return;
      }
      if (msg) msg.textContent = f.name;
      let img = $("img", alvo);
      if (!img) { img = document.createElement("img"); img.alt = "Pré-visualização da foto"; alvo.appendChild(img); }
      img.src = URL.createObjectURL(f);
      alvo.classList.remove("arco--sem-foto");
      $$(".i, .iniciais", alvo).forEach((n) => n.remove());
    });
  }

  /* Carrossel de animais da home */
  $$("[data-carrossel]").forEach((bloco) => {
    const trilho = $("[data-carrossel-trilho]", bloco);
    const ant = $("[data-carrossel-ant]", bloco), prox = $("[data-carrossel-prox]", bloco);
    if (!trilho) return;
    const passo = () => (trilho.querySelector("li")?.getBoundingClientRect().width || 300) + 22;
    const atualizar = () => {
      if (ant) ant.disabled = trilho.scrollLeft < 8;
      if (prox) prox.disabled = trilho.scrollLeft + trilho.clientWidth >= trilho.scrollWidth - 8;
    };
    ant?.addEventListener("click", () => trilho.scrollBy({ left: -passo(), behavior: "smooth" }));
    prox?.addEventListener("click", () => trilho.scrollBy({ left: passo(), behavior: "smooth" }));
    trilho.addEventListener("scroll", atualizar, { passive: true });
    trilho.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") { e.preventDefault(); trilho.scrollBy({ left: passo(), behavior: "smooth" }); }
      if (e.key === "ArrowLeft") { e.preventDefault(); trilho.scrollBy({ left: -passo(), behavior: "smooth" }); }
    });
    window.addEventListener("resize", atualizar);
    atualizar();
  });

  /* Números que sobem até o valor final */
  const reduzir = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  $$("[data-contar]").forEach((el) => {
    const alvo = parseInt(el.dataset.contar, 10);
    if (reduzir || !alvo || alvo < 2) return;
    const dur = 900, ini = performance.now();
    el.textContent = "0";
    const passo = (t) => {
      const p = Math.min(1, (t - ini) / dur);
      el.textContent = String(Math.round(alvo * (1 - Math.pow(1 - p, 3))));
      if (p < 1) requestAnimationFrame(passo);
    };
    requestAnimationFrame(passo);
  });

  /* Revelar seções ao rolar (sem JS ou sem IntersectionObserver, tudo continua visível) */
  if (!reduzir && "IntersectionObserver" in window) {
    const alvos = $$(".pz-especie, .pz-titulo, .pz-cuidado__arte, .pz-cuidado__texto, .pz-lista-cuidado li, .pz-passos li, .pz-chamada__caixa, .pz-grade > li, .pz-vitrine-topo, .pz-abas");
    const io = new IntersectionObserver((itens) => itens.forEach((i) => {
      if (i.isIntersecting) { i.target.classList.add("pz-in"); io.unobserve(i.target); }
    }), { threshold: 0.12 });
    alvos.forEach((el, n) => {
      if (el.getBoundingClientRect().top < window.innerHeight * 0.92) return;  // já visível: não esconde
      el.style.setProperty("--atraso", ((n % 4) * 0.07) + "s");
      el.classList.add("pz-pre");
      io.observe(el);
    });
  }
})();
