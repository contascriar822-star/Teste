import os
import re
import pandas as pd
import plotly.express as px
from dash import Dash, dcc, html, Input, Output
import dash_bootstrap_components as dbc

# ---------------------------------------------------------------
# CONFIG — ID da planilha pública
# ---------------------------------------------------------------
SHEET_ID = "1DYlcyNfU8Xh6zLXuFPODs09GXPMU69taSCUwbWIAnyE"
GID = "2134993282"

def sheet_url(sheet_id, gid):
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"

# ---------------------------------------------------------------
# CRIAÇÃO DO APP E CSS PARA DROPDOWN SOBREPOSTO
# ---------------------------------------------------------------
app = Dash(
    __name__,
    external_stylesheets=[dbc.themes.BOOTSTRAP],
)

# ✅ NECESSÁRIO PARA O RENDER / GUNICORN
server = app.server

app.index_string = """
<!DOCTYPE html>
<html>
    <head>
        {%metas%}
        <style>
            .Select-menu-outer {
                z-index: 9999 !important;
                position: absolute !important;
            }
            .Select-option {
                white-space: normal !important;
                line-height: 20px !important;
                padding-top: 8px !important;
                padding-bottom: 8px !important;
            }
        </style>
        {%title%}
        {%favicon%}
        {%css%}
    </head>
    <body>
        {%app_entry%}
        <footer>
            {%config%}
            {%scripts%}
            {%renderer%}
        </footer>
    </body>
</html>
"""

# ---------------------------------------------------------------
# CARREGAR E CORRIGIR DADOS
# ---------------------------------------------------------------
def load_data():
    df = pd.read_csv(sheet_url(SHEET_ID, GID))

    df.columns = [str(c).strip() for c in df.columns]

    for col in df.columns:
        df[col] = df[col].astype(str).fillna("Não informado")

    df = df.replace(["nan", "None", "NaN"], "Não informado")

    cols_to_remove = ["Timestamp", "Endereço de e-mail", "Email", "Carimbo de data/hora"]
    df = df.drop(columns=[col for col in cols_to_remove if col in df.columns])

    return df

df = load_data()

# ---------------------------------------------------------------
# IDENTIFICAR PERGUNTA 2 (perfil)
# ---------------------------------------------------------------
col_pergunta2 = None
for c in df.columns:
    if "pergunta 2" in c.lower() or "perfil" in c.lower():
        col_pergunta2 = c
        break
if col_pergunta2 is None:
    raise Exception("❌ Não foi possível encontrar a coluna da Pergunta 2.")

def extrair_ano(texto):
    texto = str(texto).lower()
    match = re.search(r"(\d+)\s*º\s*ano", texto)
    if match:
        return int(match.group(1))
    return None

df["ANO_EXTRAIDO"] = df[col_pergunta2].apply(extrair_ano)

# ---------------------------------------------------------------
# IDENTIFICAR PERGUNTAS CATEGÓRICAS
# ---------------------------------------------------------------
cat_cols = [
    c for c in df.columns
    if df[c].astype(str).nunique() <= 400 and c not in ["ANO_EXTRAIDO"]
]

QUESTION_DEFAULT = cat_cols[0] if cat_cols else None

# ---------------------------------------------------------------
# LAYOUT
# ---------------------------------------------------------------
app.layout = dbc.Container([
    html.H2("Painel Interativo da Pesquisa", className="mt-3"),

    dbc.Row([
        dbc.Col([
            dbc.Label("Filtrar por Turma", style={"font-weight": "bold"}),
            dcc.Dropdown(
                id="filtro-ano",
                options=[{"label": str(x), "value": x} for x in sorted(df["ANO_EXTRAIDO"].dropna().unique())],
                placeholder="Todas as turmas",
                style={"font-size": "16px"},
                className="shadow-sm",
            )
        ], width=3),

        dbc.Col([
            dbc.Label("Pergunta para Analisar", style={"font-weight": "bold"}),
            dcc.Dropdown(
                id="pergunta",
                options=[{"label": c, "value": c} for c in cat_cols],
                value=QUESTION_DEFAULT,
                placeholder="Selecione uma pergunta...",
                optionHeight=100,
                style={"height": "80px", "overflow-y": "scroll", "font-size": "16px", "whiteSpace": "normal"},
                className="shadow-sm",
            )
        ], width=9),
    ], className="mt-4"),

    html.Hr(),

    dbc.Row([
        dbc.Col(dcc.Graph(id="grafico-barra"), width=6),
        dbc.Col(dcc.Graph(id="grafico-pizza"), width=6),
    ]),

    dbc.Row([
        dbc.Col(dcc.Graph(id="grafico-heatmap"), width=6),
        dbc.Col(dcc.Graph(id="grafico-tendencia"), width=6),
    ])
], fluid=True)

# ---------------------------------------------------------------
# CALLBACK — 4 GRÁFICOS
# ---------------------------------------------------------------
@app.callback(
    Output("grafico-barra", "figure"),
    Output("grafico-pizza", "figure"),
    Output("grafico-heatmap", "figure"),
    Output("grafico-tendencia", "figure"),
    Input("filtro-ano", "value"),
    Input("pergunta", "value"),
)
def atualizar(ano, pergunta):
    dff = df.copy()

    if ano:
        dff = dff[dff["ANO_EXTRAIDO"] == ano]

    series = dff[pergunta].astype(str).fillna("Não informado")

    # Respostas múltiplas
    respostas_list = []
    for item in series:
        partes = [p.strip() for p in str(item).split(",")]
        respostas_list.append(partes)

    flat = [p for sub in respostas_list for p in sub]
    contagem = pd.Series(flat).value_counts().reset_index()
    contagem.columns = ["categoria", "quantidade"]

    categorias = contagem["categoria"].tolist()

    # Heatmap
    matriz = pd.DataFrame(0, index=categorias, columns=categorias)
    for grupo in respostas_list:
        for a in grupo:
            for b in grupo:
                matriz.loc[a, b] += 1

    # Tendência
    def quebrar_texto(texto, largura=60):
        palavras = texto.split()
        linhas = []
        atual = ""
        for palavra in palavras:
            if len(atual) + len(palavra) + 1 <= largura:
                atual += " " + palavra if atual else
