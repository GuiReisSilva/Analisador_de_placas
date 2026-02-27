from Config.config import *
from tkinter import messagebox
import json
import os
import re
import pandas as pd

def parse_jpg_filename(filename):
    """
    Extrai a placa e o objeto datetime do nome do JPG.
    Exemplo esperado: ...-ABC1234-20251207T033603.jpg
    """
    match = re.search(r"-([A-Z0-9]{7})-(\d{8}T\d{6})", filename)
    if match:
        plate = match.group(1)
        timestamp_str = match.group(2).replace("T", "")
        timestamp = pd.to_datetime(
            timestamp_str, format="%Y%m%d%H%M%S", errors="coerce"
        )
        if pd.notna(timestamp):
            return {"plate": plate, "timestamp": timestamp, "filename": filename}
    return None

def gerar_relatorio_inicial(pasta_selecionada):
    """
    Gera Excel formatado especificamente:
    - coordplaca: (X,Y)
    - Confiabilidade: 99.99% (com ponto)
    - Estacionamento: Identificado pela pasta
    """
    print("FASE 1: Iniciando varredura e limpeza...")
    caminho_saida_excel = os.path.join(pasta_selecionada, NOME_ARQUIVO_EXCEL)

    if not os.path.exists(pasta_selecionada):
        messagebox.showerror("Erro", "Pasta selecionada não encontrada.")
        return None

    # Nome do estacionamento baseado na pasta base
    nome_estacionamento = os.path.basename(pasta_selecionada)

    # =========================================================================
    # ETAPA 1: FAXINA POR NOME (Remove arquivos inúteis)
    # =========================================================================
    todos_arquivos = os.listdir(pasta_selecionada)
    count_deleted = 0
    for arq in todos_arquivos:
        if "NOPLATE" in arq.upper():
            try:
                os.remove(os.path.join(pasta_selecionada, arq))
                count_deleted += 1
            except Exception: pass
    
    if count_deleted > 0:
        todos_arquivos = os.listdir(pasta_selecionada)
    
    # =========================================================================
    # ETAPA 2: PROCESSAMENTO
    # =========================================================================
    todos_jpgs = [f for f in todos_arquivos if f.lower().endswith((".jpg", ".jpeg"))]
    arquivos_json = [f for f in todos_arquivos if f.lower().endswith("_json.txt")]

    print(f"-> [ETAPA 2] Processando {len(arquivos_json)} JSONs...")

    # Indexação de JPGs por placa para busca rápida
    jpgs_indexados = {}
    for f in todos_jpgs:
        parsed = parse_jpg_filename(f)
        if parsed:
            p = parsed["plate"]
            if p not in jpgs_indexados: jpgs_indexados[p] = []
            jpgs_indexados[p].append(parsed)

    dados_compilados = []
    
    for i, nome_json in enumerate(arquivos_json):
        if i % 100 == 0: print(f"   Processando {i}/{len(arquivos_json)}...")

        caminho_json = os.path.join(pasta_selecionada, nome_json)
        try:
            with open(caminho_json, "r", encoding="utf-8") as f:
                data = json.load(f)

            placa_lida = data.get("plate", data.get("placa", "N/A")).strip()
            
            # Limpeza NOPLATE (Conteúdo interno)
            if placa_lida.upper() == "NOPLATE":
                try:
                    os.remove(caminho_json)
                    nome_base = nome_json.replace("_json.txt", "")
                    for ext in [".jpg", ".jpeg"]:
                        p_jpg = os.path.join(pasta_selecionada, nome_base + ext)
                        if os.path.exists(p_jpg): os.remove(p_jpg)
                except: pass
                continue 

            # Identificação de Data e Câmera
            data_evento = pd.to_datetime(data.get("start", ""), format="%Y%m%dT%H%M%S", errors="coerce")
            lane_json = str(data.get("Lane", "N/A"))
            
            imagem_encontrada = "Nenhuma"
            
            # 1. Busca pelo nome indicado no campo "image" do JSON (Prioridade)
            raw_image_name = data.get("image", "")
            if raw_image_name:
                nome_base_img = os.path.splitext(os.path.basename(raw_image_name))[0].lower()
                for j in todos_jpgs:
                    if j.lower().startswith(nome_base_img):
                        # Validação de Câmera para evitar match errado Entrada/Saída
                        if lane_json != "N/A" and lane_json.lower() not in j.lower():
                            continue
                        imagem_encontrada = j
                        break

            # 2. Busca por Indexação (Placa + Janela de Tempo) caso a busca por nome falhe
            if imagem_encontrada == "Nenhuma" and pd.notna(data_evento):
                candidatos = jpgs_indexados.get(placa_lida, [])
                inicio = data_evento - pd.Timedelta(minutes=TOLERANCIA_MINUTOS)
                fim = data_evento + pd.Timedelta(minutes=TOLERANCIA_MINUTOS)
                for cand in candidatos:
                    if inicio <= cand["timestamp"] <= fim:
                        if lane_json != "N/A" and lane_json.lower() not in cand["filename"].lower():
                            continue
                        imagem_encontrada = cand["filename"]
                        break

            # REGRA: Se não achou imagem, o registro não entra no relatório
            if imagem_encontrada == "Nenhuma": continue 

            # --- FORMATAÇÃO DE DADOS ---
            
            # 1. coordplaca: Formato (X,Y) - Chave em minúsculas para o config.py
            raw_pos = data.get("platePos", [])
            coord_str = "(0,0)"
            if isinstance(raw_pos, list) and len(raw_pos) >= 4:
                coord_str = f"({raw_pos[2]},{raw_pos[3]})"

            # 2. ConfiabilidadeTotal: 99.99%
            try: 
                conf_float = float(data.get("hiConf", 0.0))
                conf_str = f"{conf_float:.2f}%"
            except: 
                conf_str = "0.00%"

            # 3. Altura (H)
            try: altura = int(data.get("height", 0))
            except: altura = 0

            dados_compilados.append({
                "Estacionamento": nome_estacionamento,
                "Camera": lane_json,
                "DataHora": (data_evento.strftime("%d/%m/%Y %H:%M:%S") if pd.notna(data_evento) else ""),
                "PlacaLida": placa_lida,
                "PlacaVista": "", 
                "ConfiabilidadeTotal": conf_str,
                "Semelhanca": "", 
                "H": altura,
                "CarConf": str(data.get("carConf", "N/A")),
                "coordplaca": coord_str,
                "JSON": nome_json,
                "JPG": imagem_encontrada,
            })

        except Exception as e:
            print(f"⚠️ Erro em '{nome_json}': {e}")
            continue

    # =========================================================================
    # ETAPA 3: SALVAR EXCEL
    # =========================================================================
    if not dados_compilados:
        messagebox.showwarning("Aviso", "Nenhum par JSON/JPG válido encontrado.")
        return None

    df = pd.DataFrame(dados_compilados)

    # LÓGICA DE ORDENAÇÃO
    df['temp_date'] = pd.to_datetime(df['DataHora'], format="%d/%m/%Y %H:%M:%S", errors='coerce')
    df = df.sort_values(by=["Camera", "temp_date"], ascending=[True, True])
    df = df.drop(columns=['temp_date'])

    # Garantir colunas na ordem do CONFIG
    for col in COLUNAS_RELATORIO:
        if col not in df.columns: df[col] = ""
    
    df_final = df[COLUNAS_RELATORIO].copy()

    # Links para abertura direta
    df_final["Arquivo JPG Encontrado (Link)"] = [f'=HYPERLINK("{x}", "Abrir JPG")' for x in df_final["JPG"]]
    df_final["Arquivo JSON (Link)"] = [f'=HYPERLINK("{x}", "Abrir JSON")' for x in df_final["JSON"]]

    try:
        df_final.to_excel(caminho_saida_excel, index=False, sheet_name=NOME_DA_ABA, engine="openpyxl")
        print(f"✅ RELATÓRIO GERADO COM COORDENADAS: {caminho_saida_excel}")
        return caminho_saida_excel
    except Exception as e:
        messagebox.showerror("Erro", f"Feche o arquivo Excel antes de gerar!\n{e}")
        return None