import os
import shutil
import sqlite3
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox
import tkinter as tk
from tkinter import ttk

try:
    from PIL import Image, ImageDraw, ImageFont, ImageTk
except Exception:
    Image = ImageDraw = ImageFont = ImageTk = None

try:
    import qrcode
except Exception:
    qrcode = None

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas as pdf_canvas
    from reportlab.lib.units import cm
except Exception:
    pdf_canvas = None
    A4 = None
    cm = 28.35

# Auto Fácil DF
# Sistema de controle de veículos, clientes, contratos e boletos
# Login de teste: admin / 1234 ou cliente / 1234

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "auto_facil.db"
ASSETS_DIR = BASE_DIR / "assets_auto_facil"
CARROS_DIR = ASSETS_DIR / "carros"
BOLETOS_DIR = BASE_DIR / "boletos_gerados"
QRCODES_DIR = BASE_DIR / "qrcodes_gerados"

for pasta in [ASSETS_DIR, CARROS_DIR, BOLETOS_DIR, QRCODES_DIR]:
    pasta.mkdir(exist_ok=True)

# Paleta de cores pra usar
SCARLET = "#F5332C"
BLACK = "#000000"
CREME = "#CCCB89"

APP_BG = CREME
DARK = BLACK
DARK_2 = "#151515"
PRIMARY = SCARLET
SUCCESS = "#2f6f3e"
DANGER = SCARLET
WARNING = "#b98500"
TEXT = BLACK
MUTED = "#3d3d33"
WHITE = "#f4f3da"


# =========================================================
# BANCO DE DADINHOS KKKKK
# =========================================================
class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.cur = self.conn.cursor()
        self.criar_tabelas()
        self.seed_inicial()
        self.garantir_imagens_carros()

    def criar_tabelas(self):
        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS clientes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                telefone TEXT,
                cpf TEXT UNIQUE NOT NULL,
                usuario TEXT UNIQUE,
                senha TEXT DEFAULT '1234',
                criado_em TEXT NOT NULL
            )
        """)

        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS carros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                modelo TEXT NOT NULL,
                ano INTEGER NOT NULL,
                valor REAL NOT NULL,
                km TEXT DEFAULT '0',
                estado TEXT DEFAULT 'Usado',
                historico TEXT DEFAULT 'Nenhum',
                imagem TEXT,
                status TEXT DEFAULT 'Disponível',
                criado_em TEXT NOT NULL
            )
        """)

        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS vendas (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                contrato TEXT UNIQUE NOT NULL,
                cliente_id INTEGER NOT NULL,
                carro_id INTEGER NOT NULL,
                forma_pagamento TEXT NOT NULL,
                parcelas INTEGER DEFAULT 1,
                valor_total REAL NOT NULL,
                valor_entrada REAL DEFAULT 0,
                valor_parcela REAL DEFAULT 0,
                status TEXT DEFAULT 'Aberto',
                data_venda TEXT NOT NULL,
                FOREIGN KEY(cliente_id) REFERENCES clientes(id),
                FOREIGN KEY(carro_id) REFERENCES carros(id)
            )
        """)

        self.cur.execute("""
            CREATE TABLE IF NOT EXISTS boletos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                venda_id INTEGER NOT NULL,
                numero_boleto TEXT UNIQUE NOT NULL,
                vencimento TEXT NOT NULL,
                valor REAL NOT NULL,
                caminho_pdf TEXT,
                caminho_qrcode TEXT,
                criado_em TEXT NOT NULL,
                FOREIGN KEY(venda_id) REFERENCES vendas(id)
            )
        """)
        self.conn.commit()

    def seed_inicial(self):
        self.cur.execute("SELECT COUNT(*) AS total FROM carros")
        if self.cur.fetchone()["total"] == 0:
            carros = [
                ("Gol", 2020, 35000, "45.000", "Usado", "Revisado e pronto para venda"),
                ("Civic", 2019, 75000, "60.000", "Usado", "Troca de embreagem feita"),
                ("Onix", 2021, 50000, "0", "Novo", "Nenhum"),
                ("Corolla", 2018, 80000, "70.000", "Usado", "Revisões em dia"),
                ("HB20", 2022, 55000, "0", "Novo", "Nenhum"),
                ("Fiesta", 2017, 30000, "90.000", "Usado", "Suspensão revisada"),
            ]
            for modelo, ano, valor, km, estado, historico in carros:
                imagem = criar_placeholder_carro(modelo)
                self.cur.execute("""
                    INSERT INTO carros (modelo, ano, valor, km, estado, historico, imagem, criado_em)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (modelo, ano, valor, km, estado, historico, str(imagem), agora()))

        self.cur.execute("SELECT COUNT(*) AS total FROM clientes")
        if self.cur.fetchone()["total"] == 0:
            self.cur.execute("""
                INSERT INTO clientes (nome, telefone, cpf, usuario, senha, criado_em)
                VALUES (?, ?, ?, ?, ?, ?)
            """, ("Cliente Exemplo", "61999999999", "00000000000", "cliente", "1234", agora()))
        self.conn.commit()

    def garantir_imagens_carros(self):
        """Garante que todos os carros tenham uma imagem local na pasta assets_auto_facil/carros."""
        carros = self.query("SELECT id, modelo, imagem FROM carros")
        for carro in carros:
            img = carro["imagem"]
            if not img or not Path(str(img)).exists() or "placeholder" in str(img).lower():
                novo = str(criar_placeholder_carro(carro["modelo"]))
                self.cur.execute("UPDATE carros SET imagem=? WHERE id=?", (novo, carro["id"]))
        self.conn.commit()

    def query(self, sql, params=()):
        self.cur.execute(sql, params)
        return self.cur.fetchall()

    def one(self, sql, params=()):
        self.cur.execute(sql, params)
        return self.cur.fetchone()

    def execute(self, sql, params=()):
        self.cur.execute(sql, params)
        self.conn.commit()
        return self.cur.lastrowid


# =========================================================
# FUNÇÕES GERAIS PRO MENUZINHO E DEMAIS
# =========================================================
def agora():
    return datetime.now().strftime("%d/%m/%Y %H:%M")


def dinheiro(valor):
    try:
        return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "R$ 0,00"


def limpar_numero(texto):
    return "".join(ch for ch in str(texto) if ch.isdigit())


def cpf_valido(cpf):
    numeros = limpar_numero(cpf)
    return len(numeros) == 11 and numeros != numeros[0] * 11


def telefone_valido(telefone):
    if not telefone:
        return True
    numeros = limpar_numero(telefone)
    return 10 <= len(numeros) <= 11


def numero_float(texto):
    texto = str(texto).strip().replace("R$", "").replace(" ", "")
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    return float(texto)


def criar_numero(prefixo, tabela, coluna, db):
    while True:
        numero = f"{prefixo}{datetime.now().strftime('%Y%m%d%H%M%S')}{os.urandom(2).hex().upper()}"
        existe = db.one(f"SELECT {coluna} FROM {tabela} WHERE {coluna}=?", (numero,))
        if not existe:
            return numero


def criar_placeholder_carro(modelo):
    """Cria uma imagem estilizada do carro usando a paleta Scarlet, Black e Creme."""
    nome = modelo.lower().replace(" ", "_").replace("/", "_")
    caminho = CARROS_DIR / f"{nome}_auto_facil.png"
    if caminho.exists():
        return caminho
    if Image is None:
        return ""

    img = Image.new("RGB", (720, 440), CREME)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 720, 440), fill=CREME)
    draw.rectangle((0, 0, 720, 78), fill=BLACK)
    draw.rectangle((0, 78, 720, 91), fill=SCARLET)
    draw.rectangle((28, 115, 692, 360), outline=BLACK, width=3)
    draw.ellipse((130, 318, 590, 385), fill="#8f8e62")
    draw.rounded_rectangle((105, 190, 615, 305), radius=42, fill=SCARLET, outline=BLACK, width=5)
    draw.polygon([(210, 190), (295, 125), (445, 125), (535, 190)], fill=SCARLET, outline=BLACK)
    draw.line((210, 190, 295, 125, 445, 125, 535, 190), fill=BLACK, width=5)
    draw.polygon([(302, 139), (233, 190), (360, 190), (360, 139)], fill="#111111", outline=CREME)
    draw.polygon([(374, 139), (374, 190), (512, 190), (438, 139)], fill="#111111", outline=CREME)
    draw.rectangle((132, 245, 178, 263), fill=CREME, outline=BLACK)
    draw.rectangle((550, 242, 604, 262), fill="#ffe9a6", outline=BLACK)
    draw.line((362, 133, 362, 302), fill=BLACK, width=3)
    for x in (220, 500):
        draw.ellipse((x-58, 253, x+58, 369), fill=BLACK)
        draw.ellipse((x-30, 281, x+30, 341), fill=CREME)
        draw.ellipse((x-13, 298, x+13, 324), fill=BLACK)
    try:
        fonte_titulo = ImageFont.truetype("DejaVuSans-Bold.ttf", 42)
        fonte_info = ImageFont.truetype("DejaVuSans-Bold.ttf", 20)
    except Exception:
        fonte_titulo = None
        fonte_info = None
    draw.text((42, 22), "AUTO FÁCIL DF", fill=CREME, font=fonte_info)
    draw.text((360, 400), modelo.upper(), fill=BLACK, anchor="mm", font=fonte_titulo)
    img.save(caminho)
    return caminho

def copiar_imagem_para_assets(caminho_origem, modelo):
    if not caminho_origem:
        return str(criar_placeholder_carro(modelo))
    origem = Path(caminho_origem)
    if not origem.exists():
        return str(criar_placeholder_carro(modelo))
    destino = CARROS_DIR / f"{modelo.lower().replace(' ', '_')}{origem.suffix.lower()}"
    shutil.copyfile(origem, destino)
    return str(destino)


def abrir_arquivo(caminho):
    if not caminho:
        messagebox.showerror("Erro", "Arquivo não encontrado.")
        return
    path = Path(caminho)
    if not path.exists():
        messagebox.showerror("Erro", "Arquivo não encontrado.")
        return
    try:
        os.startfile(path)  # Windows
    except Exception:
        webbrowser.open(path.as_uri())


def criar_qrcode_pix(texto, nome_arquivo):
    caminho = QRCODES_DIR / nome_arquivo
    if qrcode is None:
        return ""
    img = qrcode.make(texto)
    img.save(caminho)
    return str(caminho)


def gerar_pdf_boleto(cliente, carro, venda, numero_boleto, vencimento, valor, qr_path):
    caminho = BOLETOS_DIR / f"boleto_{numero_boleto}.pdf"
    if pdf_canvas is None:
        with open(caminho.with_suffix(".txt"), "w", encoding="utf-8") as f:
            f.write(f"BOLETO AUTO FÁCIL DF\nNúmero: {numero_boleto}\nCliente: {cliente['nome']}\nValor: {dinheiro(valor)}")
        return str(caminho.with_suffix(".txt"))

    c = pdf_canvas.Canvas(str(caminho), pagesize=A4)
    largura, altura = A4

    c.setFont("Helvetica-Bold", 20)
    c.drawString(2 * cm, altura - 2 * cm, "AUTO FÁCIL DF")
    c.setFont("Helvetica", 11)
    c.drawString(2 * cm, altura - 2.8 * cm, "Boleto simples para impressão / pagamento interno")

    c.line(2 * cm, altura - 3.3 * cm, largura - 2 * cm, altura - 3.3 * cm)

    y = altura - 4.5 * cm
    linhas = [
        ("Número do boleto", numero_boleto),
        ("Contrato", venda["contrato"]),
        ("Cliente", cliente["nome"]),
        ("CPF", cliente["cpf"]),
        ("Telefone", cliente["telefone"] or "Não informado"),
        ("Veículo", f"{carro['modelo']} - {carro['ano']}"),
        ("Forma de pagamento", venda["forma_pagamento"]),
        ("Parcelas", str(venda["parcelas"])),
        ("Valor", dinheiro(valor)),
        ("Vencimento", vencimento),
    ]
    for rotulo, dado in linhas:
        c.setFont("Helvetica-Bold", 11)
        c.drawString(2 * cm, y, f"{rotulo}:")
        c.setFont("Helvetica", 11)
        c.drawString(7 * cm, y, str(dado))
        y -= 0.75 * cm

    c.setFont("Helvetica-Bold", 12)
    c.drawString(2 * cm, y - 0.4 * cm, "Linha digitável fictícia:")
    c.setFont("Courier", 12)
    linha = f"34191.79001 01043.510047 {limpar_numero(numero_boleto)[-10:]} 1 {datetime.now().strftime('%j')}000{int(float(valor)):06d}"
    c.drawString(2 * cm, y - 1.1 * cm, linha)

    c.setFont("Helvetica-Bold", 12)
    c.drawString(2 * cm, y - 2.2 * cm, "QR Code PIX fictício / demonstração:")
    if qr_path and Path(qr_path).exists():
        c.drawImage(qr_path, 2 * cm, y - 7.5 * cm, width=5 * cm, height=5 * cm)

    c.setFont("Helvetica", 9)
    c.drawString(2 * cm, 2 * cm, "Observação: este boleto é demonstrativo para projeto escolar/faculdade. Integração bancária real exige API de banco/PSP.")
    c.save()
    return str(caminho)


# =========================================================
# WIDGETS E TELAS DO SISTEMA PRA FICAR BONTINHO BB
# =========================================================
class Campo(ttk.Frame):
    def __init__(self, master, label, show=None):
        super().__init__(master)
        ttk.Label(self, text=label).pack(anchor="w")
        self.entry = ttk.Entry(self, show=show)
        self.entry.pack(fill="x", pady=(3, 8))

    def get(self):
        return self.entry.get().strip()

    def set(self, texto):
        self.entry.delete(0, tk.END)
        self.entry.insert(0, texto)


class AutoFacilApp:
    def __init__(self):
        self.db = Database(DB_PATH)
        self.usuario_logado = None
        self.tipo_usuario = None
        self.cliente_logado_id = None
        self.imagens_cache = []
        self.root = tk.Tk()
        self.root.title("Auto Fácil DF")
        self.root.geometry("1280x720")
        self.root.minsize(1050, 650)
        self.configurar_estilo()
        self.tela_login()
        self.root.mainloop()

    def configurar_estilo(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background=APP_BG)
        style.configure("Card.TFrame", background=WHITE, relief="flat")
        style.configure("TLabel", background=APP_BG, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 24, "bold"), background=APP_BG, foreground=TEXT)
        style.configure("Sub.TLabel", font=("Segoe UI", 11), background=APP_BG, foreground=MUTED)
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8)
        style.configure("Treeview", rowheight=28, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"))

    def limpar_root(self):
        for w in self.root.winfo_children():
            w.destroy()

    # LOGIN
    def tela_login(self):
        self.limpar_root()
        self.root.configure(bg=APP_BG)
        wrap = ttk.Frame(self.root)
        wrap.place(relx=0.5, rely=0.5, anchor="center")

        card = tk.Frame(wrap, bg=WHITE, bd=0, highlightthickness=1, highlightbackground=BLACK)
        card.pack(ipadx=45, ipady=35)

        tk.Label(card, text="AUTO FÁCIL DF", bg=WHITE, fg=DANGER, font=("Segoe UI", 30, "bold")).pack(pady=(0, 8))
        tk.Label(card, text="Sistema de veículos, clientes, contratos e boleto", bg=WHITE, fg=MUTED, font=("Segoe UI", 11)).pack(pady=(0, 25))

        self.login_usuario = Campo(card, "Usuário")
        self.login_usuario.pack(fill="x")
        self.login_senha = Campo(card, "Senha", show="*")
        self.login_senha.pack(fill="x")

        self.login_usuario.set("admin")
        self.login_senha.set("1234")

        ttk.Button(card, text="Entrar", command=self.verificar_login).pack(fill="x", pady=10)
        tk.Label(card, text=" *SO PRA LEMBRAR* Funcionário: admin / 1234   |   Cliente: cliente / 1234", bg=WHITE, fg=MUTED, font=("Segoe UI", 9)).pack(pady=(10, 0))

    def verificar_login(self):
        usuario = self.login_usuario.get()
        senha = self.login_senha.get()
        if usuario == "admin" and senha == "1234":
            self.usuario_logado = "Administrador"
            self.tipo_usuario = "funcionario"
            self.cliente_logado_id = None
            self.tela_sistema()
            return
        cliente = self.db.one("SELECT * FROM clientes WHERE usuario=? AND senha=?", (usuario, senha))
        if cliente:
            self.usuario_logado = cliente["nome"]
            self.tipo_usuario = "cliente"
            self.cliente_logado_id = cliente["id"]
            self.tela_sistema()
            return
        messagebox.showerror("Erro", "Usuário ou senha incorretos.")

    # ESTRUTURA PRINCIPAL
    def tela_sistema(self):
        self.limpar_root()
        self.root.configure(bg=APP_BG)
        self.menu = tk.Frame(self.root, bg=DARK, width=240)
        self.menu.pack(side="left", fill="y")
        self.conteudo = ttk.Frame(self.root)
        self.conteudo.pack(side="right", fill="both", expand=True)

        tk.Label(self.menu, text="AUTO FÁCIL\nDF", bg=DARK, fg=WHITE, font=("Segoe UI", 22, "bold"), justify="left").pack(anchor="w", padx=22, pady=(25, 10))
        tk.Label(self.menu, text=f"Olá, {self.usuario_logado}", bg=DARK, fg="#cbd5e1", font=("Segoe UI", 10)).pack(anchor="w", padx=22, pady=(0, 25))

        self.botao_menu("🏠 Painel", self.pagina_inicial)
        self.botao_menu("🚗 Carros", self.tela_carros)
        if self.tipo_usuario == "funcionario":
            self.botao_menu("👥 Clientes", self.tela_clientes)
            self.botao_menu("📋 Contratos", self.tela_contratos)
            self.botao_menu("📊 Relatórios", self.tela_relatorios)
        else:
            self.botao_menu("📋 Meus contratos", self.tela_contratos)
        tk.Button(self.menu, text="🚪 Sair", command=self.tela_login, bg=DANGER, fg=WHITE, bd=0, font=("Segoe UI", 11, "bold"), pady=12).pack(side="bottom", fill="x", padx=18, pady=20)
        self.pagina_inicial()

    def botao_menu(self, texto, comando):
        tk.Button(self.menu, text=texto, command=comando, bg=DARK_2, fg=WHITE, activebackground=PRIMARY, activeforeground=WHITE, bd=0, anchor="w", font=("Segoe UI", 11, "bold"), padx=18, pady=13).pack(fill="x", padx=18, pady=5)

    def limpar_conteudo(self):
        for w in self.conteudo.winfo_children():
            w.destroy()
        self.imagens_cache.clear()

    def titulo(self, texto, subtitulo=""):
        ttk.Label(self.conteudo, text=texto, style="Title.TLabel").pack(anchor="w", padx=30, pady=(25, 2))
        if subtitulo:
            ttk.Label(self.conteudo, text=subtitulo, style="Sub.TLabel").pack(anchor="w", padx=30, pady=(0, 18))

    def pagina_inicial(self):
        self.limpar_conteudo()
        self.titulo("Painel Principal", "Resumo do sistema Auto Fácil DF")
        cards = ttk.Frame(self.conteudo)
        cards.pack(fill="x", padx=30, pady=15)
        total_clientes = self.db.one("SELECT COUNT(*) total FROM clientes")["total"]
        total_carros = self.db.one("SELECT COUNT(*) total FROM carros")["total"]
        total_contratos = self.db.one("SELECT COUNT(*) total FROM vendas")["total"]
        abertos = self.db.one("SELECT COUNT(*) total FROM vendas WHERE status='Aberto'")["total"]
        for i, (nome, valor) in enumerate([("Clientes", total_clientes), ("Carros", total_carros), ("Contratos", total_contratos), ("Abertos", abertos)]):
            card = tk.Frame(cards, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
            card.grid(row=0, column=i, sticky="nsew", padx=8, ipady=18)
            cards.columnconfigure(i, weight=1)
            tk.Label(card, text=str(valor), bg=WHITE, fg=PRIMARY, font=("Segoe UI", 28, "bold")).pack()
            tk.Label(card, text=nome, bg=WHITE, fg=MUTED, font=("Segoe UI", 11)).pack()

        info = tk.Frame(self.conteudo, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
        info.pack(fill="both", expand=True, padx=30, pady=20)
        texto = "  OPA tudo bom ADM e cliente! esse sistema é para controle de vendas de veículos, cadastro de clientes e geração de contratos com boleto e QR Code, melhorias mais pra frente - Gerard ."
        tk.Label(info, text=texto, bg=WHITE, fg=TEXT, font=("Segoe UI", 14), justify="left").pack(anchor="w", padx=25, pady=25)

    # CLIENTES
    def tela_clientes(self):
        self.limpar_conteudo()
        self.titulo("Clientes", "Cadastre, pesquise, edite e exclua clientes")
        topo = ttk.Frame(self.conteudo)
        topo.pack(fill="x", padx=30)
        ttk.Button(topo, text="+ Novo cliente", command=self.janela_cliente).pack(side="left")
        ttk.Button(topo, text="Atualizar", command=self.tela_clientes).pack(side="left", padx=8)

        busca_var = tk.StringVar()
        ttk.Label(topo, text="Buscar:").pack(side="left", padx=(18, 5))
        ttk.Entry(topo, textvariable=busca_var, width=35).pack(side="left")

        cols = ("id", "nome", "telefone", "cpf", "usuario")
        tree = ttk.Treeview(self.conteudo, columns=cols, show="headings")
        for col, txt, largura in [("id", "ID", 60), ("nome", "Nome", 260), ("telefone", "Telefone", 150), ("cpf", "CPF", 150), ("usuario", "Usuário", 150)]:
            tree.heading(col, text=txt)
            tree.column(col, width=largura)
        tree.pack(fill="both", expand=True, padx=30, pady=15)
        def carregar_clientes():
            for item in tree.get_children():
                tree.delete(item)
            termo = busca_var.get().strip()
            if termo:
                clientes = self.db.query("""
                    SELECT * FROM clientes
                    WHERE nome LIKE ? OR cpf LIKE ? OR telefone LIKE ?
                    ORDER BY nome
                """, (f"%{termo}%", f"%{limpar_numero(termo)}%", f"%{termo}%"))
            else:
                clientes = self.db.query("SELECT * FROM clientes ORDER BY nome")
            for c in clientes:
                tree.insert("", "end", values=(c["id"], c["nome"], c["telefone"], c["cpf"], c["usuario"] or ""))

        busca_var.trace_add("write", lambda *args: carregar_clientes())
        carregar_clientes()

        acoes = ttk.Frame(self.conteudo)
        acoes.pack(fill="x", padx=30, pady=(0, 20))
        ttk.Button(acoes, text="Editar selecionado", command=lambda: self.editar_cliente_tree(tree)).pack(side="left")
        ttk.Button(acoes, text="Excluir selecionado", command=lambda: self.excluir_cliente_tree(tree)).pack(side="left", padx=8)

    def janela_cliente(self, cliente=None):
        jan = tk.Toplevel(self.root)
        jan.title("Cliente")
        jan.geometry("430x470")
        jan.configure(bg=APP_BG)
        frame = ttk.Frame(jan)
        frame.pack(fill="both", expand=True, padx=22, pady=22)
        nome = Campo(frame, "Nome completo")
        tel = Campo(frame, "Telefone")
        cpf = Campo(frame, "CPF")
        usuario = Campo(frame, "Usuário de login")
        senha = Campo(frame, "Senha")
        for campo in [nome, tel, cpf, usuario, senha]:
            campo.pack(fill="x")
        senha.set("1234")
        if cliente:
            nome.set(cliente["nome"]); tel.set(cliente["telefone"] or ""); cpf.set(cliente["cpf"]); usuario.set(cliente["usuario"] or ""); senha.set(cliente["senha"] or "1234")

        def salvar():
            nome_cliente = nome.get()
            telefone_cliente = tel.get()
            cpf_cliente = limpar_numero(cpf.get())
            usuario_cliente = usuario.get() or None
            senha_cliente = senha.get() or "1234"

            if not nome_cliente or not cpf_cliente:
                messagebox.showerror("Erro", "Nome e CPF são obrigatórios.")
                return
            if not cpf_valido(cpf_cliente):
                messagebox.showerror("Erro", "CPF inválido. Digite 11 números.")
                return
            if not telefone_valido(telefone_cliente):
                messagebox.showerror("Erro", "Telefone inválido. Use DDD + número.")
                return
            try:
                if cliente:
                    self.db.execute("UPDATE clientes SET nome=?, telefone=?, cpf=?, usuario=?, senha=? WHERE id=?", (nome_cliente, telefone_cliente, cpf_cliente, usuario_cliente, senha_cliente, cliente["id"]))
                else:
                    self.db.execute("INSERT INTO clientes (nome, telefone, cpf, usuario, senha, criado_em) VALUES (?, ?, ?, ?, ?, ?)", (nome_cliente, telefone_cliente, cpf_cliente, usuario_cliente, senha_cliente, agora()))
                messagebox.showinfo("Sucesso", "Cliente salvo.")
                jan.destroy()
                self.tela_clientes()
            except sqlite3.IntegrityError:
                messagebox.showerror("Erro", "CPF ou usuário já cadastrado.")
        ttk.Button(frame, text="Salvar", command=salvar).pack(fill="x", pady=12)

    def editar_cliente_tree(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um cliente.")
            return
        cliente_id = tree.item(item, "values")[0]
        cliente = self.db.one("SELECT * FROM clientes WHERE id=?", (cliente_id,))
        self.janela_cliente(cliente)

    def excluir_cliente_tree(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um cliente.")
            return
        cliente_id = tree.item(item, "values")[0]
        if messagebox.askyesno("Confirmar", "Deseja excluir este cliente? Os contratos ligados a ele também serão removidos."):
            self.db.execute("DELETE FROM vendas WHERE cliente_id=?", (cliente_id,))
            self.db.execute("DELETE FROM clientes WHERE id=?", (cliente_id,))
            messagebox.showinfo("Sucesso", "Cliente removido.")
            self.tela_clientes()

    # CARROS
    def tela_carros(self):
        self.limpar_conteudo()
        self.titulo("Carros", "Catálogo com imagens, compra, financiamento, boleto e QR Code")
        topo = ttk.Frame(self.conteudo)
        topo.pack(fill="x", padx=30)
        if self.tipo_usuario == "funcionario":
            ttk.Button(topo, text="+ Novo carro", command=self.janela_carro).pack(side="left")
        ttk.Button(topo, text="Atualizar", command=self.tela_carros).pack(side="left", padx=8)
        filtro_var = tk.StringVar()
        ttk.Label(topo, text="Buscar carro:").pack(side="left", padx=(18, 5))
        ttk.Entry(topo, textvariable=filtro_var, width=30).pack(side="left")

        canvas = tk.Canvas(self.conteudo, bg=APP_BG, highlightthickness=0)
        sb = ttk.Scrollbar(self.conteudo, orient="vertical", command=canvas.yview)
        frame = ttk.Frame(canvas)
        frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=frame, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(30, 0), pady=15)
        sb.pack(side="right", fill="y", pady=15)

        def carregar_carros():
            for widget in frame.winfo_children():
                widget.destroy()
            termo = filtro_var.get().strip()
            if termo:
                carros = self.db.query("""
                    SELECT * FROM carros
                    WHERE modelo LIKE ? OR estado LIKE ? OR status LIKE ?
                    ORDER BY id DESC
                """, (f"%{termo}%", f"%{termo}%", f"%{termo}%"))
            else:
                carros = self.db.query("SELECT * FROM carros ORDER BY id DESC")
            if not carros:
                ttk.Label(frame, text="Nenhum carro encontrado.").grid(row=0, column=0, padx=20, pady=20)
            for i, carro in enumerate(carros):
                self.card_carro(frame, carro, i)

        filtro_var.trace_add("write", lambda *args: carregar_carros())
        carregar_carros()

    def carregar_photo(self, caminho, tamanho=(240, 150)):
        if Image is None:
            return None
        path = Path(caminho) if caminho else None
        if not path or not path.exists():
            path = criar_placeholder_carro("Carro")
        img = Image.open(path).convert("RGB")
        img.thumbnail(tamanho)
        fundo = Image.new("RGB", tamanho, CREME)
        x = (tamanho[0] - img.width) // 2
        y = (tamanho[1] - img.height) // 2
        fundo.paste(img, (x, y))
        photo = ImageTk.PhotoImage(fundo)
        self.imagens_cache.append(photo)
        return photo

    def card_carro(self, parent, carro, i):
        card = tk.Frame(parent, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
        card.grid(row=i // 3, column=i % 3, padx=10, pady=10, sticky="n")
        photo = self.carregar_photo(carro["imagem"])
        if photo:
            tk.Label(card, image=photo, bg=WHITE).pack(padx=12, pady=(12, 8))
        tk.Label(card, text=f"{carro['modelo']} {carro['ano']}", bg=WHITE, fg=TEXT, font=("Segoe UI", 15, "bold")).pack()
        tk.Label(card, text=dinheiro(carro["valor"]), bg=WHITE, fg=SUCCESS, font=("Segoe UI", 13, "bold")).pack(pady=3)
        tk.Label(card, text=f"{carro['estado']} • KM {carro['km']} • {carro['status']}", bg=WHITE, fg=MUTED, font=("Segoe UI", 9)).pack(pady=(0, 8))
        ttk.Button(card, text="Detalhes", command=lambda c=carro: self.detalhes_carro(c)).pack(fill="x", padx=12, pady=4)
        ttk.Button(card, text="Comprar / Financiar", command=lambda c=carro: self.janela_compra(c)).pack(fill="x", padx=12, pady=4)
        if self.tipo_usuario == "funcionario":
            ttk.Button(card, text="Editar", command=lambda c=carro: self.janela_carro(c)).pack(fill="x", padx=12, pady=(4, 12))
        else:
            tk.Frame(card, bg=WHITE, height=12).pack()

    def janela_carro(self, carro=None):
        jan = tk.Toplevel(self.root)
        jan.title("Carro")
        jan.geometry("480x570")
        jan.configure(bg=APP_BG)
        frame = ttk.Frame(jan)
        frame.pack(fill="both", expand=True, padx=22, pady=22)
        modelo = Campo(frame, "Modelo")
        ano = Campo(frame, "Ano")
        valor = Campo(frame, "Valor")
        km = Campo(frame, "KM")
        estado = Campo(frame, "Estado (Novo/Usado)")
        historico = Campo(frame, "Histórico")
        for campo in [modelo, ano, valor, km, estado, historico]:
            campo.pack(fill="x")
        imagem_path = tk.StringVar(value="")
        ttk.Button(frame, text="Selecionar imagem", command=lambda: imagem_path.set(filedialog.askopenfilename(filetypes=[("Imagens", "*.png *.jpg *.jpeg *.webp")]))).pack(fill="x", pady=5)
        if carro:
            modelo.set(carro["modelo"]); ano.set(carro["ano"]); valor.set(carro["valor"]); km.set(carro["km"]); estado.set(carro["estado"]); historico.set(carro["historico"]); imagem_path.set(carro["imagem"] or "")

        def salvar():
            if not modelo.get() or not ano.get() or not valor.get():
                messagebox.showerror("Erro", "Modelo, ano e valor são obrigatórios.")
                return
            try:
                valor_float = numero_float(valor.get())
                img_final = copiar_imagem_para_assets(imagem_path.get(), modelo.get())
                if carro:
                    self.db.execute("UPDATE carros SET modelo=?, ano=?, valor=?, km=?, estado=?, historico=?, imagem=? WHERE id=?", (modelo.get(), int(ano.get()), valor_float, km.get(), estado.get(), historico.get(), img_final, carro["id"]))
                else:
                    self.db.execute("INSERT INTO carros (modelo, ano, valor, km, estado, historico, imagem, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (modelo.get(), int(ano.get()), valor_float, km.get(), estado.get(), historico.get(), img_final, agora()))
                messagebox.showinfo("Sucesso", "Carro salvo.")
                jan.destroy()
                self.tela_carros()
            except ValueError:
                messagebox.showerror("Erro", "Ano e valor precisam ser números.")
        ttk.Button(frame, text="Salvar carro", command=salvar).pack(fill="x", pady=12)

    def detalhes_carro(self, carro):
        jan = tk.Toplevel(self.root)
        jan.title("Detalhes")
        jan.geometry("470x430")
        jan.configure(bg=APP_BG)
        frame = ttk.Frame(jan)
        frame.pack(fill="both", expand=True, padx=20, pady=20)
        photo = self.carregar_photo(carro["imagem"], (360, 210))
        if photo:
            label = ttk.Label(frame, image=photo)
            label.image = photo
            label.pack()
        texto = f"Modelo: {carro['modelo']}\nAno: {carro['ano']}\nValor: {dinheiro(carro['valor'])}\nKM: {carro['km']}\nEstado: {carro['estado']}\nHistórico: {carro['historico']}\nStatus: {carro['status']}"
        ttk.Label(frame, text=texto, font=("Segoe UI", 12), justify="left").pack(anchor="w", pady=15)

    # COMPRA / BOLETO
    def janela_compra(self, carro):
        if carro["status"] != "Disponível":
            messagebox.showwarning("Aviso", "Este carro não está disponível.")
            return
        jan = tk.Toplevel(self.root)
        jan.title("Comprar / Financiar")
        jan.geometry("560x650")
        jan.configure(bg=APP_BG)
        frame = ttk.Frame(jan)
        frame.pack(fill="both", expand=True, padx=22, pady=22)
        ttk.Label(frame, text=f"{carro['modelo']} {carro['ano']} - {dinheiro(carro['valor'])}", font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 15))

        cliente_var = tk.StringVar()
        clientes = self.db.query("SELECT * FROM clientes ORDER BY nome")
        mapa_clientes = {}
        if self.tipo_usuario == "cliente":
            cliente = self.db.one("SELECT * FROM clientes WHERE id=?", (self.cliente_logado_id,))
            texto_cliente = f"{cliente['nome']} - CPF {cliente['cpf']} - ID:{cliente['id']}"
            clientes_texto = [texto_cliente]
            mapa_clientes[texto_cliente] = cliente["id"]
            cliente_var.set(texto_cliente)
        else:
            clientes_texto = []
            for c in clientes:
                txt = f"{c['nome']} - CPF {c['cpf']} - ID:{c['id']}"
                clientes_texto.append(txt)
                mapa_clientes[txt] = c["id"]
            if clientes_texto:
                cliente_var.set(clientes_texto[0])

        ttk.Label(frame, text="Cliente").pack(anchor="w")
        combo_cliente = ttk.Combobox(frame, textvariable=cliente_var, values=clientes_texto, state="readonly")
        combo_cliente.pack(fill="x", pady=(3, 12))
        if self.tipo_usuario == "funcionario":
            ttk.Button(frame, text="Cadastrar novo cliente", command=self.janela_cliente).pack(fill="x", pady=(0, 12))

        forma = tk.StringVar(value="À Vista")
        ttk.Label(frame, text="Forma de pagamento").pack(anchor="w")
        ttk.Combobox(frame, textvariable=forma, values=["À Vista", "Financiamento", "Boleto"], state="readonly").pack(fill="x", pady=(3, 12))
        parcelas = Campo(frame, "Parcelas (1 para à vista/boleto)")
        parcelas.set("1")
        parcelas.pack(fill="x")
        entrada = Campo(frame, "Entrada")
        entrada.set("0")
        entrada.pack(fill="x")

        resumo = tk.Label(frame, text="", bg=APP_BG, fg=TEXT, justify="left", font=("Segoe UI", 11))
        resumo.pack(anchor="w", pady=8)

        def calcular():
            try:
                qtd_parcelas = max(1, int(parcelas.get()))
                valor_entrada = numero_float(entrada.get())
                valor_total = float(carro["valor"])
                if valor_entrada < 0 or valor_entrada > valor_total:
                    messagebox.showerror("Erro", "A entrada não pode ser menor que zero nem maior que o valor do carro.")
                    return None
                valor_restante = valor_total - valor_entrada
                valor_parcela = valor_restante / qtd_parcelas
                resumo.config(text=f"Total: {dinheiro(valor_total)}\nEntrada: {dinheiro(valor_entrada)}\nParcelas: {qtd_parcelas}x de {dinheiro(valor_parcela)}")
                return qtd_parcelas, valor_entrada, valor_parcela
            except Exception:
                messagebox.showerror("Erro", "Confira parcelas e entrada.")
                return None

        ttk.Button(frame, text="Calcular", command=calcular).pack(fill="x", pady=6)

        def confirmar(gerar_boleto=False):
            calc = calcular()
            if not calc:
                return
            if not cliente_var.get():
                messagebox.showerror("Erro", "Selecione um cliente.")
                return
            cliente_id = mapa_clientes.get(cliente_var.get())
            if not cliente_id:
                messagebox.showerror("Erro", "Cliente inválido. Atualize a tela depois de cadastrar.")
                return
            qtd_parcelas, valor_entrada, valor_parcela = calc
            if not messagebox.askyesno("Confirmar venda", f"Confirmar venda do {carro['modelo']} para o cliente selecionado?"):
                return
            contrato = criar_numero("AFD", "vendas", "contrato", self.db)
            venda_id = self.db.execute("""
                INSERT INTO vendas (contrato, cliente_id, carro_id, forma_pagamento, parcelas, valor_total, valor_entrada, valor_parcela, status, data_venda)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (contrato, cliente_id, carro["id"], forma.get(), qtd_parcelas, float(carro["valor"]), valor_entrada, valor_parcela, "Aberto", agora()))
            self.db.execute("UPDATE carros SET status='Vendido' WHERE id=?", (carro["id"],))

            boleto_msg = ""
            if gerar_boleto or forma.get() == "Boleto":
                boleto_msg = self.gerar_boleto(venda_id, abrir=True)
            messagebox.showinfo("Sucesso", f"Venda registrada!\nContrato: {contrato}{boleto_msg}")
            jan.destroy()
            self.tela_carros()

        ttk.Button(frame, text="Confirmar compra/financiamento", command=lambda: confirmar(False)).pack(fill="x", pady=8)
        ttk.Button(frame, text="Gerar boleto + QR Code e imprimir", command=lambda: confirmar(True)).pack(fill="x", pady=8)

    def gerar_boleto(self, venda_id, abrir=False):
        venda = self.db.one("SELECT * FROM vendas WHERE id=?", (venda_id,))
        if not venda:
            return ""
        cliente = self.db.one("SELECT * FROM clientes WHERE id=?", (venda["cliente_id"],))
        carro = self.db.one("SELECT * FROM carros WHERE id=?", (venda["carro_id"],))
        numero_boleto = criar_numero("BOL", "boletos", "numero_boleto", self.db)
        vencimento = (datetime.now() + timedelta(days=7)).strftime("%d/%m/%Y")
        valor = float(venda["valor_total"]) - float(venda["valor_entrada"])
        pix_texto = f"AUTO FACIL DF|BOLETO:{numero_boleto}|CONTRATO:{venda['contrato']}|VALOR:{valor:.2f}|CLIENTE:{cliente['nome']}"
        qr_path = criar_qrcode_pix(pix_texto, f"qr_{numero_boleto}.png")
        pdf_path = gerar_pdf_boleto(cliente, carro, venda, numero_boleto, vencimento, valor, qr_path)
        self.db.execute("""
            INSERT INTO boletos (venda_id, numero_boleto, vencimento, valor, caminho_pdf, caminho_qrcode, criado_em)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (venda_id, numero_boleto, vencimento, valor, pdf_path, qr_path, agora()))
        if abrir:
            abrir_arquivo(pdf_path)
        return f"\nBoleto: {numero_boleto}\nArquivo: {pdf_path}"

    # CONTRATOS
    def tela_contratos(self):
        self.limpar_conteudo()
        self.titulo("Contratos", "Consulte vendas, imprima boletos e acompanhe status")
        cols = ("id", "contrato", "cliente", "carro", "valor", "pagamento", "status", "data")
        tree = ttk.Treeview(self.conteudo, columns=cols, show="headings")
        for col, txt, larg in [("id", "ID", 50), ("contrato", "Contrato", 180), ("cliente", "Cliente", 200), ("carro", "Carro", 150), ("valor", "Valor", 120), ("pagamento", "Pagamento", 130), ("status", "Status", 100), ("data", "Data", 140)]:
            tree.heading(col, text=txt)
            tree.column(col, width=larg)
        tree.pack(fill="both", expand=True, padx=30, pady=15)

        sql = """
            SELECT v.*, c.nome cliente, ca.modelo carro
            FROM vendas v
            JOIN clientes c ON c.id=v.cliente_id
            JOIN carros ca ON ca.id=v.carro_id
        """
        params = ()
        if self.tipo_usuario == "cliente":
            sql += " WHERE v.cliente_id=?"
            params = (self.cliente_logado_id,)
        sql += " ORDER BY v.id DESC"
        for v in self.db.query(sql, params):
            tree.insert("", "end", values=(v["id"], v["contrato"], v["cliente"], v["carro"], dinheiro(v["valor_total"]), v["forma_pagamento"], v["status"], v["data_venda"]))

        botoes = ttk.Frame(self.conteudo)
        botoes.pack(fill="x", padx=30, pady=(0, 20))
        ttk.Button(botoes, text="Gerar/abrir boleto", command=lambda: self.acao_boleto_tree(tree)).pack(side="left")
        if self.tipo_usuario == "funcionario":
            ttk.Button(botoes, text="Marcar como fechado", command=lambda: self.fechar_contrato_tree(tree)).pack(side="left", padx=8)

    def acao_boleto_tree(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um contrato.")
            return
        venda_id = tree.item(item, "values")[0]
        boleto = self.db.one("SELECT * FROM boletos WHERE venda_id=? ORDER BY id DESC", (venda_id,))
        if boleto and boleto["caminho_pdf"]:
            abrir_arquivo(boleto["caminho_pdf"])
        else:
            msg = self.gerar_boleto(venda_id, abrir=True)
            messagebox.showinfo("Boleto gerado", msg)

    def fechar_contrato_tree(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um contrato.")
            return
        venda_id = tree.item(item, "values")[0]
        self.db.execute("UPDATE vendas SET status='Fechado' WHERE id=?", (venda_id,))
        self.tela_contratos()

    # RELATÓRIOS
    def tela_relatorios(self):
        self.limpar_conteudo()
        self.titulo("Relatórios", "Dados puxados direto do banco SQLite")
        total_vendido = self.db.one("SELECT COALESCE(SUM(valor_total), 0) total FROM vendas")["total"]
        vendidos = self.db.one("SELECT COUNT(*) total FROM carros WHERE status='Vendido'")["total"]
        disponiveis = self.db.one("SELECT COUNT(*) total FROM carros WHERE status='Disponível'")["total"]
        texto = f"Receita registrada: {dinheiro(total_vendido)}\nCarros vendidos: {vendidos}\nCarros disponíveis: {disponiveis}\nBanco usado: {DB_PATH}\nBoletos salvos em: {BOLETOS_DIR}\nImagens salvas em: {CARROS_DIR}"
        card = tk.Frame(self.conteudo, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
        card.pack(fill="both", expand=True, padx=30, pady=25)
        tk.Label(card, text=texto, bg=WHITE, fg=TEXT, font=("Segoe UI", 14), justify="left").pack(anchor="w", padx=25, pady=25)
        ttk.Button(card, text="Abrir pasta dos boletos", command=lambda: abrir_arquivo(BOLETOS_DIR)).pack(anchor="w", padx=25, pady=10)


if __name__ == "__main__":
    AutoFacilApp()
