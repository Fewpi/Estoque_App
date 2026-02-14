import streamlit as st
import pandas as pd
from datetime import datetime
from streamlit_gsheets import GSheetsConnection

# --- CONFIGURAÇÃO DA PÁGINA ---
st.set_page_config(page_title="StockGuard | Controle de Estoque", page_icon="📦", layout="wide")

# Título e Subtítulo
st.title("📦 StockGuard")
st.markdown("Sistema de Controle de Inventário com Inteligência de Dados")

# --- CONEXÃO COM O GOOGLE SHEETS ---
conn = st.connection("gsheets", type=GSheetsConnection)

# Função para carregar dados (com cache para não ficar lento)
def carregar_dados():
    df = conn.read(worksheet="Inventario", usecols=list(range(7)), ttl=5)
    return df

# Função para salvar dados
def salvar_dados(df_novo):
    conn.update(worksheet="Inventario", data=df_novo)

df = carregar_dados()

# --- LÓGICA DE STATUS (O CÉREBRO DO SISTEMA) ---
# Criamos uma coluna virtual para definir se está Crítico ou Normal
df["Status"] = df.apply(lambda x: "🔴 CRÍTICO" if x["Qtd Atual"] <= x["Estoque Minimo"] else "🟢 OK", axis=1)
df["Valor Total"] = df["Qtd Atual"] * df["Custo Unitario"]

# --- SIDEBAR (FILTROS) ---
st.sidebar.header("🔍 Filtros")
filtro_categoria = st.sidebar.multiselect("Filtrar por Categoria", options=df["Categoria"].unique(), default=df["Categoria"].unique())

# Filtrando o DataFrame
df_filtrado = df[df["Categoria"].isin(filtro_categoria)]

# --- DASHBOARD DE MÉTRICAS (KPIs) ---
col1, col2, col3, col4 = st.columns(4)

total_itens = df_filtrado["Qtd Atual"].sum()
valor_inventario = df_filtrado["Valor Total"].sum()
itens_criticos = len(df_filtrado[df_filtrado["Status"] == "🔴 CRÍTICO"])

with col1:
    st.metric("Itens em Estoque", f"{total_itens} unid")
with col2:
    st.metric("Valor do Inventário", f"R$ {valor_inventario:,.2f}")
with col3:
    st.metric("Itens Críticos", itens_criticos, delta=-itens_criticos, delta_color="inverse")
with col4:
    st.metric("Categorias Ativas", len(df_filtrado["Categoria"].unique()))

st.divider()

# --- ABAS DO SISTEMA ---
tab1, tab2, tab3 = st.tabs(["📊 Visão Geral", "📝 Movimentação (Entrada/Saída)", "🚨 Central de Alertas"])

# --- ABA 1: VISÃO GERAL ---
with tab1:
    st.subheader("Panorama do Estoque")
    
    # Destacar linhas críticas com cor
    def highlight_critico(val):
        color = '#ffcccc' if val == "🔴 CRÍTICO" else '#ccffcc'
        return f'background-color: {color}'

    # Mostrando a tabela estilizada
    st.dataframe(
        df_filtrado.style.applymap(highlight_critico, subset=['Status'])
        .format({"Custo Unitario": "R$ {:.2f}", "Valor Total": "R$ {:.2f}", "Qtd Atual": "{:.0f}", "Estoque Minimo": "{:.0f}", "ID":"{:.0f}"}),
        use_container_width=True,
        hide_index=True
    )

# --- ABA 2: REGISTRAR MOVIMENTAÇÃO ---
with tab2:
    st.subheader("Registrar Entrada ou Saída")
    
    with st.form("form_movimentacao"):
        col_a, col_b, col_c = st.columns(3)
        
        with col_a:
            produto_selecionado = st.selectbox("Selecione o Produto", df["Produto"].unique())
        with col_b:
            tipo_movimento = st.selectbox("Tipo", ["🔻 Saída (Venda/Uso)", "🔺 Entrada (Compra)"])
        with col_c:
            qtd_mov = st.number_input("Quantidade", min_value=1, value=1)
            
        obs = st.text_input("Observação (Opcional)", placeholder="Ex: Nota Fiscal 1234")
        
        btn_salvar = st.form_submit_button("💾 Atualizar Estoque")

    if btn_salvar:
        # Lógica para atualizar o DataFrame localmente e depois enviar
        # Encontra o índice do produto
        idx = df[df["Produto"] == produto_selecionado].index[0]
        qtd_atual = df.at[idx, "Qtd Atual"]
        
        novo_saldo = qtd_atual
        if "Saída" in tipo_movimento:
            if qtd_mov > qtd_atual:
                st.error("❌ Erro: Estoque insuficiente para essa saída!")
                st.stop()
            novo_saldo -= qtd_mov
        else:
            novo_saldo += qtd_mov
            
        # Atualiza o dado
        df.at[idx, "Qtd Atual"] = novo_saldo
        df.at[idx, "Ultima Atualizacao"] = datetime.now().strftime("%Y-%m-%d")
        
        # Salva no Google Sheets (removendo as colunas virtuais antes)
        df_final = df.drop(columns=["Status", "Valor Total"])
        try:
            salvar_dados(df_final)
            st.success(f"✅ Sucesso! Novo saldo de {produto_selecionado}: {novo_saldo}")
            st.rerun() # Recarrega a página para atualizar os gráficos
        except Exception as e:
            st.error("Erro ao salvar no Google Sheets. Verifique a conexão.")

# --- ABA 3: ALERTAS AUTOMÁTICOS ---
with tab3:
    st.subheader("⚠️ Alertas de Reposição")
    st.info("O sistema identifica automaticamente itens abaixo do mínimo e gera sua lista de compras.")
    
    df_alerta = df[df["Status"] == "🔴 CRÍTICO"]
    
    if df_alerta.empty:
        st.success("🎉 Tudo certo! Nenhum item precisa de reposição no momento.")
    else:
        st.warning(f"Atenção: {len(df_alerta)} produtos precisam de compra imediata.")
        
        # Tabela só com o que precisa comprar
        st.dataframe(
            df_alerta[["Produto", "Qtd Atual", "Estoque Minimo", "Custo Unitario"]],
            use_container_width=True
        )
        
        # Botão para baixar lista de compras
        csv = df_alerta.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 Baixar Lista de Compras (Excel/CSV)",
            data=csv,
            file_name="lista_compras_urgente.csv",
            mime="text/csv",
        )