import geopandas as gpd
import pandas as pd
import numpy as np
import folium
from scipy.spatial import KDTree

# ==============================================================================
# CONFIGURAÇÃO DOS CAMINHOS DOS SEUS SHAPEFILES
# ==============================================================================
CAMINHO_SHP_RUAS = r"D:\Trabalhos_Denise\Trabalho_Prog\trabalho_onibus\gvw_trechos_logradouro\gvw_trechos_logradouro.shp"
CAMINHO_SHP_PONTOS = r"D:\Trabalhos_Denise\Trabalho_Prog\trabalho_onibus\pontos_onibus\pontos_onibus.shp"

print("-> 1. Carregando os arquivos Shapefile locais...")
ruas_local = gpd.read_file(CAMINHO_SHP_RUAS)
pontos_local = gpd.read_file(CAMINHO_SHP_PONTOS)

# Limpeza básica de geometrias nulas
ruas_local = ruas_local[ruas_local.geometry.notnull()]
pontos_local = pontos_local[pontos_local.geometry.notnull()]

print("-> 2. Convertendo para Sistema Métrico (UTM 22S) para cálculos exatos...")
ruas_utm = ruas_local.to_crs(epsg=31982)
pontos_utm = pontos_local.to_crs(epsg=31982)

print("-> 3. Processando cruzamento espacial (Separando as ruas sem ônibus)...")
# Cria um buffer de 5 metros para garantir a intersecção com as margens das vias
pontos_buffer = pontos_utm.copy()
pontos_buffer['geometry'] = pontos_buffer.geometry.buffer(5)

# Identifica quais ruas cruzam com os pontos de ônibus existentes
ruas_com_ponto = gpd.sjoin(ruas_utm, pontos_buffer, how="inner", predicate="intersects")
# Filtra as ruas que NÃO possuem pontos
ruas_sem_ponto_utm = ruas_utm[~ruas_utm.index.isin(ruas_com_ponto.index)].copy()

print("-> 4. Calculando centroides e distâncias reais em metros...")
ruas_sem_ponto_utm['centroide_geom'] = ruas_sem_ponto_utm.geometry.centroid

coords_centroides = np.array([[geom.x, geom.y] for geom in ruas_sem_ponto_utm['centroide_geom']])
coords_pontos = np.array([[geom.x, geom.y] for geom in pontos_utm.geometry])

arvore = KDTree(coords_pontos)
distancias_m, _ = arvore.query(coords_centroides)
ruas_sem_ponto_utm['DISTANCIA_M'] = distancias_m

print("-> 5. Convertendo dados para coordenadas geográficas (WGS84) para o mapa web...")
# Convertemos os GeoDataFrames inteiros para garantir integridade cartográfica nas camadas
ruas_todas_mapa = ruas_local.to_crs(epsg=4326)
ruas_sem_ponto_mapa = ruas_sem_ponto_utm.to_crs(epsg=4326)
pontos_mapa = pontos_local.to_crs(epsg=4326)

# Atualiza a geometria do centroide para acompanhar a conversão geográfica
ruas_sem_ponto_mapa['centroide_geom'] = ruas_sem_ponto_mapa['centroide_geom'].to_crs(epsg=4326)

print("-> 6. Construindo o mapa interativo completo (Estilo QGIS)...")
mapa = folium.Map(location=[pontos_mapa.geometry.y.mean(), pontos_mapa.geometry.x.mean()], zoom_start=13)

# Camadas de Fundo (Satélite e Ruas)
folium.TileLayer('openstreetmap', name='Mapa de Ruas').add_to(mapa)
folium.TileLayer(
    tiles='https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attr='Esri', name='Visão de Satélite (Recomendado para Alto Contraste)'
).add_to(mapa)

# Definição das Camadas do Menu do Mapa
camada_todas_ruas = folium.FeatureGroup(name='🔵 Todas as Ruas da Cidade (Ciano)', show=False)
camada_ruas_vazias = folium.FeatureGroup(name='🔴 Ruas Faltantes de Pontos (Vermelho)')
camada_centroides_raios = folium.FeatureGroup(name='🟡 Novos Pontos Propostos e Raios (Amarelo)')
camada_pontos_atuais = folium.FeatureGroup(name='🔹 Pontos de Ônibus Existentes (Azul)')

# Função auxiliar para gerar a tabela de atributos estilo QGIS dentro do Pop-up
def gerar_tabela_qgis(properties, titulo_camada):
    html_linhas = ""
    for coluna, valor in properties.items():
        if coluna in ['geometry', 'centroide_geom', 'index_right', 'DISTANCIA_M']: 
            continue
        html_linhas += f"""
        <tr>
            <td style='padding: 4px; border: 1px solid #ddd; font-weight: bold; background: #f4f4f4;'>{coluna}</td>
            <td style='padding: 4px; border: 1px solid #ddd;'>{valor}</td>
        </tr>
        """
    return f"""
    <div style='font-family: monospace; font-size: 11px; max-width: 300px; max-height: 200px; overflow-y: auto;'>
        <h4 style='margin: 0 0 8px 0; color: #2c3e50; border-bottom: 2px solid #2c3e50;'>Tabela de Atributos - {titulo_camada}</h4>
        <table style='width: 100%; border-collapse: collapse;'>
            {html_linhas}
        </table>
    </div>
    """

print("   Renderizando a malha COMPLETA de todas as ruas da cidade (Sem cortes)...")
# Injetamos o GeoDataFrame inteiro via GeoJson nativo. Isso carrega 100% das linhas de forma otimizada.
folium.GeoJson(
    ruas_todas_mapa,
    name="Todas as Ruas",
    style_function=lambda x: {'color': '#00f3ff', 'weight': 2, 'opacity': 0.5},
    tooltip=folium.GeoJsonTooltip(fields=[ruas_todas_mapa.columns[0]], aliases=['Logradouro:'], localized=True),
    popup=folium.GeoJsonPopup(fields=[col for col in ruas_todas_mapa.columns if col != 'geometry'], labels=True, style="font-family: monospace; font-size: 10px;")
).add_to(camada_todas_ruas)

print("   Renderizando os eixos das ruas faltantes de transporte...")
folium.GeoJson(
    ruas_sem_ponto_mapa.drop(columns=['centroide_geom']),
    name="Ruas Faltantes",
    style_function=lambda x: {'color': '#ff003c', 'weight': 3.5, 'opacity': 0.9},
    popup=folium.GeoJsonPopup(fields=[col for col in ruas_sem_ponto_mapa.columns if col not in ['geometry', 'centroide_geom']], labels=True, style="font-family: monospace; font-size: 10px;")
).add_to(camada_ruas_vazias)

print("   Adicionando todos os pontos de ônibus atuais...")
for idx, linha in pontos_mapa.iterrows():
    dados_atributos = linha.drop('geometry').to_dict()
    popup_html = gerar_tabela_qgis(dados_atributos, "Paradas Existentes")
    
    folium.CircleMarker(
        location=[linha.geometry.y, linha.geometry.x],
        radius=3,
        color='#0044ff',
        fill=True,
        fill_color='#00a2ff',
        fill_opacity=0.9,
        popup=folium.Popup(popup_html, max_width=350)
    ).add_to(camada_pontos_atuais)

print("   Calculando e inserindo centroides e raios de atendimento (Amarelo)...")
# Mantemos uma amostragem de controle apenas para os raios geométricos pesados, evitando o travamento do browser
amostra_vazias = ruas_sem_ponto_mapa.sample(n=min(500, len(ruas_sem_ponto_mapa)), random_state=42)

for idx, linha in amostra_vazias.iterrows():
    lat_c, lon_c = linha['centroide_geom'].y, linha['centroide_geom'].x
    distancia_m = linha['DISTANCIA_M']

    dados_ponto = linha.drop(['geometry', 'centroide_geom']).to_dict()
    dados_ponto['RAIO_METROS'] = f"{distancia_m:.2f}"
    popup_ponto_html = gerar_tabela_qgis(dados_ponto, "Novo Ponto Sugerido")

    # 1. Desenha o RAIO combinado com a cor do centroide (Amarelo Ouro)
    folium.Circle(
        location=[lat_c, lon_c],
        radius=float(distancia_m),
        color='#ffcc00',
        fill=True,
        fill_color='#ffcc00',
        fill_opacity=0.06,
        weight=1.2,
        popup=folium.Popup(popup_ponto_html, max_width=350)
    ).add_to(camada_centroides_raios)

    # 2. Adiciona o ÍCONE de ônibus no centroide (Amarelo Ouro / Orange)
    folium.Marker(
        location=[lat_c, lon_c],
        popup=folium.Popup(popup_ponto_html, max_width=350),
        icon=folium.Icon(color='orange', icon='bus', prefix='fa')
    ).add_to(camada_centroides_raios)

# Acopla as camadas construídas ao mapa base
camada_todas_ruas.add_to(mapa)
camada_ruas_vazias.add_to(mapa)
camada_centroides_raios.add_to(mapa)
camada_pontos_atuais.add_to(mapa)

# Ativa o menu flutuante de controle de camadas
folium.LayerControl(collapsed=False).add_to(mapa)

# Salva o arquivo final
mapa.save("resultado_floripa.html")
print("\n=== PROCESSO CONCLUÍDO COM SUCESSO! ===")
print("O mapa 'resultado_floripa.html' foi gerado com a malha COMPLETA de ruas da cidade.")