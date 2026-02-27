import os
import shutil
import time
import datetime
import json
import tkinter as tk
from tkinter import font, messagebox
import pandas as pd
from PIL import Image, ImageTk
import cv2
import numpy as np
from Config.config import *

class ValidadorPlacasGUI:
    def __init__(self, root, caminho_arquivo, pasta_base):
        self.root = root
        # Renomeamos para ser genérico, pois agora é CSV
        self.caminho_arquivo = caminho_arquivo 
        self.pasta_base = pasta_base
        self.df = None
        self.indices_para_validar = []
        self.index_atual = -1
        self.linha_idx = -1
        self.processando = False 

        # Define o nome do arquivo de log de tempo (será criado na mesma pasta)
        base_dir = os.path.dirname(caminho_arquivo)
        nome_original = os.path.splitext(os.path.basename(caminho_arquivo))[0]
        self.caminho_log_tempo = os.path.join(base_dir, f"{nome_original}_LogTempo.csv")

        # --- CONFIGURAÇÃO DE IMAGEM ---
        self.zoom_level = 1.0  
        self.img_cv_original = None 
        self.tk_image = None
        self.tk_crop = None
        
        # Coordenadas do Foco
        self.curr_x1 = 0
        self.curr_y1 = 0
        self.curr_x2 = 0
        self.curr_y2 = 0
        
        self.col_jpg = "JPG"
        self.col_placa_lida = "PlacaLida"
        self.col_placa_vista = "PlacaVista"
        self.col_json = "JSON"
        self.col_coords = "coordplaca"
        self.col_semelhanca = "Semelhanca" 

        self.inicio_sessao = time.time()
        self.root.title("Validação v12.0 - CSV + Log de Tempo")
        self.root.minsize(1100, 850) 
        self.root.configure(bg="#2c2c2c")

        # --- LAYOUT SUPERIOR ---
        self.top_container = tk.Frame(root, bg="#2c2c2c")
        self.top_container.pack(fill="both", expand=True)

        self.timer_label = tk.Label(self.top_container, text="00:00", bg="#2c2c2c", fg="#ffd700", font=("Consolas", 12))
        self.timer_label.pack(pady=5, anchor="ne", padx=20)

        self.contador_label = tk.Label(self.top_container, text="", bg="#2c2c2c", fg="#00ff7f", font=("Segoe UI", 14))
        self.contador_label.pack(pady=5)

        self.canvas_frame = tk.Frame(self.top_container, bg="#1a1a1a", bd=2, relief="sunken")
        self.canvas_frame.pack(fill="both", expand=True, padx=10, pady=10)

        self.canvas = tk.Canvas(self.canvas_frame, bg="#1a1a1a", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        # --- LAYOUT INFERIOR ---
        self.control_frame = tk.Frame(root, bg="#2c2c2c")
        self.control_frame.pack(fill="x", side="bottom", pady=20)

        main_layout = tk.Frame(self.control_frame, bg="#2c2c2c")
        main_layout.pack(anchor="center")

        # LADO ESQUERDO: Foco
        self.crop_frame = tk.LabelFrame(main_layout, text="Foco (Clique na foto p/ ajustar)", bg="#2c2c2c", fg="#ffd700", font=("Segoe UI", 8, "bold"))
        self.crop_frame.grid(row=0, column=0, padx=(0, 50), sticky="n")
        
        self.label_recorte = tk.Label(self.crop_frame, bg="#1a1a1a", width=320, height=150)
        self.label_recorte.pack(padx=2, pady=2)

        # LADO DIREITO: Editor + Botões
        validation_column = tk.Frame(main_layout, bg="#2c2c2c")
        validation_column.grid(row=0, column=1, sticky="n")

        char_frame = tk.Frame(validation_column, bg="#2c2c2c")
        char_frame.pack(pady=(0, 5))
        self.labels_originais = self._criar_labels_placa(char_frame, "Lida:", 0)
        self.labels_editados = self._criar_labels_placa(char_frame, "Verificada:", 1)

        self.placa_var = tk.StringVar()
        self.placa_var.trace_add("write", self.atualizar_display_caracteres)
        self.entry_placa = tk.Entry(validation_column, textvariable=self.placa_var, font=("Courier New", 26, "bold"),
                                    width=15, justify="center", bg="#404040", fg="white", insertbackground="white")
        self.entry_placa.pack(pady=10)

        buttons_frame = tk.Frame(validation_column, bg="#2c2c2c")
        buttons_frame.pack()

        self.btn_salvar = tk.Button(buttons_frame, text="✅ Salvar (Enter)", command=self.processar_e_avancar,
                                    bg="#28a745", fg="white", font=("Segoe UI", 13, "bold"), width=35)
        self.btn_salvar.pack(pady=2)

        self.btn_voltar = tk.Button(buttons_frame, text="⬅️ Voltar (Seta Esq.)", command=self.item_anterior,
                                    bg="#17a2b8", fg="white", font=("Segoe UI", 11, "bold"), width=35)
        self.btn_voltar.pack(pady=2)

        self.btn_nao_legivel = tk.Button(buttons_frame, text="🚫 Falha na Imagem (NÃO LIDO)",
                                         command=self.marcar_como_falha, bg="#dc3545", fg="white", font=("Segoe UI", 10), width=40)
        self.btn_nao_legivel.pack(pady=2)

        # --- EVENTOS E ATALHOS ---
        self.root.bind("<Right>", self.atalho_proximo)
        self.root.bind("<Left>", self.atalho_anterior)
        self.root.bind("<Down>", lambda e: self.item_anterior())
        self.root.bind("<Up>", lambda e: self.processar_e_avancar())
        self.root.bind("<Tab>", self.atalho_focar_caixa)
        self.entry_placa.bind("<Return>", lambda e: self.processar_e_avancar())
        
        self.canvas.bind("<Button-1>", self.on_canvas_click) 
        self.canvas.bind("<Configure>", lambda e: self.atualizar_imagem_canvas())
        
        self.root.protocol("WM_DELETE_WINDOW", self.ao_fechar)
        self.atualizar_timer()
        self.root.after(100, self.iniciar_fluxo)

    # --- LÓGICA DE CLIQUE NO CANVAS ---
    def on_canvas_click(self, event):
        if self.img_cv_original is None: return
        c_x, c_y = self.canvas.canvasx(event.x), self.canvas.canvasy(event.y)
        w_c, h_c = self.canvas.winfo_width(), self.canvas.winfo_height()
        w_o, h_o = self.img_cv_original.shape[1], self.img_cv_original.shape[0]
        ratio = min(w_c/w_o, h_c/h_o)
        off_x, off_y = (w_c - w_o*ratio)/2, (h_c - h_o*ratio)/2
        
        real_x = int((c_x - off_x) / ratio)
        real_y = int((c_y - off_y) / ratio)

        largura_foco = 150 
        altura_foco = 70
        
        self.curr_x1 = real_x - (largura_foco // 2)
        self.curr_y1 = real_y - (altura_foco // 2)
        self.curr_x2 = real_x + (largura_foco // 2)
        self.curr_y2 = real_y + (altura_foco // 2)
        
        self.renderizar_recorte_foco()

    def renderizar_recorte_foco(self):
        if self.img_cv_original is None: return
        
        pad = 4 
        ry1 = max(0, self.curr_y1 - pad)
        ry2 = min(self.img_cv_original.shape[0], self.curr_y2 + pad)
        rx1 = max(0, self.curr_x1 - pad)
        rx2 = min(self.img_cv_original.shape[1], self.curr_x2 + pad)

        crop = self.img_cv_original[ry1:ry2, rx1:rx2]
        if crop.size == 0: return

        target_w, target_h = 320, 150
        crop_res = cv2.resize(crop, (target_w, target_h), interpolation=cv2.INTER_CUBIC)
        
        crop_rgb = cv2.cvtColor(crop_res, cv2.COLOR_BGR2RGB)
        self.tk_crop = ImageTk.PhotoImage(Image.fromarray(crop_rgb))
        self.label_recorte.config(image=self.tk_crop)

    def atalho_proximo(self, event):
        if self.root.focus_get() != self.entry_placa: self.processar_e_avancar()

    def atalho_anterior(self, event):
        if self.root.focus_get() != self.entry_placa: self.item_anterior()

    def atalho_focar_caixa(self, event):
        # Se o foco já está na caixa, tira o foco dela (para poder usar as setas)
        if self.root.focus_get() == self.entry_placa:
            self.root.focus_set()
        # Se não está na caixa, foca nela
        else:
            self.entry_placa.focus_set()
        return "break"

    def atualizar_imagem_canvas(self):
        if self.img_cv_original is None: return
        self.root.update_idletasks()
        w_c, h_c = self.canvas.winfo_width(), self.canvas.winfo_height()
        if w_c < 50: return
        
        img_pil = Image.fromarray(cv2.cvtColor(self.img_cv_original, cv2.COLOR_BGR2RGB))
        w_o, h_o = img_pil.size
        ratio = min(w_c/w_o, h_c/h_o)
        
        img_res = img_pil.resize((int(w_o*ratio), int(h_o*ratio)), Image.Resampling.LANCZOS)
        self.tk_image = ImageTk.PhotoImage(img_res)
        self.canvas.delete("all")
        self.canvas.create_image(w_c//2, h_c//2, image=self.tk_image, anchor="center")

    def carregar_item_atual(self):
        if self.index_atual < 0 or self.index_atual >= len(self.indices_para_validar): return
        self.linha_idx = self.indices_para_validar[self.index_atual]
        self.linha_atual = self.df.loc[self.linha_idx]
        nome = str(self.linha_atual.get(self.col_jpg, "")).strip()
        caminho = os.path.join(self.pasta_base, nome)
        if not os.path.exists(caminho): caminho = os.path.join(self.pasta_base, CONFERIDOS_FOLDER, nome)
        
        try:
            self.img_cv_original = cv2.imread(caminho)
            
            nome_json = str(self.linha_atual.get(self.col_json, "")).strip()
            caminho_json = os.path.join(self.pasta_base, nome_json)
            if not os.path.exists(caminho_json):
                caminho_json = os.path.join(self.pasta_base, CONFERIDOS_FOLDER, nome_json)

            if os.path.exists(caminho_json):
                with open(caminho_json, "r") as f:
                    data = json.load(f)
                    pos = data.get("platePos", [0, 0, 0, 0])
                    self.curr_x1, self.curr_y1, self.curr_x2, self.curr_y2 = pos
            
            self.renderizar_recorte_foco()
            
            self.placa_original = str(self.linha_atual.get(self.col_placa_lida, ""))
            existente = str(self.linha_atual.get(self.col_placa_vista, ""))
            self.placa_var.set(existente if existente and existente != "nan" else self.placa_original)
            
            self.contador_label.config(text=f"Validando: {self.index_atual + 1} de {len(self.indices_para_validar)}")
            self.atualizar_imagem_canvas()
            self.processando = False 
        except: pass

    # --- CÁLCULO DE SEMELHANÇA % ---
    def calcular_semelhanca_pct(self, original, nova):
        if nova == "NÃO LIDO": return 0.0
        if not original: return 0.0
        o = str(original).strip().upper()
        n = str(nova).strip().upper()
        matches = 0
        limit = min(len(o), len(n))
        for i in range(limit):
            if o[i] == n[i]: matches += 1
        return (matches / 7.0) * 100.0

    def auto_save(self):
        """Salva o progresso em background para evitar perda de dados (Gera XLSX e CSV)"""
        try:
            if self.caminho_arquivo.lower().endswith('.xlsx'):
                # Salva o Excel
                self.df.to_excel(self.caminho_arquivo, index=False, sheet_name=NOME_DA_ABA, engine='openpyxl')
                # Gera também o arquivo CSV com o mesmo nome
                caminho_csv = self.caminho_arquivo.lower().replace('.xlsx', '.csv')
                self.df.to_csv(caminho_csv, sep=';', index=False, encoding='utf-8')
            else:
                self.df.to_csv(self.caminho_arquivo, sep=';', index=False, encoding='utf-8')
        except:
            pass

    def processar_e_avancar(self):
        if self.processando: return 
        val = self.placa_var.get().strip().upper()
        
        if len(val) != 7 and val != "NÃO LIDO": 
             messagebox.showwarning("Inválido", "A placa deve ter 7 caracteres ou ser 'NÃO LIDO'.")
             return

        self.processando = True 
        
        self.df.loc[self.linha_idx, self.col_placa_vista] = val
        
        placa_lida = self.df.loc[self.linha_idx, self.col_placa_lida]
        semelhanca = self.calcular_semelhanca_pct(placa_lida, val)
        
        if semelhanca == 100:
            semelhanca_str = "100%"
        else:
            semelhanca_str = f"{semelhanca:.2f}".replace('.', ',') + "%"
            
        self.df.loc[self.linha_idx, self.col_semelhanca] = semelhanca_str

        # --- AUTO-SAVE A CADA 20 PLACAS ---
        if self.index_atual > 0 and self.index_atual % 20 == 0:
            self.auto_save()

        self.mover_arquivos()
        self.proximo_item()

    def mover_arquivos(self):
        try:
            # 1. Garante que a pasta de conferidos exista
            pasta_conferidos = os.path.join(self.pasta_base, CONFERIDOS_FOLDER)
            os.makedirs(pasta_conferidos, exist_ok=True)

            # 2. Move o JSON e o JPG da placa atual
            for col in [self.col_json, self.col_jpg]:
                nome_arquivo = str(self.linha_atual.get(col)).strip()
                
                # Só tenta mover se houver um nome válido
                if nome_arquivo and nome_arquivo.lower() != "nan":
                    origem = os.path.join(self.pasta_base, nome_arquivo)
                    destino = os.path.join(pasta_conferidos, nome_arquivo)
                    
                    # Se o arquivo ainda estiver na pasta base, joga para a de conferidos
                    if os.path.exists(origem): 
                        shutil.move(origem, destino)
                        
        except Exception as e: 
            print(f"Erro ao mover arquivos: {e}")

    def carregar_dados(self):
        try:
            if self.caminho_arquivo.lower().endswith('.xlsx'):
                try:
                    # Tenta abrir com o nome da aba configurado
                    self.df = pd.read_excel(self.caminho_arquivo, sheet_name=NOME_DA_ABA)
                except ValueError:
                    # Se não achar o nome da aba (como aconteceu agora), abre a primeira aba que existir
                    self.df = pd.read_excel(self.caminho_arquivo)
            else:
                self.df = pd.read_csv(self.caminho_arquivo, sep=';', encoding='utf-8')

            if self.col_semelhanca not in self.df.columns:
                self.df[self.col_semelhanca] = ""

            p = self.df[self.col_placa_vista].isna() | (self.df[self.col_placa_vista].astype(str).str.strip() == "")
            self.indices_para_validar = self.df[p].index.tolist()
            
            # Se não houver mais nada para validar, avisa e retorna falso
            if not self.indices_para_validar:
                messagebox.showinfo("Fim", "Todas as placas já foram validadas!")
                self.root.destroy()
                return False
                
            return True
            
        except Exception as e:
            print(f"Erro ao carregar dados: {e}")
            return False

    def proximo_item(self):
        self.index_atual += 1
        if self.index_atual >= len(self.indices_para_validar): self.ao_fechar()
        else: self.carregar_item_atual()

    def item_anterior(self):
        if self.index_atual > 0: self.index_atual -= 1; self.carregar_item_atual()

    def marcar_como_falha(self): 
        self.placa_var.set("NÃO LIDO")
        self.processar_e_avancar()

    # --- NOVO: LOG DE TEMPO EM ARQUIVO SEPARADO ---
    def registrar_log_tempo(self):
        """Salva o tempo da sessão em um segundo CSV (simulando nova aba)"""
        tempo_sessao = time.time() - self.inicio_sessao
        m, s = divmod(int(tempo_sessao), 60)
        tempo_formatado = f"{m:02d}:{s:02d}"
        
        data_atual = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        
        # Cria ou carrega o arquivo de tempo
        if os.path.exists(self.caminho_log_tempo):
            df_tempo = pd.read_csv(self.caminho_log_tempo, sep=';')
        else:
            df_tempo = pd.DataFrame(columns=["Data_Sessao", "Duracao_Segundos", "Duracao_Formatada"])
            
        # Adiciona nova linha
        nova_linha = {
            "Data_Sessao": data_atual,
            "Duracao_Segundos": int(tempo_sessao),
            "Duracao_Formatada": tempo_formatado
        }
        df_tempo = pd.concat([df_tempo, pd.DataFrame([nova_linha])], ignore_index=True)
        
        try:
            df_tempo.to_csv(self.caminho_log_tempo, sep=';', index=False)
            print(f"Tempo registrado em: {self.caminho_log_tempo}")
        except Exception as e:
            print(f"Erro ao salvar log de tempo: {e}")

    def ao_fechar(self):
        """Salva as alterações e Registra Tempo"""
        if self.df is not None:
            try:
                self.registrar_log_tempo()

                if self.caminho_arquivo.lower().endswith('.xlsx'):
                    # Salva o Excel
                    self.df.to_excel(self.caminho_arquivo, index=False, sheet_name=NOME_DA_ABA, engine='openpyxl')
                    # Atualiza o CSV final
                    caminho_csv = self.caminho_arquivo.lower().replace('.xlsx', '.csv')
                    self.df.to_csv(caminho_csv, sep=';', index=False, encoding='utf-8')
                else:
                    self.df.to_csv(self.caminho_arquivo, sep=';', index=False, encoding='utf-8')
                
                print("Salvamento (XLSX e CSV) realizado com sucesso.")
                
            except PermissionError:
                messagebox.showerror("ERRO AO SALVAR", 
                                     "O arquivo Excel/CSV está aberto!\n\n"
                                     "Feche o arquivo e tente fechar o programa novamente.")
                return 
            except Exception as e:
                messagebox.showerror("Erro Crítico", f"Erro ao salvar: {e}")
                return

        self.root.destroy()

    def atualizar_timer(self):
        d = int(time.time() - self.inicio_sessao)
        m, s = divmod(d, 60)
        self.timer_label.config(text=f"{m:02d}:{s:02d}")
        self.root.after(1000, self.atualizar_timer)

    def iniciar_fluxo(self):
        if self.carregar_dados(): self.proximo_item()

    def _criar_labels_placa(self, parent, texto, row):
        tk.Label(parent, text=texto, bg="#2c2c2c", fg="gray", font=("Segoe UI", 10)).grid(row=row, column=0, padx=10, sticky="e")
        labels = []
        for i in range(7):
            lbl = tk.Label(parent, text="", width=2, font=("Courier New", 24, "bold"), bg="#333", fg="white", bd=1, relief="solid")
            lbl.grid(row=row, column=i+1, padx=3, pady=3); labels.append(lbl)
        return labels

    def atualizar_display_caracteres(self, *args):
        o = getattr(self, "placa_original", "").upper().ljust(7)
        e = self.placa_var.get().upper().ljust(7)
        for i in range(7):
            self.labels_originais[i].config(text=o[i])
            self.labels_editados[i].config(text=e[i])
            self.labels_editados[i].config(bg="#006400" if o[i] == e[i] and o[i] != " " else "#8B0000")