import streamlit as st
import requests
from itertools import combinations
import math
import time
import re
import os
import sqlite3
import random
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ==============================================================================
# CONFIGURAÇÃO DE PÁGINA (STREAMLIT)
# ==============================================================================
st.set_page_config(
    page_title="MEGA-SENA 60 - Painel Blindado",
    page_icon="🎱",
    layout="wide"
)

st.markdown("""
<style>
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stHeader"], [data-testid="stToolbar"] {
        background-color: #ffffff !important;
        color: #000000 !important;
    }

    html, body, [class*="css"], .stMarkdown, p, span, label, div, input, textarea, select {
        color: #000000 !important;
        font-size: 1.25rem !important;
        font-weight: 900 !important;
        font-family: Arial, Helvetica, sans-serif !important;
        line-height: 1.45 !important;
    }

    h1 { font-size: 2.5rem !important; color: #000000 !important; font-weight: 900 !important; }
    h2 { font-size: 2.0rem !important; color: #000000 !important; font-weight: 900 !important; }
    h3 { font-size: 1.65rem !important; color: #000000 !important; font-weight: 900 !important; }
    h4 { font-size: 1.35rem !important; color: #000000 !important; font-weight: 900 !important; }

    [data-testid="stVerticalBlock"] > div[style*="border"] {
        background-color: #ffffff !important;
        border: 4px solid #000000 !important;
        border-radius: 12px !important;
    }

    .stButton > button {
        color: #000000 !important;
        font-size: 1.25rem !important;
        font-weight: 900 !important;
        border: 3px solid #000000 !important;
        background-color: #ffffff !important;
        border-radius: 8px !important;
        padding: 6px 10px !important;
    }
    .stButton > button[kind="primary"] {
        background-color: #16a34a !important;
        color: #ffffff !important;
        border: 3px solid #000000 !important;
    }

    .sorteio-reconhecido-box {
        font-size: 2.0rem !important;
        font-weight: 900 !important;
        color: #000000 !important;
        background-color: #dcfce7 !important;
        padding: 16px;
        border: 4px solid #000000;
        border-radius: 10px;
        text-align: center;
        margin: 15px 0;
        font-family: monospace !important;
    }

    .raiox-box {
        font-size: 1.2rem !important;
        font-weight: 900 !important;
        color: #000000 !important;
        background-color: #f4f4f5 !important;
        padding: 14px;
        border: 3px solid #000000;
        border-radius: 10px;
        margin: 10px 0;
        font-family: monospace !important;
    }

    .alerta-soma-box {
        font-size: 1.2rem !important;
        font-weight: 900 !important;
        color: #000000 !important;
        background-color: #fee2e2 !important;
        padding: 12px;
        border: 3px solid #dc2626;
        border-radius: 8px;
        margin: 8px 0;
    }

    .placar-caixa-box {
        background-color: #dcfce7 !important;
        border: 4px solid #000000 !important;
        border-radius: 10px;
        padding: 14px;
        text-align: center;
        margin: 5px 0;
    }
    .placar-titulo {
        font-size: 1.25rem !important;
        font-weight: 900 !important;
        color: #000000 !important;
        margin-bottom: 5px;
        text-transform: uppercase;
    }
    .placar-valor {
        font-size: 3.0rem !important;
        font-weight: 900 !important;
        color: #000000 !important;
        font-family: monospace !important;
    }

    .progresso-gigante {
        font-size: 1.5rem !important;
        font-weight: 900 !important;
        color: #000000 !important;
        background-color: #dcfce7 !important;
        padding: 14px;
        border: 4px solid #000000;
        border-radius: 10px;
        text-align: center;
        margin: 10px 0;
    }
</style>
""", unsafe_allow_html=True)

# ==============================================================================
# BANCO DE DADOS SQLITE & PERSISTÊNCIA
# ==============================================================================
NOME_BANCO = "megasena_blindado.db"
ARQUIVO_NOTAS_LOCAL = "notas_megasena.txt"


def get_conn():
    conn = sqlite3.connect(NOME_BANCO, timeout=20.0, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def inicializar_banco():
    with get_conn() as conn:
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS sorteios (
                concurso INTEGER PRIMARY KEY,
                dezenas TEXT NOT NULL,
                data_sorteio TEXT
            )
        """)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS jogos_aprovados (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lote_tag TEXT NOT NULL,
                jogo TEXT NOT NULL,
                criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_mega_jogos_lote ON jogos_aprovados(lote_tag);")
        conn.commit()


def salvar_sorteio_db(concurso, dezenas, data_sorteio=None):
    dezenas_str = " ".join([f"{int(n):02d}" for n in sorted(dezenas)])
    with get_conn() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO sorteios (concurso, dezenas, data_sorteio) VALUES (?, ?, ?)",
            (int(concurso), dezenas_str, data_sorteio)
        )
        conn.commit()


def carregar_historico_db():
    with get_conn() as conn:
        rows = conn.execute("SELECT concurso, dezenas FROM sorteios ORDER BY concurso ASC").fetchall()
    historico = []
    for row in rows:
        nums = [int(x) for x in row[1].split()]
        if len(nums) == 6:
            historico.append(nums)
    return historico


def salvar_jogos_aprovados_db(lista_jogos, lote_tag="Padrao"):
    if not lista_jogos:
        return
    tag_limpa = (lote_tag or "Padrao").strip()
    registros = [
        (tag_limpa, " ".join([f"{int(n):02d}" for n in sorted(jogo)]))
        for jogo in lista_jogos
    ]
    with get_conn() as conn:
        conn.executemany(
            "INSERT INTO jogos_aprovados (lote_tag, jogo) VALUES (?, ?)",
            registros
        )
        conn.commit()


def carregar_lotes_salvos_db():
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT lote_tag, COUNT(*) AS qtd, MIN(criado_em) AS primeira_data, MAX(id) AS ultimo_id
            FROM jogos_aprovados
            GROUP BY lote_tag
            ORDER BY ultimo_id DESC
        """).fetchall()
    return [(r[0], r[1], r[2]) for r in rows]


def carregar_jogos_por_lote_db(lote_tag):
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT jogo FROM jogos_aprovados WHERE lote_tag = ? ORDER BY id ASC",
            (lote_tag,)
        ).fetchall()
    return [[int(x) for x in row[0].split()] for row in rows if len(row[0].split()) == 6]


def deletar_lote_db(lote_tag):
    with get_conn() as conn:
        conn.execute("DELETE FROM jogos_aprovados WHERE lote_tag = ?", (lote_tag,))
        conn.commit()


def carregar_notas_salvas():
    if os.path.exists(ARQUIVO_NOTAS_LOCAL):
        try:
            with open(ARQUIVO_NOTAS_LOCAL, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            pass
    return "Bloco de Notas da Mega-Sena (01 a 60)\nRegistre pools, dezenas fixas, excluídas ou observações..."


def salvar_notas_automaticamente(conteudo):
    try:
        with open(ARQUIVO_NOTAS_LOCAL, "w", encoding="utf-8") as f:
            f.write(conteudo)
        return True
    except Exception:
        return False


# ==============================================================================
# CONSTANTES E MOTOR MATEMÁTICO (GRADE 6x10 + QUADRANTES + FIXAS/EXCLUÍDAS + BITMASK)
# ==============================================================================
PRIMOS_60 = {2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53, 59}
MOLDURA_6X10 = (
    set(range(1, 11))
    | set(range(51, 61))
    | {r * 10 + 1 for r in range(6)}
    | {r * 10 + 10 for r in range(6)}
)
AMOSTRA_BASE_PADRAO = [4, 11, 17, 23, 28, 34, 39, 44, 51, 56]
EXEMPLO_SORTEIO_60 = [4, 17, 23, 34, 44, 56]

HEADERS_CAIXA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*"
}

PAR_LOOKUP = [False] + [(n % 2 == 0) for n in range(1, 61)]
PRIMO_LOOKUP = [False] + [(n in PRIMOS_60) for n in range(1, 61)]
MOLDURA_LOOKUP = [False] + [(n in MOLDURA_6X10) for n in range(1, 61)]

# Grade 6 linhas (0..5) x 10 colunas (0..9)
ROW_LOOKUP = [0] + [(n - 1) // 10 for n in range(1, 61)]
COL_LOOKUP = [0] + [(n - 1) % 10 for n in range(1, 61)]


def _quadrante_6x10(n):
    r = (n - 1) // 10
    c = (n - 1) % 10
    if r < 3:
        return 0 if c < 5 else 1
    return 2 if c < 5 else 3


QUAD_LOOKUP = [0] + [_quadrante_6x10(n) for n in range(1, 61)]

BIT_DEZENAS = [0] + [1 << n for n in range(1, 61)]
MASK_PARES = sum(BIT_DEZENAS[n] for n in range(1, 61) if n % 2 == 0)
MASK_PRIMOS = sum(BIT_DEZENAS[n] for n in PRIMOS_60)
MASK_MOLDURA = sum(BIT_DEZENAS[n] for n in MOLDURA_6X10)

MASKS_LINHAS = [sum(BIT_DEZENAS[n] for n in range(1, 61) if ROW_LOOKUP[n] == i) for i in range(6)]
MASKS_COLUNAS = [sum(BIT_DEZENAS[n] for n in range(1, 61) if COL_LOOKUP[n] == j) for j in range(10)]
MASKS_QUADRANTES = [sum(BIT_DEZENAS[n] for n in range(1, 61) if QUAD_LOOKUP[n] == q) for q in range(4)]

OPCOES_QTD_6 = {
    "Livre (0 a 6)": (0, 6),
    "0 (Nenhuma)": (0, 0),
    "Exatamente 1": (1, 1),
    "Exatamente 2": (2, 2),
    "Exatamente 3": (3, 3),
    "Exatamente 4": (4, 4),
    "0 a 1": (0, 1),
    "0 a 2": (0, 2),
    "0 a 3": (0, 3),
    "1 a 2": (1, 2),
    "1 a 3": (1, 3),
    "2 a 3": (2, 3),
    "2 a 4": (2, 4),
}
FAIXA_PARA_NOME_6 = {v: k for k, v in OPCOES_QTD_6.items()}


def normalizar_faixa(val):
    if isinstance(val, (list, tuple)) and len(val) == 2:
        lo, hi = int(val[0]), int(val[1])
        return (min(lo, hi), max(lo, hi))
    return (0, 6)


def extrair_dezenas_validas(texto, limite_max=60):
    nums = [int(x) for x in re.findall(r"\b\d+\b", texto or "")]
    return sorted(list(set([n for n in nums if 1 <= n <= 60])))[:limite_max]


def contar_consecutivas_ordenadas(dezenas_ordenadas):
    return sum(
        1
        for i in range(len(dezenas_ordenadas) - 1)
        if (dezenas_ordenadas[i + 1] - dezenas_ordenadas[i]) == 1
    )


def analisar_dna_amostra(dezenas):
    dezenas_limpas = sorted(list(set([int(x) for x in dezenas if 1 <= int(x) <= 60])))
    l_cnt = [0] * 6
    c_cnt = [0] * 10
    q_cnt = [0] * 4
    for n in dezenas_limpas:
        l_cnt[ROW_LOOKUP[n]] += 1
        c_cnt[COL_LOOKUP[n]] += 1
        q_cnt[QUAD_LOOKUP[n]] += 1

    return {
        "qtd": len(dezenas_limpas),
        "dezenas": dezenas_limpas,
        "linhas": l_cnt,
        "colunas": c_cnt,
        "quadrantes": q_cnt,
        "primos": sum(1 for n in dezenas_limpas if PRIMO_LOOKUP[n]),
        "pares": sum(1 for n in dezenas_limpas if PAR_LOOKUP[n]),
        "impares": sum(1 for n in dezenas_limpas if not PAR_LOOKUP[n]),
        "moldura": sum(1 for n in dezenas_limpas if MOLDURA_LOOKUP[n]),
        "miolo": sum(1 for n in dezenas_limpas if not MOLDURA_LOOKUP[n]),
        "consecutivas": contar_consecutivas_ordenadas(dezenas_limpas),
        "soma": sum(dezenas_limpas),
    }


def _faixa_subconjunto_pool_6(qtd_no_grupo, total_pool, max_teto=6, folga=1):
    if total_pool <= 6:
        lo = max(0, qtd_no_grupo - folga)
        hi = min(max_teto, qtd_no_grupo + folga)
        return (lo, hi)

    fora_do_grupo = total_pool - qtd_no_grupo
    min_garantido = max(0, 6 - fora_do_grupo)
    max_garantido = min(max_teto, qtd_no_grupo, 6)

    lo = max(0, min_garantido - folga)
    hi = min(max_teto, max_garantido + folga)
    return (lo, hi)


def extrair_filtros_de_jogo(dezenas, folga=1):
    dna = analisar_dna_amostra(dezenas)
    dezenas_limpas = dna["dezenas"]
    if len(dezenas_limpas) < 6:
        dezenas_limpas = list(AMOSTRA_BASE_PADRAO)
        dna = analisar_dna_amostra(dezenas_limpas)

    n_pool = len(dezenas_limpas)
    if n_pool <= 6:
        soma_min = max(21, dna["soma"] - (folga * 25))
        soma_max = min(351, dna["soma"] + (folga * 25))
    else:
        soma_min = max(21, sum(dezenas_limpas[:6]) - (folga * 25))
        soma_max = min(351, sum(dezenas_limpas[-6:]) + (folga * 25))

    p_lo, p_hi = _faixa_subconjunto_pool_6(dna["primos"], n_pool, max_teto=6, folga=folga)
    par_lo, par_hi = _faixa_subconjunto_pool_6(dna["pares"], n_pool, max_teto=6, folga=folga)
    m_lo, m_hi = _faixa_subconjunto_pool_6(dna["moldura"], n_pool, max_teto=6, folga=folga)

    return {
        "linhas": [_faixa_subconjunto_pool_6(q, n_pool, max_teto=6, folga=folga) for q in dna["linhas"]],
        "colunas": [_faixa_subconjunto_pool_6(q, n_pool, max_teto=6, folga=folga) for q in dna["colunas"]],
        "quadrantes": [_faixa_subconjunto_pool_6(q, n_pool, max_teto=6, folga=folga) for q in dna["quadrantes"]],
        "primos": list(range(p_lo, p_hi + 1)),
        "pares": list(range(par_lo, par_hi + 1)),
        "moldura": list(range(m_lo, m_hi + 1)),
        "repetidas": [0, 1, 2],
        "consecutivas": [0, 1, 2],
        "soma": [soma_min, soma_max],
    }


def sincronizar_widgets_com_cfg(cfg):
    for r in range(6):
        faixa = normalizar_faixa(cfg["linhas"][r])
        st.session_state[f"ms_linha_{r}"] = FAIXA_PARA_NOME_6.get(faixa, "Livre (0 a 6)")
    for c in range(10):
        faixa = normalizar_faixa(cfg["colunas"][c])
        st.session_state[f"ms_coluna_{c}"] = FAIXA_PARA_NOME_6.get(faixa, "Livre (0 a 6)")
    for q in range(4):
        faixa_q = normalizar_faixa(cfg.get("quadrantes", [(0, 6)] * 4)[q])
        st.session_state[f"ms_quad_{q}"] = FAIXA_PARA_NOME_6.get(faixa_q, "Livre (0 a 6)")

    st.session_state["ms_primos"] = [int(x) for x in cfg["primos"] if 0 <= int(x) <= 6]
    st.session_state["ms_pares"] = [int(x) for x in cfg["pares"] if 0 <= int(x) <= 6]
    st.session_state["ms_moldura"] = [int(x) for x in cfg["moldura"] if 0 <= int(x) <= 6]
    st.session_state["ms_repetidas"] = [int(x) for x in cfg.get("repetidas", [0, 1, 2]) if 0 <= int(x) <= 6]
    st.session_state["ms_consecutivas"] = [int(x) for x in cfg.get("consecutivas", [0, 1, 2]) if 0 <= int(x) <= 5]
    s_lo = max(21, min(351, int(cfg["soma"][0])))
    s_hi = max(s_lo, min(351, int(cfg["soma"][1])))
    st.session_state["ms_soma"] = (s_lo, s_hi)


def executar_varredura_pool(
    pool_dezenas,
    cfg,
    bar_progresso,
    ticker_metricas,
    limite_aprovados=60000,
    dezenas_fixas=None,
    dezenas_excluidas=None,
    ultimo_sorteio=None,
):
    excluidas_set = set([int(x) for x in (dezenas_excluidas or []) if 1 <= int(x) <= 60])
    candidatas = sorted(list(set([int(x) for x in pool_dezenas if 1 <= int(x) <= 60 and int(x) not in excluidas_set])))
    if len(candidatas) < 6:
        return [], False

    fixas_set = set([int(x) for x in (dezenas_fixas or []) if 1 <= int(x) <= 60])
    if fixas_set & excluidas_set:
        return [], False
    if len(fixas_set) > 6 or not fixas_set.issubset(set(candidatas)):
        return [], False

    mask_fixas = sum(BIT_DEZENAS[n] for n in fixas_set)
    ult_validas = [int(x) for x in (ultimo_sorteio or []) if 1 <= int(x) <= 60]
    mask_ultimo = sum(BIT_DEZENAS[n] for n in set(ult_validas))

    total_comb = math.comb(len(candidatas), 6)
    aprovados = []
    testadas = 0
    atingiu_limite = False
    ultimo_update = 0.0

    min_soma, max_soma = int(cfg["soma"][0]), int(cfg["soma"][1])
    set_pares = set(int(x) for x in cfg["pares"]) if cfg.get("pares") else set(range(7))
    set_primos = set(int(x) for x in cfg["primos"]) if cfg.get("primos") else set(range(7))
    set_moldura = set(int(x) for x in cfg["moldura"]) if cfg.get("moldura") else set(range(7))
    set_repetidas = set(int(x) for x in cfg["repetidas"]) if cfg.get("repetidas") else set(range(7))
    set_consecutivas = set(int(x) for x in cfg["consecutivas"]) if cfg.get("consecutivas") else set(range(6))

    lim_l = [normalizar_faixa(x) for x in cfg["linhas"]]
    lim_c = [normalizar_faixa(x) for x in cfg["colunas"]]
    lim_q = [normalizar_faixa(x) for x in cfg.get("quadrantes", [(0, 6)] * 4)]

    itens_pool = [(n, BIT_DEZENAS[n]) for n in candidatas]

    for comb in combinations(itens_pool, 6):
        testadas += 1
        soma_j = comb[0][0] + comb[1][0] + comb[2][0] + comb[3][0] + comb[4][0] + comb[5][0]

        if min_soma <= soma_j <= max_soma:
            mask = comb[0][1] | comb[1][1] | comb[2][1] | comb[3][1] | comb[4][1] | comb[5][1]
            if (
                (mask & mask_fixas) == mask_fixas
                and (mask & mask_ultimo).bit_count() in set_repetidas
                and (
                    ((comb[1][0] - comb[0][0]) == 1)
                    + ((comb[2][0] - comb[1][0]) == 1)
                    + ((comb[3][0] - comb[2][0]) == 1)
                    + ((comb[4][0] - comb[3][0]) == 1)
                    + ((comb[5][0] - comb[4][0]) == 1)
                ) in set_consecutivas
                and (mask & MASK_PARES).bit_count() in set_pares
                and (mask & MASK_PRIMOS).bit_count() in set_primos
                and (mask & MASK_MOLDURA).bit_count() in set_moldura
                and lim_l[0][0] <= (mask & MASKS_LINHAS[0]).bit_count() <= lim_l[0][1]
                and lim_l[1][0] <= (mask & MASKS_LINHAS[1]).bit_count() <= lim_l[1][1]
                and lim_l[2][0] <= (mask & MASKS_LINHAS[2]).bit_count() <= lim_l[2][1]
                and lim_l[3][0] <= (mask & MASKS_LINHAS[3]).bit_count() <= lim_l[3][1]
                and lim_l[4][0] <= (mask & MASKS_LINHAS[4]).bit_count() <= lim_l[4][1]
                and lim_l[5][0] <= (mask & MASKS_LINHAS[5]).bit_count() <= lim_l[5][1]
                and lim_c[0][0] <= (mask & MASKS_COLUNAS[0]).bit_count() <= lim_c[0][1]
                and lim_c[1][0] <= (mask & MASKS_COLUNAS[1]).bit_count() <= lim_c[1][1]
                and lim_c[2][0] <= (mask & MASKS_COLUNAS[2]).bit_count() <= lim_c[2][1]
                and lim_c[3][0] <= (mask & MASKS_COLUNAS[3]).bit_count() <= lim_c[3][1]
                and lim_c[4][0] <= (mask & MASKS_COLUNAS[4]).bit_count() <= lim_c[4][1]
                and lim_c[5][0] <= (mask & MASKS_COLUNAS[5]).bit_count() <= lim_c[5][1]
                and lim_c[6][0] <= (mask & MASKS_COLUNAS[6]).bit_count() <= lim_c[6][1]
                and lim_c[7][0] <= (mask & MASKS_COLUNAS[7]).bit_count() <= lim_c[7][1]
                and lim_c[8][0] <= (mask & MASKS_COLUNAS[8]).bit_count() <= lim_c[8][1]
                and lim_c[9][0] <= (mask & MASKS_COLUNAS[9]).bit_count() <= lim_c[9][1]
                and lim_q[0][0] <= (mask & MASKS_QUADRANTES[0]).bit_count() <= lim_q[0][1]
                and lim_q[1][0] <= (mask & MASKS_QUADRANTES[1]).bit_count() <= lim_q[1][1]
                and lim_q[2][0] <= (mask & MASKS_QUADRANTES[2]).bit_count() <= lim_q[2][1]
                and lim_q[3][0] <= (mask & MASKS_QUADRANTES[3]).bit_count() <= lim_q[3][1]
            ):
                aprovados.append([x[0] for x in comb])
                if len(aprovados) >= limite_aprovados:
                    atingiu_limite = True
                    break

        if (testadas & 8191) == 0:
            agora = time.time()
            if agora - ultimo_update >= 0.35:
                ultimo_update = agora
                prog = min(1.0, testadas / total_comb)
                bar_progresso.progress(prog)
                ticker_metricas.markdown(
                    f"<div class='progresso-gigante'>PROCESSANDO: {testadas:,} / {total_comb:,} ({prog*100:.1f}%) | APROVADAS: {len(aprovados):,}</div>",
                    unsafe_allow_html=True
                )

    bar_progresso.progress(1.0)
    ticker_metricas.markdown(
        f"<div class='progresso-gigante'>CONCLUÍDO: {testadas:,} / {total_comb:,} | APROVADAS: {len(aprovados):,}</div>",
        unsafe_allow_html=True
    )
    return aprovados, atingiu_limite


def conferir_apostas_mega(lista_jogos, dezenas_sorteadas):
    sorteio_set = set([int(x) for x in dezenas_sorteadas])
    placar = {6: [], 5: [], 4: [], 3: [], 2: []}
    for idx, jogo in enumerate(lista_jogos):
        qtd = len(set(int(x) for x in jogo) & sorteio_set)
        if qtd in placar:
            placar[qtd].append(idx + 1)
    return placar


def gerar_relatorio_conferencia_txt(lista_jogos, dezenas_sorteadas, placar):
    sorteio_set = set(int(x) for x in dezenas_sorteadas)
    sorteio_fmt = " ".join(f"{n:02d}" for n in sorted(sorteio_set))
    nomes_p = {6: "SENA (6)", 5: "QUINA (5)", 4: "QUADRA (4)", 3: "TERNO (3)", 2: "DUQUE (2)"}

    linhas = [
        "=" * 70,
        "RELATÓRIO DE CONFERÊNCIA — MEGA-SENA 60",
        "=" * 70,
        f"Data/Hora: {time.strftime('%d/%m/%Y %H:%M:%S')}",
        f"Sorteio Conferido: {sorteio_fmt}",
        f"Total de Apostas Conferidas: {len(lista_jogos):,}",
        "-" * 70,
        "PLACAR:",
    ]
    for pts in [6, 5, 4, 3, 2]:
        linhas.append(f"  - {nomes_p[pts]}: {len(placar.get(pts, [])):,} jogo(s)")

    linhas.append("-" * 70)
    linhas.append("JOGOS PREMIADOS (2 A 6 ACERTOS):")

    teve_premiado = False
    for pts in [6, 5, 4, 3, 2]:
        indices = placar.get(pts, [])
        if indices:
            teve_premiado = True
            linhas.append(f"\n[{nomes_p[pts]} — {len(indices)} jogo(s)]")
            for idx_jogo in indices:
                jogo = sorted(int(n) for n in lista_jogos[idx_jogo - 1])
                acertos = sorted(set(jogo) & sorteio_set)
                jogo_fmt = " ".join(f"{n:02d}" for n in jogo)
                acertos_fmt = " ".join(f"{n:02d}" for n in acertos)
                linhas.append(f"  Jogo #{idx_jogo:04d} | [{jogo_fmt}] | Acertos ({pts}): {acertos_fmt}")

    if not teve_premiado:
        linhas.append("  Nenhum jogo com 2 ou mais acertos neste sorteio.")

    linhas.append("=" * 70)
    return "\n".join(linhas)


def render_volante_6x10_azul(dezenas_jogo, dezenas_sorteadas=None, titulo="VOLANTE 6x10"):
    jogo_set = set([int(x) for x in dezenas_jogo])
    sorteio_set = set([int(x) for x in dezenas_sorteadas]) if dezenas_sorteadas else set()
    st.markdown(
        f"<div style='font-weight:900; font-size:16px; margin-bottom:8px; text-transform:uppercase; text-align:center;'>🎱 {titulo}</div>",
        unsafe_allow_html=True
    )
    for r in range(6):
        cols = st.columns(10)
        for c in range(10):
            n = r * 10 + c + 1
            acertou = (n in jogo_set) and (n in sorteio_set)
            presente = n in jogo_set
            if acertou:
                bg, color, txt = "#facc15", "#000000", f"{n:02d}★"
            elif presente:
                bg, color, txt = "#16a34a", "#ffffff", f"{n:02d}"
            else:
                bg, color, txt = "#f4f4f5", "#52525b", f"{n:02d}"
            with cols[c]:
                st.markdown(
                    f"""
                    <div style="display:flex;align-items:center;justify-content:center;width:100%;height:38px;background:{bg};color:{color};font-weight:900;font-size:13px;border:2px solid #000000;border-radius:6px;font-family:monospace;text-align:center;margin-bottom:4px;">
                        {txt}
                    </div>
                    """,
                    unsafe_allow_html=True
                )


# ==============================================================================
# INICIALIZAÇÃO DO ESTADO E BANCO
# ==============================================================================
inicializar_banco()

if "ms_historico" not in st.session_state:
    hist_db = carregar_historico_db()
    if not hist_db:
        salvar_sorteio_db(1, EXEMPLO_SORTEIO_60, "Base Inicial")
        hist_db = carregar_historico_db()
    st.session_state.ms_historico = hist_db

if "ms_jogos_aprovados" not in st.session_state:
    lotes = carregar_lotes_salvos_db()
    st.session_state.ms_jogos_aprovados = carregar_jogos_por_lote_db(lotes[0][0]) if lotes else []

if "ms_selecao_livre" not in st.session_state:
    st.session_state.ms_selecao_livre = set(AMOSTRA_BASE_PADRAO)

if "ms_input_pool" not in st.session_state:
    st.session_state.ms_input_pool = " ".join([f"{n:02d}" for n in AMOSTRA_BASE_PADRAO])

if "ms_fixas_txt" not in st.session_state:
    st.session_state.ms_fixas_txt = ""

if "ms_excluidas_txt" not in st.session_state:
    st.session_state.ms_excluidas_txt = ""

if "ms_sorteio_manual" not in st.session_state:
    st.session_state.ms_sorteio_manual = " ".join([f"{n:02d}" for n in EXEMPLO_SORTEIO_60])

if "ms_cfg_ativa" not in st.session_state:
    cfg_init = extrair_filtros_de_jogo(AMOSTRA_BASE_PADRAO, folga=1)
    st.session_state["ms_cfg_ativa"] = cfg_init
    sincronizar_widgets_com_cfg(cfg_init)


# ==============================================================================
# INTERFACE PRINCIPAL
# ==============================================================================
st.title("🎱 MEGA-SENA 60 - PAINEL BLINDADO")
st.caption("GRADE 6x10 • MOTOR BITMASK (6 DEZENAS) • PERSISTÊNCIA SQLITE")

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "🎟️ Volante 6x10 Livre",
    "🎛️ Filtros & Engenharia Reversa",
    "📥 Conferência (Sena/Quina/Quadra)",
    "📋 Visualizador 6x10",
    "📊 Histórico, Ciclo & SQLite",
    "📝 Bloco de Notas"
])

# ------------------------------------------------------------------------------
# ABA 1: VOLANTE 6x10 LIVRE
# ------------------------------------------------------------------------------
with tab1:
    st.markdown("### 🎟️ SELEÇÃO LIVRE NO VOLANTE 6x10 (01 A 60)")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        if st.button("📌 Pool Base (10 dz)", use_container_width=True):
            st.session_state.ms_selecao_livre = set(AMOSTRA_BASE_PADRAO)
            st.rerun()
    with c2:
        if st.button("🎲 Aleatório (15 dz)", use_container_width=True):
            st.session_state.ms_selecao_livre = set(random.sample(range(1, 61), 15))
            st.rerun()
    with c3:
        if st.button("🧹 Limpar Grade", use_container_width=True):
            st.session_state.ms_selecao_livre = set()
            st.rerun()
    with c4:
        if st.button("➡️ Enviar p/ Engenharia", type="primary", use_container_width=True):
            if len(st.session_state.ms_selecao_livre) >= 6:
                lista_env = sorted(st.session_state.ms_selecao_livre)
                st.session_state.ms_input_pool = " ".join([f"{n:02d}" for n in lista_env])
                nova_cfg = extrair_filtros_de_jogo(lista_env, folga=1)
                st.session_state["ms_cfg_ativa"] = nova_cfg
                sincronizar_widgets_com_cfg(nova_cfg)
                st.success(f"{len(lista_env)} dezenas enviadas para a engenharia reversa!")
                st.rerun()
            else:
                st.warning("Selecione pelo menos 6 dezenas.")

    for r in range(6):
        cols = st.columns(10)
        for c in range(10):
            n = r * 10 + c + 1
            ativa = n in st.session_state.ms_selecao_livre
            with cols[c]:
                if st.button(
                    f"{n:02d}",
                    key=f"ms_btn_{n}",
                    type="primary" if ativa else "secondary",
                    use_container_width=True
                ):
                    if ativa:
                        st.session_state.ms_selecao_livre.remove(n)
                    else:
                        st.session_state.ms_selecao_livre.add(n)
                    st.rerun()

    sel_sorted = sorted(st.session_state.ms_selecao_livre)
    comb_sel = math.comb(len(sel_sorted), 6) if len(sel_sorted) >= 6 else 0
    st.info(
        f"📊 Selecionadas ({len(sel_sorted)} dezenas | {comb_sel:,} comb. de 6): "
        f"`{' '.join([f'{n:02d}' for n in sel_sorted])}`"
    )

# ------------------------------------------------------------------------------
# ABA 2: FILTROS & ENGENHARIA REVERSA
# ------------------------------------------------------------------------------
with tab2:
    st.markdown("### 🎛️ ENGENHARIA REVERSA & FILTROS (GRADE 6x10)")

    txt_pool = st.text_area(
        "Pool de Dezenas (6 a 60 dezenas):",
        value=st.session_state.ms_input_pool,
        height=80,
        key="ms_area_pool"
    )

    cf1, cf2 = st.columns(2)
    with cf1:
        fixas_input = st.text_input(
            "📌 Dezenas Fixas Obrigatórias (até 6):",
            value=st.session_state.ms_fixas_txt,
            placeholder="Ex.: 04 17 23",
            key="ms_input_fixas"
        )
        st.session_state.ms_fixas_txt = fixas_input
    with cf2:
        excluidas_input = st.text_input(
            "🚫 Dezenas Excluídas / Proibidas:",
            value=st.session_state.ms_excluidas_txt,
            placeholder="Ex.: 01 02 10",
            key="ms_input_excluidas"
        )
        st.session_state.ms_excluidas_txt = excluidas_input

    fixas_ativas = extrair_dezenas_validas(fixas_input, limite_max=6)
    excluidas_ativas = extrair_dezenas_validas(excluidas_input, limite_max=60)
    excluidas_set = set(excluidas_ativas)

    pool_bruto = extrair_dezenas_validas(st.session_state.ms_input_pool, limite_max=60) or list(AMOSTRA_BASE_PADRAO)
    pool_ativo = [n for n in pool_bruto if n not in excluidas_set]

    ultimo_sorteio_ref = (
        st.session_state.ms_historico[-1]
        if st.session_state.get("ms_historico") and len(st.session_state.ms_historico[-1]) == 6
        else EXEMPLO_SORTEIO_60
    )

    c_m1, c_m2 = st.columns([1.5, 2])
    with c_m1:
        modo_folga = st.selectbox(
            "Folga na Calibragem:",
            ["Rigidez Baixa (Folga ±2)", "Equilibrado (Folga ±1)", "Restrito (Folga 0)"],
            index=1
        )
    folga_val = 2 if "±2" in modo_folga else (1 if "±1" in modo_folga else 0)

    with c_m2:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("⚡ CALIBRAR FILTROS DO POOL", type="primary", use_container_width=True):
            if len(pool_ativo) < 6:
                st.error("⚠️ Após excluir proibidas, restam menos de 6 dezenas no pool.")
            else:
                st.session_state.ms_input_pool = " ".join([f"{n:02d}" for n in pool_ativo])
                nova_cfg = extrair_filtros_de_jogo(pool_ativo, folga=folga_val)
                st.session_state["ms_cfg_ativa"] = nova_cfg
                sincronizar_widgets_com_cfg(nova_cfg)
                st.success(f"✅ Filtros calibrados para {len(pool_ativo)} dezenas!")
                st.rerun()

    dna = analisar_dna_amostra(pool_ativo)
    total_comb = math.comb(len(pool_ativo), 6) if len(pool_ativo) >= 6 else 0

    st.markdown(
        f"""
        <div class="raiox-box">
            🧬 <b>RAIO-X DO POOL ({dna['qtd']} DZ | {total_comb:,} COMB. DE 6):</b><br>
            - <b>Linhas 6x10 (L1..L6):</b> {dna['linhas']}<br>
            - <b>Colunas 6x10 (C1..C10):</b> {dna['colunas']}<br>
            - <b>Quadrantes (Q1..Q4):</b> {dna['quadrantes']}<br>
            - <b>Fixas ({len(fixas_ativas)}):</b> {[f"{n:02d}" for n in fixas_ativas]} &nbsp;|&nbsp;
            <b>Excluídas ({len(excluidas_ativas)}):</b> {[f"{n:02d}" for n in excluidas_ativas]}<br>
            - <b>Último Sorteio Ref.:</b> {[f"{n:02d}" for n in sorted(ultimo_sorteio_ref)]} &nbsp;|&nbsp;
            <b>Pares/Ímpares:</b> {dna['pares']}/{dna['impares']} &nbsp;|&nbsp;
            <b>Primos:</b> {dna['primos']} &nbsp;|&nbsp;
            <b>Moldura:</b> {dna['moldura']} &nbsp;|&nbsp;
            <b>Soma Pool:</b> {dna['soma']}
        </div>
        """,
        unsafe_allow_html=True
    )

    opcoes_6 = list(OPCOES_QTD_6.keys())

    with st.container(border=True):
        st.markdown("#### 1️⃣ LINHAS (L01 a L06 — 01..10 até 51..60)")
        lim_linhas = []
        cols_l = st.columns(6)
        for r in range(6):
            with cols_l[r]:
                esc = st.selectbox(f"L{r+1}", opcoes_6, key=f"ms_linha_{r}")
                lim_linhas.append(OPCOES_QTD_6[esc])

    with st.container(border=True):
        st.markdown("#### 2️⃣ COLUNAS (C01 a C10 — finais 1 até finais 0)")
        lim_colunas = []
        cols_c = st.columns(5)
        for c in range(10):
            with cols_c[c % 5]:
                esc = st.selectbox(f"C{c+1:02d}", opcoes_6, key=f"ms_coluna_{c}")
                lim_colunas.append(OPCOES_QTD_6[esc])

    with st.container(border=True):
        st.markdown("#### 3️⃣ QUADRANTES DO VOLANTE 6x10 (Q1..Q4)")
        st.caption("Q1: 01–05, 11–15, 21–25 | Q2: 06–10, 16–20, 26–30 | Q3: 31–35, 41–45, 51–55 | Q4: 36–40, 46–50, 56–60")
        lim_quadrantes = []
        cols_q = st.columns(4)
        for q in range(4):
            with cols_q[q]:
                esc = st.selectbox(f"Quadrante Q{q+1}", opcoes_6, key=f"ms_quad_{q}")
                lim_quadrantes.append(OPCOES_QTD_6[esc])

    avisos = []
    for nome_g, faixas_g in [
        ("Linhas (L1..L6)", lim_linhas),
        ("Colunas (C1..C10)", lim_colunas),
        ("Quadrantes (Q1..Q4)", lim_quadrantes),
    ]:
        s_min = sum(x[0] for x in faixas_g)
        s_max = sum(x[1] for x in faixas_g)
        if s_min > 6 or s_max < 6:
            avisos.append(f"⚠️ <b>{nome_g}</b>: soma mínima <b>{s_min}</b> e máxima <b>{s_max}</b> não abrangem 6 dezenas.")

    conflito_fixas_excluidas = sorted(set(fixas_ativas) & excluidas_set)
    if conflito_fixas_excluidas:
        avisos.append(
            f"⚠️ <b>Conflito Fixas x Excluídas</b>: {', '.join(f'{n:02d}' for n in conflito_fixas_excluidas)} "
            f"estão marcadas como obrigatórias e proibidas ao mesmo tempo."
        )

    if fixas_ativas and not set(fixas_ativas).issubset(set(pool_ativo)):
        fora_pool = [f"{n:02d}" for n in fixas_ativas if n not in set(pool_ativo)]
        avisos.append(f"⚠️ <b>Dezenas Fixas fora do Pool ativo</b>: {', '.join(fora_pool)}.")

    if avisos:
        st.markdown(f"<div class='alerta-soma-box'>{'<br>'.join(avisos)}</div>", unsafe_allow_html=True)

    with st.container(border=True):
        st.markdown("#### 4️⃣ FILTROS GLOBAIS, REPETIDAS, PARES CONSECUTIVOS E SOMA")
        cg1, cg2, cg3, cg4, cg5 = st.columns(5)
        with cg1:
            primos_sel = st.multiselect("Qtd. Primos:", list(range(7)), key="ms_primos")
        with cg2:
            pares_sel = st.multiselect("Qtd. Pares:", list(range(7)), key="ms_pares")
        with cg3:
            moldura_sel = st.multiselect("Qtd. Moldura:", list(range(7)), key="ms_moldura")
        with cg4:
            repetidas_sel = st.multiselect(
                f"Repetidas Últ. ({' '.join(f'{n:02d}' for n in sorted(ultimo_sorteio_ref))}):",
                list(range(7)),
                key="ms_repetidas"
            )
        with cg5:
            consecutivas_sel = st.multiselect(
                "Pares Consecutivos:",
                list(range(6)),
                key="ms_consecutivas"
            )

        cs1, cs2 = st.columns([2.5, 1])
        with cs1:
            soma_sel = st.slider("Faixa de Soma (6 dezenas):", 21, 351, key="ms_soma")
        with cs2:
            max_jogos = st.number_input("Máx. Jogos:", min_value=50, max_value=100000, value=60000, step=1000)

    tag_lote = st.text_input("Etiqueta SQLite:", value=f"Mega_{len(pool_ativo)}dz_{time.strftime('%d%m_%H%M')}")

    if st.button("🚀 GERAR JOGOS DE 6 DEZENAS E SALVAR", type="primary", use_container_width=True):
        if len(pool_ativo) < 6:
            st.error("⚠️ O pool ativo precisa ter pelo menos 6 dezenas.")
        elif conflito_fixas_excluidas:
            st.error("⚠️ Resolva o conflito entre dezenas fixas e excluídas antes de gerar.")
        elif fixas_ativas and not set(fixas_ativas).issubset(set(pool_ativo)):
            st.error("⚠️ Todas as dezenas fixas obrigatórias precisam pertencer ao pool ativo.")
        else:
            cfg_ger = {
                "linhas": lim_linhas,
                "colunas": lim_colunas,
                "quadrantes": lim_quadrantes,
                "primos": [int(x) for x in primos_sel],
                "pares": [int(x) for x in pares_sel],
                "moldura": [int(x) for x in moldura_sel],
                "repetidas": [int(x) for x in repetidas_sel],
                "consecutivas": [int(x) for x in consecutivas_sel],
                "soma": [int(soma_sel[0]), int(soma_sel[1])],
            }
            st.session_state["ms_cfg_ativa"] = cfg_ger
            bar = st.progress(0.0)
            ticker = st.empty()
            aprovados, atingiu = executar_varredura_pool(
                pool_ativo,
                cfg_ger,
                bar,
                ticker,
                limite_aprovados=int(max_jogos),
                dezenas_fixas=fixas_ativas,
                dezenas_excluidas=excluidas_ativas,
                ultimo_sorteio=ultimo_sorteio_ref,
            )
            st.session_state.ms_jogos_aprovados = aprovados
            if aprovados:
                salvar_jogos_aprovados_db(aprovados, lote_tag=tag_lote)
                st.success(f"✅ {len(aprovados):,} jogos salvos no lote '{tag_lote}'!" + (" (Limite atingido)" if atingiu else ""))
            else:
                st.warning("⚠️ Nenhum jogo aprovado com os filtros, fixas, excluídas, repetidas e consecutivas atuais.")

    if st.session_state.ms_jogos_aprovados:
        txt_j = "\n".join([" ".join([f"{n:02d}" for n in j]) for j in st.session_state.ms_jogos_aprovados])
        st.download_button("📥 BAIXAR JOGOS (.TXT)", data=txt_j, file_name="megasena_jogos.txt", mime="text/plain", use_container_width=True)

# ------------------------------------------------------------------------------
# ABA 3: CONFERÊNCIA
# ------------------------------------------------------------------------------
with tab3:
    st.markdown("### 🎯 CONFERÊNCIA DE RESULTADO (SENA / QUINA / QUADRA)")
    sorteio_txt = st.text_input("6 Dezenas Sorteadas:", value=st.session_state.ms_sorteio_manual)
    st.session_state.ms_sorteio_manual = sorteio_txt
    sorteio_nums = extrair_dezenas_validas(sorteio_txt, limite_max=6)

    st.markdown(
        f"<div class='sorteio-reconhecido-box'>SORTEIO ({len(sorteio_nums)}/6): "
        f"{' '.join([f'{n:02d}' for n in sorteio_nums])}</div>",
        unsafe_allow_html=True
    )

    if len(sorteio_nums) == 6 and st.session_state.ms_jogos_aprovados:
        placar = conferir_apostas_mega(st.session_state.ms_jogos_aprovados, sorteio_nums)
        cols_p = st.columns(5)
        nomes_p = {6: "SENA (6)", 5: "QUINA (5)", 4: "QUADRA (4)", 3: "TERNO (3)", 2: "DUQUE (2)"}
        for idx_c, pts in enumerate([6, 5, 4, 3, 2]):
            with cols_p[idx_c]:
                st.markdown(
                    f"""
                    <div class="placar-caixa-box">
                        <div class="placar-titulo">{nomes_p[pts]}</div>
                        <div class="placar-valor">{len(placar[pts])}</div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )

        relatorio_txt = gerar_relatorio_conferencia_txt(
            st.session_state.ms_jogos_aprovados,
            sorteio_nums,
            placar
        )
        st.download_button(
            "📥 BAIXAR RELATÓRIO DE CONFERÊNCIA (.TXT)",
            data=relatorio_txt,
            file_name=f"conferencia_megasena_{time.strftime('%Y%m%d_%H%M')}.txt",
            mime="text/plain",
            use_container_width=True
        )

        candidatos_inspecao = []
        for pts in [6, 5, 4, 3, 2]:
            for idx_j in placar[pts][:200]:
                candidatos_inspecao.append((idx_j, pts))
        if not candidatos_inspecao:
            for i, j in enumerate(st.session_state.ms_jogos_aprovados[:200]):
                candidatos_inspecao.append((i + 1, len(set(j) & set(sorteio_nums))))

        escolha = st.selectbox(
            "Inspecionar jogo:",
            [f"Jogo #{num:04d} — {qtd} acertos" for num, qtd in candidatos_inspecao]
        )
        if escolha:
            num_j = int(re.findall(r"#(\d+)", escolha)[0])
            render_volante_6x10_azul(
                st.session_state.ms_jogos_aprovados[num_j - 1],
                dezenas_sorteadas=sorteio_nums,
                titulo=f"Jogo #{num_j:04d}"
            )

# ------------------------------------------------------------------------------
# ABA 4: VISUALIZADOR 6x10
# ------------------------------------------------------------------------------
with tab4:
    st.markdown("### 📋 VISUALIZADOR DE CARTELAS (6x10)")
    if st.session_state.ms_jogos_aprovados:
        opcoes_v = [
            f"Jogo #{i+1:04d} — [{' '.join([f'{n:02d}' for n in j])}]"
            for i, j in enumerate(st.session_state.ms_jogos_aprovados[:2000])
        ]
        sel_v = st.selectbox("Selecione o jogo:", opcoes_v)
        if sel_v:
            idx_v = int(re.findall(r"#(\d+)", sel_v)[0]) - 1
            render_volante_6x10_azul(st.session_state.ms_jogos_aprovados[idx_v], titulo=f"Jogo #{idx_v+1:04d}")
    else:
        st.info("Nenhum jogo carregado.")

# ------------------------------------------------------------------------------
# ABA 5: HISTÓRICO, CICLO & SQLITE
# ------------------------------------------------------------------------------
with tab5:
    st.markdown("### 📊 HISTÓRICO, CICLO & SQLITE")
    if st.button("🌐 SINCRONIZAR ÚLTIMO RESULTADO MEGA-SENA (CAIXA)", type="primary", use_container_width=True):
        try:
            r = requests.get(
                "https://servicebus2.caixa.gov.br/portaldeloterias/api/megasena",
                headers=HEADERS_CAIXA,
                timeout=10,
                verify=False
            )
            if r.status_code == 200:
                dados = r.json()
                conc = dados.get("numero")
                dt = dados.get("dataApuracao")
                dz = sorted([int(x) for x in dados.get("listaDezenas", [])])
                if conc and len(dz) == 6:
                    salvar_sorteio_db(conc, dz, dt)
                    st.session_state.ms_historico = carregar_historico_db()
                    st.session_state.ms_sorteio_manual = " ".join([f"{n:02d}" for n in dz])
                    st.success(f"Concurso #{conc} ({dt}) salvo no SQLite!")
                    st.rerun()
                else:
                    st.warning("Resposta sem 6 dezenas.")
            else:
                st.error(f"API retornou HTTP {r.status_code}.")
        except Exception as e:
            st.error(f"Erro na consulta: {e}")

    if st.session_state.ms_historico:
        ult_10 = st.session_state.ms_historico[-10:]
        vistas = set()
        for s in ult_10:
            vistas.update(s)
        ausentes = sorted(list(set(range(1, 61)) - vistas))
        st.info(
            f"Ausentes nos últimos {len(ult_10)} sorteios ({len(ausentes)}): "
            f"`{' '.join([f'{n:02d}' for n in ausentes]) if ausentes else 'Todas sorteadas!'}`"
        )

    st.markdown("---")
    for idx_l, (tag, qtd, dt_c) in enumerate(carregar_lotes_salvos_db()):
        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([3, 2, 2, 2])
            with c1:
                st.markdown(f"**Lote:** `{tag}`")
                st.caption(f"Criado: {dt_c}")
            with c2:
                st.markdown(f"**Jogos:** `{qtd:,}`")
            with c3:
                if st.button("📂 Carregar", key=f"ms_load_{idx_l}_{tag}", use_container_width=True):
                    st.session_state.ms_jogos_aprovados = carregar_jogos_por_lote_db(tag)
                    st.success(f"Lote '{tag}' carregado!")
                    st.rerun()
            with c4:
                if st.button("🗑️ Excluir", key=f"ms_del_{idx_l}_{tag}", use_container_width=True):
                    deletar_lote_db(tag)
                    st.warning(f"Lote '{tag}' excluído.")
                    st.rerun()

# ------------------------------------------------------------------------------
# ABA 6: BLOCO DE NOTAS
# ------------------------------------------------------------------------------
with tab6:
    st.markdown("### 📝 BLOCO DE NOTAS MEGA-SENA")
    atual = carregar_notas_salvas()
    novo = st.text_area("Anotações:", value=atual, height=320, key="ms_notas_area")
    if st.button("💾 Salvar Notas Agora", use_container_width=True) or novo != atual:
        if salvar_notas_automaticamente(novo):
            st.success(f"💾 Salvo em `{ARQUIVO_NOTAS_LOCAL}` às {time.strftime('%H:%M:%S')}.")
