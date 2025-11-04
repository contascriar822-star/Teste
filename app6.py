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
df.to_csv("data.csv", index=False)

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

    # FILTRO
    if ano:
        dff = dff[dff["ANO_EXTRAIDO"] == ano]

    series = dff[pergunta].astype(str).fillna("Não informado")

    # -------------------------------------
    # SEPARAR RESPOSTAS MÚLTIPLAS
    # -------------------------------------
    respostas_list = []
    for item in series:
        partes = [p.strip() for p in str(item).split(",")]
        respostas_list.append(partes)

    flat = [p for sub in respostas_list for p in sub]
    contagem = pd.Series(flat).value_counts().reset_index()
    contagem.columns = ["categoria", "quantidade"]

    categorias = contagem["categoria"].tolist()

    # -------------------------------------
    # MATRIZ PARA HEATMAP
    # -------------------------------------
    matriz = pd.DataFrame(0, index=categorias, columns=categorias)

    for grupo in respostas_list:
        for a in grupo:
            for b in grupo:
                matriz.loc[a, b] += 1

    # -------------------------------------
    # GRÁFICO DE TENDÊNCIA (por turma, em %)
    # -------------------------------------

    def quebrar_texto(texto, largura=60):
        palavras = texto.split()
        linhas = []
        atual = ""

        for palavra in palavras:
            if len(atual) + len(palavra) + 1 <= largura:
                atual += " " + palavra if atual else palavra
            else:
                linhas.append(atual)
                atual = palavra
        linhas.append(atual)
        return "<br>".join(linhas)


    tendencia_data = []

    turmas_validas = sorted(df["ANO_EXTRAIDO"].dropna().unique())

    for turma in turmas_validas:
        df_turma = df[df["ANO_EXTRAIDO"] == turma]
        lista_turma = df_turma[pergunta].astype(str)

        respostas_turma = []
        for item in lista_turma:
            partes = [p.strip() for p in str(item).split(",")]
            respostas_turma.extend(partes)

        total_respostas_turma = len(respostas_turma)

        # calcular porcentagens
        cont = pd.Series(respostas_turma).value_counts(normalize=True) * 100
        cont = cont.reset_index()
        cont.columns = ["Resposta", "Porcentagem"]
        cont["Turma"] = turma

        tendencia_data.append(cont)

    tendencia_df = pd.concat(tendencia_data, ignore_index=True)

    fig_tendencia = px.line(
    tendencia_df,
    x="Turma",
    y="Porcentagem",
    color="Resposta",
    markers=True,
    )

    # Adicionar título + pergunta analisada embaixo
    titulo_formatado = quebrar_texto(pergunta, 120)

    fig_tendencia.update_layout(
    font=dict(size=9),

    title={
        "text": f"Tendência das Respostas por Turma (em %)<br><sup>{titulo_formatado}</sup>",
        "x": 0
    }
    )


    # -------------------------------------
    # PALETA
    # -------------------------------------
    palette = [
        "#1f77b4","#aec7e8","#ff7f0e","#ffbb78","#2ca02c",
        "#98df8a","#d62728","#ff9896","#9467bd","#c5b0d5",
        "#8c564b","#c49c94","#e377c2","#f7b6d2","#7f7f7f",
        "#c7c7c7","#bcbd22","#dbdb8d","#17becf","#9edae5"
    ]

    # -------------------------------------
    # BARRAS
    # -------------------------------------
    fig_bar = px.bar(
        contagem,
        x="categoria",
        y="quantidade",
        text="quantidade",
        color="categoria",
        color_discrete_sequence=palette
    )

    # -------------------------------------
    # PIZZA
    # -------------------------------------
    fig_pie = px.pie(
        contagem,
        names="categoria",
        values="quantidade",
        color="categoria",
        color_discrete_sequence=palette
    )

    # -------------------------------------
    # HEATMAP
    # -------------------------------------
    fig_heat = px.imshow(
        matriz,
        text_auto=True,
        color_continuous_scale="Blues",
        title="Mapa de Co-ocorrência das Respostas",
        aspect="auto"
    )

    return fig_bar, fig_pie, fig_heat, fig_tendencia

# ---------------------------------------------------------------
# EXECUÇÃO
# ---------------------------------------------------------------
if __name__ == "__main__":
    app.run(debug=True)
