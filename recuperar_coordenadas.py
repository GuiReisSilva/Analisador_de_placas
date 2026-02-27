import pandas as pd
import json
import os
import tkinter as tk
from tkinter import filedialog, messagebox
from Config.config import *

def recuperar_coordenadas_com_janela():
    # 1. Configuração da janela de seleção de ficheiro
    root = tk.Tk()
    root.withdraw()  # Esconde a janela principal do tkinter

    print("Selecione o ficheiro Excel para recuperar as coordenadas...")
    
    # Abre o seletor de ficheiros filtrando por Excel
    caminho_excel = filedialog.askopenfilename(
        title="Selecione o Relatório de Placas",
        filetypes=[("Ficheiros Excel", "*.xlsx")]
    )

    if not caminho_excel:
        print("Operação cancelada: Nenhum ficheiro selecionado.")
        return

    # Define a pasta de trabalho com base no local do Excel selecionado
    pasta_trabalho = os.path.dirname(caminho_excel)
    pasta_conferidos = os.path.join(pasta_trabalho, CONFERIDOS_FOLDER)

    print(f"A carregar a planilha: {os.path.basename(caminho_excel)}...")
    try:
        # Lê o Excel usando a aba configurada no config.py
        df = pd.read_excel(caminho_excel, sheet_name=NOME_DA_ABA)
    except Exception as e:
        messagebox.showerror("Erro", f"Não foi possível abrir o Excel:\n{e}")
        return

    # Garante que a coluna 'coordplaca' existe (minúscula conforme o config.py)
    if 'coordplaca' not in df.columns:
        df['coordplaca'] = ""

    print("A procurar coordenadas nos arquivos conferidos...")
    count_sucesso = 0

    for idx, row in df.iterrows():
        # Verifica se a coordenada está vazia ou é o padrão (0,0)
        coord_atual = str(row.get('coordplaca', '')).strip()
        
        if coord_atual in ["", "nan", "(0,0)", "None"]:
            nome_json = str(row.get('JSON', '')).strip()
            
            if not nome_json or nome_json == "nan":
                continue

            # Procura o arquivo JSON na pasta de conferidos
            caminho_json = os.path.join(pasta_conferidos, nome_json)
            
            # Se não estiver no conferidos, tenta na raiz da pasta selecionada
            if not os.path.exists(caminho_json):
                caminho_json = os.path.join(pasta_trabalho, nome_json)

            if os.path.exists(caminho_json):
                try:
                    with open(caminho_json, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    
                    # Extrai a posição original do JSON
                    raw_pos = data.get("platePos", [])
                    if isinstance(raw_pos, list) and len(raw_pos) >= 4:
                        # Mantém o padrão original de salvar largura e altura
                        coord_str = f"({raw_pos[2]},{raw_pos[3]})"
                        df.at[idx, 'coordplaca'] = coord_str
                        count_sucesso += 1
                except:
                    continue

    if count_sucesso > 0:
        try:
            # Salva o resultado final no mesmo ficheiro
            df.to_excel(caminho_excel, index=False, sheet_name=NOME_DA_ABA, engine="openpyxl")
            messagebox.showinfo("Sucesso", f"Recuperação finalizada!\n{count_sucesso} coordenadas foram inseridas.")
            print(f"✅ Sucesso: {count_sucesso} coordenadas recuperadas.")
        except Exception as e:
            messagebox.showerror("Erro ao Salvar", f"Feche o Excel antes de recuperar!\n{e}")
    else:
        messagebox.showinfo("Aviso", "Nenhuma coordenada nova foi encontrada para recuperar.")
        print("Nenhuma coordenada pendente para recuperação.")

if __name__ == "__main__":
    recuperar_coordenadas_com_janela()