import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import configparser
import os
import io

from cm360_native_insights import authenticate_cm360, run_and_download_report, parse_and_analyze_cm360

st.set_page_config(page_title="Dashboard de Caminho de Conversão CM360", layout="wide", page_icon="📈")

# --- Custom Global Style ---
st.markdown("""
<style>
    .metric-container {
        background-color: #f7f9fc;
        padding: 20px;
        border-radius: 12px;
        border: 1px solid #e2e8f0;
        text-align: center;
        margin-bottom: 20px;
    }
    .metric-value {
        font-size: 32px;
        font-weight: bold;
        color: #1a202c;
    }
    .metric-title {
        font-size: 14px;
        color: #718096;
        text-transform: uppercase;
        font-weight: bold;
    }
    .insight-card {
        background: linear-gradient(135deg, #1e3c72 0%, #2a5298 100%);
        color: white;
        padding: 20px;
        border-radius: 12px;
        margin-top: 20px;
    }
</style>
""", unsafe_allow_html=True)

# Helper config writer
def update_config(profile_id, report_ids_str):
    config = configparser.ConfigParser()
    config['CM360'] = {
        'PROFILE_ID': profile_id,
        'REPORT_IDS': report_ids_str
    }
    with open('config.ini', 'w') as configfile:
        config.write(configfile)

# Read initialization parameters
config = configparser.ConfigParser()
if os.path.exists('config.ini'):
    config.read('config.ini')
else:
    update_config('10123029', '1634278269')
    config.read('config.ini')

default_profile = config['CM360'].get('PROFILE_ID', '10123029')
default_reports = config['CM360'].get('REPORT_IDS', '1634278269')

# --- SIDEBAR CONFIGURATION ---
st.sidebar.title("⚙️ Configurações CM360")
st.sidebar.markdown("Configure os parâmetros da sua API de relatórios abaixo.")

conf_profile_id = st.sidebar.text_input("Profile ID", default_profile)
conf_report_ids = st.sidebar.text_input("Report ID", default_reports)

if st.sidebar.button("💾 Salvar Padrões"):
    update_config(conf_profile_id, conf_report_ids)
    st.sidebar.success("Configurações salvas no config.ini!")

st.sidebar.markdown("---")
st.sidebar.markdown("### Executar Análises")
uploaded_file = st.sidebar.file_uploader("Ou faça upload direto de um CSV de relatório de caminho:", type=['csv'])

run_analysis = st.sidebar.button("🚀 Analisar Agora")

# --- MAIN DASHBOARD DASHBOARD ---
st.title("📈 Análise Inteligente de Caminho de Conversão CM360")
st.markdown("Insights programáticos automatizados substituindo a dependência da API Gemini. Execute na base conectada do CM360 ou via upload de CSV.")

if run_analysis or uploaded_file:
    metrics = None
    with st.spinner("Processando Dados..."):
        try:
            if uploaded_file is not None:
                # Save uploaded file to temp path to use existing pandas reader
                tmp_path = "tmp_uploaded_report.csv"
                with open(tmp_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                metrics = parse_and_analyze_cm360(tmp_path)
            else:
                # API Trigger
                st.info("Autenticando na API do CM360... (verifique seu navegador para popups de OAuth)")
                service = authenticate_cm360()
                report_ids_list = [r.strip() for r in conf_report_ids.split(',') if r.strip()]
                
                # Currently handling the first report for the dashboard
                report_file = run_and_download_report(service, conf_profile_id, report_ids_list[0])
                metrics = parse_and_analyze_cm360(report_file)
                
            if metrics:
                # --- EXECUTIVE SUMMARY METRICS ---
                st.markdown("### 🎯 Resumo Executivo")
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.markdown(f'<div class="metric-container"><div class="metric-value">{metrics["total_conversions_all"]:,.0f}</div><div class="metric-title">Total de Conversões</div></div>', unsafe_allow_html=True)
                with col2:
                    st.markdown(f'<div class="metric-container"><div class="metric-value">{metrics["multi_touch_pct"]:.1f}%</div><div class="metric-title">% Multi-Toque</div></div>', unsafe_allow_html=True)
                with col3:
                    st.markdown(f'<div class="metric-container"><div class="metric-value">{metrics["weighted_avg_path_length"]:.2f}</div><div class="metric-title">Tam. Médio do Caminho</div></div>', unsafe_allow_html=True)
                with col4:
                    st.markdown(f'<div class="metric-container"><div class="metric-value">{metrics["decided_pct"]:.1f}%</div><div class="metric-title">% Decidido na Busca</div></div>', unsafe_allow_html=True)

                if metrics['multi_touch_pct'] > 20:
                    st.markdown("""
                    <div class="insight-card">
                        <b>💡 Recomendação Estratégica: Forte Dependência de Multi-Toque</b><br>
                        Uma grande parcela de suas conversões envolve longos caminhos interativos. Priorizar estritamente a lógica de 'Último Clique' prejudica ativamente o ROI dos canais de topo de funil. Recomenda-se fortemente um Modelo de MTA (Atribuição Multi-Toque) que rastreie com precisão a atribuição fracionada.
                    </div>
                    """, unsafe_allow_html=True)

                st.markdown("---")
                
                # --- DEEP DIVE TABS ---
                tab1, tab2, tab3 = st.tabs(["🏆 Avaliação de Canais e Assistências", "🔗 Sinergias e Caminhos", "🎥 Verificação de Conteúdo (YT/Busca)"])
                
                with tab1:
                    st.markdown("### As 'Joias Escondidas' (Dinâmicas de Assistência)")
                    st.markdown("Esses canais frequentemente participam da jornada de conversão, mas podem ser fortemente desvalorizados pois raramente recebem o último clique.")
                    
                    df_attr = metrics['attribution_compare'].reset_index()
                    df_attr = df_attr.rename(columns={'index': 'Canal'})
                    
                    # Meaningful channels filter for the chart
                    df_chart = df_attr[df_attr['Total_Path_Participation'] > (metrics['total_conversions_all'] * 0.01)].head(15).copy()
                    
                    df_chart['pct_last'] = (df_chart['Last_Click_Conversions'] / df_chart['Total_Path_Participation'].replace(0, 1)) * 100
                    df_chart['pct_assist'] = (df_chart['Assisted_Conversions'] / df_chart['Total_Path_Participation'].replace(0, 1)) * 100
                    
                    import plotly.graph_objects as go
                    fig = go.Figure()
                    fig.add_trace(go.Bar(
                        x=df_chart['Canal'], y=df_chart['Last_Click_Conversions'], name='Último Clique',
                        text=df_chart['pct_last'].apply(lambda x: f'{x:.1f}%' if x >= 1 else ''),
                        textposition='inside', marker_color='#2B6CB0'
                    ))
                    fig.add_trace(go.Bar(
                        x=df_chart['Canal'], y=df_chart['Assisted_Conversions'], name='Assistências',
                        text=df_chart['pct_assist'].apply(lambda x: f'{x:.1f}%' if x >= 1 else ''),
                        textposition='inside', marker_color='#F6AD55'
                    ))
                    
                    fig.update_layout(
                        title="Composição da Contribuição Total por Canal",
                        barmode='stack',
                        yaxis_title="Volume de Conversões (Absoluto)",
                        xaxis_title="",
                        xaxis={'categoryorder':'total descending'},
                        legend_title="Tipo de Contribuição"
                    )
                    st.plotly_chart(fig, use_container_width=True)
                    
                    st.markdown("##### Tabela Completa de Dados de Avaliação (Ordenável)")
                    st.dataframe(df_attr.style.format({
                        'Total_Path_Participation': '{:.0f}', 'First_Click_Conversions': '{:.0f}', 
                        'Last_Click_Conversions': '{:.0f}', 'Assisted_Conversions': '{:.0f}', 'Assist_Ratio': '{:.2f}'
                    }), use_container_width=True)
                
                with tab2:
                    st.markdown("### Diagrama de Interseção (Sobreposição Multicanal)")
                    st.markdown("Este Mapa de Calor (Heatmap) funciona como um gigante **Diagrama de Venn** cobrindo todos os canais. Os blocos mais escuros mostram interseções (sobreposições) onde os canais frequentemente operam juntos para fechar conversões.")
                    
                    fig3 = px.imshow(metrics['overlap_matrix'], text_auto=".0f", color_continuous_scale="Blues", aspect="auto")
                    st.plotly_chart(fig3, use_container_width=True)
                    
                    st.markdown("---")

                    col_path, col_pair = st.columns(2)
                    with col_path:
                        st.markdown("### Principais Combinações de Caminhos")
                        st.dataframe(metrics['best_combinations'], use_container_width=True)
                    with col_pair:
                        st.markdown("### Pares de Maior Sinergia")
                        st.dataframe(metrics['top_overlaps'], use_container_width=True)
                
                with tab3:
                    st.markdown("### Rastreamento Especializado")
                    col1, col2 = st.columns(2)
                    with col1:
                        st.markdown("#### Presença no YouTube / Vídeo")
                        st.markdown(f"**{metrics['youtube_pct']:.2f}%** das suas conversões tiveram alguma interação mensurável com o ecossistema do Google Video antes do fechamento.")
                    with col2:
                        st.markdown("#### O Espectro entre 'Decididos' vs 'Indecisos'")
                        fig2 = px.pie(values=[metrics['decided_convs'], metrics['undecided_convs']], 
                                      names=['Decidido (Busca Direta)', 'Indeciso (Multi-toque / Nutrido)'],
                                      title="Nível de Atrito de Decisão do Público", hole=0.3, color_discrete_sequence=['#4299E1', '#E2E8F0'])
                        st.plotly_chart(fig2, use_container_width=True)
        except Exception as e:
            st.error(f"❌ Ocorreu um erro durante o processamento: {e}")
        
else:
    st.info("Selecione 'Analisar Agora' na barra lateral ou faça upload de um CSV local para visualizar o dashboard de insights.")
