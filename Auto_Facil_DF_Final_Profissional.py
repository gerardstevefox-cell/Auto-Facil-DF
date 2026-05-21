import os
import shutil
import sqlite3
import sys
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
# Login de teste: admin / 1234 ou cliente / 1234 pq eu tenho memoria de peixe kkkk

def pasta_do_app():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


BASE_DIR = pasta_do_app()
DB_PATH = BASE_DIR / "auto_facil.db"
ASSETS_DIR = BASE_DIR / "assets_auto_facil"
CARROS_DIR = ASSETS_DIR / "carros"
BOLETOS_DIR = BASE_DIR / "boletos_gerados"
QRCODES_DIR = BASE_DIR / "qrcodes_gerados"

for pasta in [ASSETS_DIR, CARROS_DIR, BOLETOS_DIR, QRCODES_DIR]:
    pasta.mkdir(parents=True, exist_ok=True)


def caminho_relativo(caminho):
    if not caminho:
        return ""
    path = Path(caminho)
    try:
        return str(path.resolve().relative_to(BASE_DIR))
    except Exception:
        return str(path)


def caminho_absoluto(caminho):
    if not caminho:
        return None
    path = Path(caminho)
    if path.is_absolute() and path.exists():
        return path

    candidatos = []
    if not path.is_absolute():
        candidatos.append(BASE_DIR / path)

    partes = list(path.parts)
    for pasta_base in (BOLETOS_DIR, QRCODES_DIR, CARROS_DIR, ASSETS_DIR):
        if pasta_base.name in partes:
            indice = partes.index(pasta_base.name)
            candidatos.append(BASE_DIR.joinpath(*partes[indice:]))
    if path.name:
        candidatos.extend([
            BOLETOS_DIR / path.name,
            QRCODES_DIR / path.name,
            CARROS_DIR / path.name,
        ])

    for candidato in candidatos:
        if candidato.exists():
            return candidato
    return candidatos[0] if candidatos else path

# Paleta de cores pra usar
SCARLET = "#d9362f"
BLACK = "#171717"
CREME = "#f1eed7"

APP_BG = CREME
DARK = BLACK
DARK_2 = "#242424"
PRIMARY = SCARLET
SUCCESS = "#2f6f3e"
DANGER = SCARLET
WARNING = "#b98500"
TEXT = BLACK
MUTED = "#3d3d33"
WHITE = "#fffdf0"


# =========================================================
# BANCO DE DADINHOS KKKKK
# =========================================================
class Database:
    def __init__(self, path):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.cur = self.conn.cursor()
        self.cur.execute("PRAGMA foreign_keys = ON")
        self.criar_tabelas()
        self.criar_indices()
        self.seed_inicial()
        self.garantir_imagens_carros()
        self.organizar_caminhos_arquivos()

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

    def criar_indices(self):
        indices = [
            "CREATE INDEX IF NOT EXISTS idx_clientes_cpf ON clientes(cpf)",
            "CREATE INDEX IF NOT EXISTS idx_carros_status ON carros(status)",
            "CREATE INDEX IF NOT EXISTS idx_vendas_cliente ON vendas(cliente_id)",
            "CREATE INDEX IF NOT EXISTS idx_vendas_carro ON vendas(carro_id)",
            "CREATE INDEX IF NOT EXISTS idx_boletos_venda ON boletos(venda_id)",
            "CREATE INDEX IF NOT EXISTS idx_boletos_numero ON boletos(numero_boleto)",
        ]
        for sql in indices:
            self.cur.execute(sql)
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
                """, (modelo, ano, valor, km, estado, historico, caminho_relativo(imagem), agora()))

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
            if not img or not caminho_absoluto(img).exists() or "placeholder" in str(img).lower():
                novo = caminho_relativo(criar_placeholder_carro(carro["modelo"]))
                self.cur.execute("UPDATE carros SET imagem=? WHERE id=?", (novo, carro["id"]))
        self.conn.commit()

    def organizar_caminhos_arquivos(self):
        tabelas = [
            ("carros", "imagem"),
            ("boletos", "caminho_pdf"),
            ("boletos", "caminho_qrcode"),
        ]
        for tabela, coluna in tabelas:
            for item in self.query(f"SELECT id, {coluna} FROM {tabela} WHERE {coluna} IS NOT NULL AND {coluna} <> ''"):
                atual = item[coluna]
                resolvido = caminho_absoluto(atual)
                if resolvido and resolvido.exists():
                    novo = caminho_relativo(resolvido)
                    if novo != atual:
                        self.cur.execute(f"UPDATE {tabela} SET {coluna}=? WHERE id=?", (novo, item["id"]))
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
        return caminho_relativo(criar_placeholder_carro(modelo))
    origem = caminho_absoluto(caminho_origem)
    if not origem.exists():
        return caminho_relativo(criar_placeholder_carro(modelo))
    destino = CARROS_DIR / f"{modelo.lower().replace(' ', '_')}{origem.suffix.lower()}"
    shutil.copyfile(origem, destino)
    return caminho_relativo(destino)


def abrir_arquivo(caminho):
    if not caminho:
        messagebox.showerror("Erro", "Arquivo não encontrado.")
        return
    path = caminho_absoluto(caminho)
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
    return caminho_relativo(caminho)


def texto_pdf(texto):
    texto = str(texto).encode("latin-1", "replace").decode("latin-1")
    return texto.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def gerar_pdf_boleto_basico(caminho, linhas):
    comandos = ["BT", "/F1 18 Tf", "72 790 Td", "(AUTO FACIL DF) Tj"]
    y_atual = 758
    for rotulo, dado in linhas:
        linha = f"{rotulo}: {dado}" if rotulo else str(dado)
        comandos.extend([
            "/F1 11 Tf",
            f"72 {y_atual} Td",
            f"({texto_pdf(linha)}) Tj",
        ])
        y_atual -= 22
    comandos.extend([
        "/F1 9 Tf",
        "72 70 Td",
        f"({texto_pdf('Observacao: boleto demonstrativo. Integracao bancaria real exige API de banco/PSP.')}) Tj",
        "ET",
    ])
    stream = "\n".join(comandos).encode("latin-1", "replace")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    conteudo = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for i, obj in enumerate(objetos, start=1):
        offsets.append(len(conteudo))
        conteudo.extend(f"{i} 0 obj\n".encode("ascii"))
        conteudo.extend(obj)
        conteudo.extend(b"\nendobj\n")
    xref = len(conteudo)
    conteudo.extend(f"xref\n0 {len(objetos) + 1}\n".encode("ascii"))
    conteudo.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        conteudo.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    conteudo.extend(f"trailer << /Size {len(objetos) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode("ascii"))
    caminho.write_bytes(conteudo)


def gerar_pdf_boleto(cliente, carro, venda, numero_boleto, vencimento, valor, qr_path):
    caminho = BOLETOS_DIR / f"boleto_{numero_boleto}.pdf"
    linhas = [
        ("Numero do boleto", numero_boleto),
        ("Contrato", venda["contrato"]),
        ("Cliente", cliente["nome"]),
        ("CPF", cliente["cpf"]),
        ("Telefone", cliente["telefone"] or "Nao informado"),
        ("Veiculo", f"{carro['modelo']} - {carro['ano']}"),
        ("Forma de pagamento", venda["forma_pagamento"]),
        ("Parcelas", str(venda["parcelas"])),
        ("Valor", dinheiro(valor)),
        ("Vencimento", vencimento),
        ("Linha digitavel ficticia", f"34191.79001 01043.510047 {limpar_numero(numero_boleto)[-10:]}"),
        ("QR Code", "Gerado em arquivo separado" if qr_path else "Biblioteca qrcode nao instalada"),
    ]
    if pdf_canvas is None:
        gerar_pdf_boleto_basico(caminho, linhas)
        return caminho_relativo(caminho)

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
    qr_absoluto = caminho_absoluto(qr_path)
    if qr_absoluto and qr_absoluto.exists():
        c.drawImage(str(qr_absoluto), 2 * cm, y - 7.5 * cm, width=5 * cm, height=5 * cm)

    c.setFont("Helvetica", 9)
    c.drawString(2 * cm, 2 * cm, "Observação: este boleto é demonstrativo para projeto escolar/faculdade. Integração bancária real exige API de banco/PSP.")
    c.save()
    return caminho_relativo(caminho)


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
        style.configure("Treeview", rowheight=30, font=("Segoe UI", 10), background=WHITE, fieldbackground=WHITE, foreground=TEXT)
        style.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), background="#ebe6c8", foreground=TEXT)
        style.map("TButton", background=[("active", "#ebe6c8")])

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
        tk.Button(self.menu, text=" SAIR", command=self.tela_login, bg=DANGER, fg=WHITE, bd=0, font=("Segoe UI", 11, "bold"), pady=12).pack(side="bottom", fill="x", padx=18, pady=20)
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

    def habilitar_scroll_mouse(self, canvas):
        def rolar(event):
            if event.delta:
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
            elif getattr(event, "num", None) == 4:
                canvas.yview_scroll(-3, "units")
            elif getattr(event, "num", None) == 5:
                canvas.yview_scroll(3, "units")

        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", rolar))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        canvas.bind("<Button-4>", rolar)
        canvas.bind("<Button-5>", rolar)

    def painel_formulario(self, titulo, subtitulo="", voltar=None):
        self.limpar_conteudo()
        topo = ttk.Frame(self.conteudo)
        topo.pack(fill="x", padx=30, pady=(22, 8))
        ttk.Button(topo, text="Voltar", command=voltar or self.pagina_inicial).pack(side="left")
        ttk.Label(topo, text=titulo, style="Title.TLabel").pack(side="left", padx=16)
        if subtitulo:
            ttk.Label(self.conteudo, text=subtitulo, style="Sub.TLabel").pack(anchor="w", padx=30, pady=(0, 10))

        canvas = tk.Canvas(self.conteudo, bg=APP_BG, highlightthickness=0)
        sb = ttk.Scrollbar(self.conteudo, orient="vertical", command=canvas.yview)
        externo = ttk.Frame(canvas)
        janela_canvas = canvas.create_window((0, 0), window=externo, anchor="nw")
        externo.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(janela_canvas, width=e.width))
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(30, 0), pady=(0, 24))
        sb.pack(side="right", fill="y", pady=(0, 24))
        self.habilitar_scroll_mouse(canvas)

        frame = ttk.Frame(externo)
        frame.pack(fill="x", padx=8, pady=8)

        class Painel:
            def title(self, *_): pass
            def geometry(self, *_): pass
            def configure(self, **_): pass
            def destroy(self_inner):
                if voltar:
                    voltar()
                else:
                    self.pagina_inicial()

        return Painel(), frame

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
        tabela_wrap = ttk.Frame(self.conteudo)
        tabela_wrap.pack(fill="both", expand=True, padx=30, pady=15)
        tree = ttk.Treeview(tabela_wrap, columns=cols, show="headings")
        sb_tree = ttk.Scrollbar(tabela_wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb_tree.set)
        for col, txt, largura in [("id", "ID", 60), ("nome", "Nome", 260), ("telefone", "Telefone", 150), ("cpf", "CPF", 150), ("usuario", "Usuário", 150)]:
            tree.heading(col, text=txt)
            tree.column(col, width=largura)
        tree.pack(side="left", fill="both", expand=True)
        sb_tree.pack(side="right", fill="y")
        tree.bind("<Enter>", lambda e: tree.bind_all("<MouseWheel>", lambda ev: tree.yview_scroll(int(-1 * (ev.delta / 120)), "units")))
        tree.bind("<Leave>", lambda e: tree.unbind_all("<MouseWheel>"))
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
        ttk.Button(acoes, text="Excluir selecionado", command=lambda: self.excluir_cliente_com_opcoes_tree(tree)).pack(side="left", padx=8)

    def excluir_cliente_com_opcoes_tree(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um cliente.")
            return
        cliente_id = tree.item(item, "values")[0]
        vendas_cliente = self.db.query("SELECT id, carro_id FROM vendas WHERE cliente_id=?", (cliente_id,))
        total_vendas = len(vendas_cliente)
        aviso = "Deseja excluir este cliente?"
        if total_vendas:
            aviso += f"\n\nEle possui {total_vendas} contrato(s). Os boletos e contratos ligados a ele tambem serao removidos."
        if not messagebox.askyesno("Confirmar", aviso):
            return

        devolver_carros = False
        if total_vendas:
            devolver_carros = messagebox.askyesno(
                "Carros vendidos",
                "Deseja voltar os carros comprados por este cliente para DISPONIVEL na loja?"
            )

        venda_ids = [venda["id"] for venda in vendas_cliente]
        carro_ids = sorted({venda["carro_id"] for venda in vendas_cliente})
        try:
            if venda_ids:
                marcadores_vendas = ",".join("?" for _ in venda_ids)
                self.db.cur.execute(f"DELETE FROM boletos WHERE venda_id IN ({marcadores_vendas})", venda_ids)
            self.db.cur.execute("DELETE FROM vendas WHERE cliente_id=?", (cliente_id,))
            if devolver_carros and carro_ids:
                marcadores_carros = ",".join("?" for _ in carro_ids)
                self.db.cur.execute(
                    f"""
                    UPDATE carros
                    SET status='Disponível'
                    WHERE id IN ({marcadores_carros})
                    AND NOT EXISTS (
                        SELECT 1 FROM vendas
                        WHERE vendas.carro_id=carros.id
                    )
                    """,
                    carro_ids
                )
            self.db.cur.execute("DELETE FROM clientes WHERE id=?", (cliente_id,))
            self.db.conn.commit()
            messagebox.showinfo("Sucesso", "Cliente removido.")
            self.tela_clientes()
        except sqlite3.Error as erro:
            self.db.conn.rollback()
            messagebox.showerror("Erro", f"Nao foi possivel excluir o cliente.\n{erro}")

    def janela_cliente(self, cliente=None):
        jan, frame = self.painel_formulario(
            "Editar cliente" if cliente else "Novo cliente",
            "Preencha os dados do cliente no mesmo painel do sistema.",
            self.tela_clientes
        )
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
        self.excluir_cliente_com_opcoes_tree(tree)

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
        self.habilitar_scroll_mouse(canvas)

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
        path = caminho_absoluto(caminho) if caminho else None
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
            ttk.Button(card, text="Editar", command=lambda c=carro: self.janela_carro(c)).pack(fill="x", padx=12, pady=4)
            ttk.Button(card, text="Excluir", command=lambda c=carro: self.excluir_carro(c)).pack(fill="x", padx=12, pady=(4, 12))
        else:
            tk.Frame(card, bg=WHITE, height=12).pack()

    def janela_carro(self, carro=None):
        jan, frame = self.painel_formulario(
            "Editar carro" if carro else "Novo carro",
            "Cadastre ou atualize o veículo sem abrir outra janela.",
            self.tela_carros
        )
        modelo = Campo(frame, "Modelo")
        ano = Campo(frame, "Ano")
        valor = Campo(frame, "Valor")
        km = Campo(frame, "KM")
        estado = Campo(frame, "Estado (Novo/Usado)")
        historico = Campo(frame, "Histórico")
        status = Campo(frame, "Status (Disponível/Vendido)")
        for campo in [modelo, ano, valor, km, estado, historico, status]:
            campo.pack(fill="x")
        imagem_path = tk.StringVar(value="")
        ttk.Button(frame, text="Selecionar imagem", command=lambda: imagem_path.set(filedialog.askopenfilename(filetypes=[("Imagens", "*.png *.jpg *.jpeg *.webp")]))).pack(fill="x", pady=5)
        if carro:
            modelo.set(carro["modelo"]); ano.set(carro["ano"]); valor.set(carro["valor"]); km.set(carro["km"]); estado.set(carro["estado"]); historico.set(carro["historico"]); status.set(carro["status"] or "Disponível"); imagem_path.set(carro["imagem"] or "")
        else:
            status.set("Disponível")

        def salvar():
            if not modelo.get() or not ano.get() or not valor.get():
                messagebox.showerror("Erro", "Modelo, ano e valor são obrigatórios.")
                return
            try:
                valor_float = numero_float(valor.get())
                img_final = copiar_imagem_para_assets(imagem_path.get(), modelo.get())
                if carro:
                    self.db.execute("UPDATE carros SET modelo=?, ano=?, valor=?, km=?, estado=?, historico=?, imagem=?, status=? WHERE id=?", (modelo.get(), int(ano.get()), valor_float, km.get(), estado.get(), historico.get(), img_final, status.get() or "Disponível", carro["id"]))
                else:
                    self.db.execute("INSERT INTO carros (modelo, ano, valor, km, estado, historico, imagem, status, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (modelo.get(), int(ano.get()), valor_float, km.get(), estado.get(), historico.get(), img_final, status.get() or "Disponível", agora()))
                messagebox.showinfo("Sucesso", "Carro salvo.")
                jan.destroy()
                self.tela_carros()
            except ValueError:
                messagebox.showerror("Erro", "Ano e valor precisam ser números.")
        ttk.Button(frame, text="Salvar carro", command=salvar).pack(fill="x", pady=12)

    def excluir_carro(self, carro):
        vendas = self.db.query("SELECT id FROM vendas WHERE carro_id=?", (carro["id"],))
        aviso = f"Deseja excluir o carro {carro['modelo']}?"
        if vendas:
            aviso += f"\n\nEle possui {len(vendas)} contrato(s). Ao excluir, boletos e contratos desse carro tambem serao removidos."
        if not messagebox.askyesno("Confirmar exclusao", aviso):
            return
        venda_ids = [venda["id"] for venda in vendas]
        try:
            if venda_ids:
                marcadores = ",".join("?" for _ in venda_ids)
                self.db.cur.execute(f"DELETE FROM boletos WHERE venda_id IN ({marcadores})", venda_ids)
                self.db.cur.execute(f"DELETE FROM vendas WHERE id IN ({marcadores})", venda_ids)
            self.db.cur.execute("DELETE FROM carros WHERE id=?", (carro["id"],))
            self.db.conn.commit()
            messagebox.showinfo("Sucesso", "Carro excluido.")
            self.tela_carros()
        except sqlite3.Error as erro:
            self.db.conn.rollback()
            messagebox.showerror("Erro", f"Nao foi possivel excluir o carro.\n{erro}")

    def detalhes_carro(self, carro):
        jan, frame = self.painel_formulario("Detalhes do carro", "", self.tela_carros)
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
        jan, frame = self.painel_formulario(
            "Comprar / Financiar",
            "Registre a venda e gere boleto no mesmo painel.",
            self.tela_carros
        )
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
        tabela_wrap = ttk.Frame(self.conteudo)
        tabela_wrap.pack(fill="both", expand=True, padx=30, pady=15)
        tree = ttk.Treeview(tabela_wrap, columns=cols, show="headings")
        sb_tree = ttk.Scrollbar(tabela_wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb_tree.set)
        for col, txt, larg in [("id", "ID", 50), ("contrato", "Contrato", 180), ("cliente", "Cliente", 200), ("carro", "Carro", 150), ("valor", "Valor", 120), ("pagamento", "Pagamento", 130), ("status", "Status", 100), ("data", "Data", 140)]:
            tree.heading(col, text=txt)
            tree.column(col, width=larg)
        tree.pack(side="left", fill="both", expand=True)
        sb_tree.pack(side="right", fill="y")
        tree.bind("<Enter>", lambda e: tree.bind_all("<MouseWheel>", lambda ev: tree.yview_scroll(int(-1 * (ev.delta / 120)), "units")))
        tree.bind("<Leave>", lambda e: tree.unbind_all("<MouseWheel>"))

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
            ttk.Button(botoes, text="Editar contrato", command=lambda: self.editar_contrato_tree(tree)).pack(side="left", padx=8)
            ttk.Button(botoes, text="Marcar como fechado", command=lambda: self.fechar_contrato_tree(tree)).pack(side="left", padx=8)
            ttk.Button(botoes, text="Excluir contrato", command=lambda: self.excluir_contrato_tree(tree)).pack(side="left", padx=8)

    def acao_boleto_tree(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um contrato.")
            return
        venda_id = tree.item(item, "values")[0]
        boleto = self.db.one("SELECT * FROM boletos WHERE venda_id=? ORDER BY id DESC", (venda_id,))
        boleto_path = caminho_absoluto(boleto["caminho_pdf"]) if boleto and boleto["caminho_pdf"] else None
        if boleto_path and boleto_path.exists() and boleto_path.suffix.lower() == ".pdf":
            abrir_arquivo(boleto_path)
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

    def editar_contrato_tree(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um contrato.")
            return
        venda_id = tree.item(item, "values")[0]
        venda = self.db.one("SELECT * FROM vendas WHERE id=?", (venda_id,))
        if not venda:
            messagebox.showerror("Erro", "Contrato nao encontrado.")
            return

        jan, frame = self.painel_formulario(
            "Editar contrato",
            "Atualize pagamento, parcelas e status do contrato.",
            self.tela_contratos
        )

        forma = Campo(frame, "Forma de pagamento")
        parcelas = Campo(frame, "Parcelas")
        entrada = Campo(frame, "Valor de entrada")
        parcela = Campo(frame, "Valor da parcela")
        status = Campo(frame, "Status (Aberto/Fechado/Cancelado)")
        for campo in [forma, parcelas, entrada, parcela, status]:
            campo.pack(fill="x")
        forma.set(venda["forma_pagamento"])
        parcelas.set(venda["parcelas"])
        entrada.set(venda["valor_entrada"])
        parcela.set(venda["valor_parcela"])
        status.set(venda["status"])

        def salvar():
            try:
                self.db.execute("""
                    UPDATE vendas
                    SET forma_pagamento=?, parcelas=?, valor_entrada=?, valor_parcela=?, status=?
                    WHERE id=?
                """, (forma.get(), int(parcelas.get() or 1), numero_float(entrada.get() or 0), numero_float(parcela.get() or 0), status.get() or "Aberto", venda_id))
                messagebox.showinfo("Sucesso", "Contrato atualizado.")
                jan.destroy()
                self.tela_contratos()
            except ValueError:
                messagebox.showerror("Erro", "Parcelas e valores precisam ser numeros.")

        ttk.Button(frame, text="Salvar contrato", command=salvar).pack(fill="x", pady=12)

    def excluir_contrato_tree(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um contrato.")
            return
        venda_id = tree.item(item, "values")[0]
        venda = self.db.one("SELECT * FROM vendas WHERE id=?", (venda_id,))
        if not venda:
            messagebox.showerror("Erro", "Contrato nao encontrado.")
            return
        if not messagebox.askyesno("Confirmar exclusao", "Deseja excluir este contrato e seus boletos?"):
            return
        devolver_carro = messagebox.askyesno("Carro da venda", "Deseja deixar o carro deste contrato como DISPONIVEL para venda?")
        try:
            self.db.cur.execute("DELETE FROM boletos WHERE venda_id=?", (venda_id,))
            self.db.cur.execute("DELETE FROM vendas WHERE id=?", (venda_id,))
            if devolver_carro:
                self.db.cur.execute("UPDATE carros SET status='Disponível' WHERE id=?", (venda["carro_id"],))
            self.db.conn.commit()
            messagebox.showinfo("Sucesso", "Contrato excluido.")
            self.tela_contratos()
        except sqlite3.Error as erro:
            self.db.conn.rollback()
            messagebox.showerror("Erro", f"Nao foi possivel excluir o contrato.\n{erro}")

    # RELATÓRIOS
    def tela_relatorios(self):
        self.limpar_conteudo()
        self.titulo("Relatorios", "Resumo das vendas registradas no sistema")
        total_vendido = self.db.one("SELECT COALESCE(SUM(valor_total), 0) total FROM vendas")["total"]
        total_vendas = self.db.one("SELECT COUNT(*) total FROM vendas")["total"]
        vendidos = self.db.one("SELECT COUNT(*) total FROM carros WHERE status='Vendido'")["total"]
        disponiveis = self.db.one("SELECT COUNT(*) total FROM carros WHERE status='Disponível'")["total"]
        ticket_medio = (float(total_vendido) / total_vendas) if total_vendas else 0

        topo = ttk.Frame(self.conteudo)
        topo.pack(fill="x", padx=30, pady=(2, 14))
        for i, (titulo, valor) in enumerate([
            ("Receita registrada", dinheiro(total_vendido)),
            ("Vendas feitas", total_vendas),
            ("Ticket medio", dinheiro(ticket_medio)),
            ("Carros disponiveis", disponiveis),
        ]):
            self.card_resumo(topo, titulo, valor, i)

        abas = ttk.Notebook(self.conteudo)
        abas.pack(fill="both", expand=True, padx=30, pady=(0, 16))

        corpo = ttk.Frame(abas)
        boletos_tab = ttk.Frame(abas)
        abas.add(corpo, text="Vendas")
        abas.add(boletos_tab, text="Boletos")

        corpo.columnconfigure(0, weight=1)
        corpo.rowconfigure(1, weight=1)

        vendas_por_modelo = self.db.query("""
            SELECT ca.modelo, COUNT(v.id) quantidade, COALESCE(SUM(v.valor_total), 0) total
            FROM vendas v
            JOIN carros ca ON ca.id = v.carro_id
            GROUP BY ca.modelo
            ORDER BY quantidade DESC, total DESC
        """)

        grafico_card = tk.Frame(corpo, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
        grafico_card.grid(row=0, column=0, sticky="ew", pady=(8, 8))
        tk.Label(grafico_card, text="Grafico de vendas por modelo", bg=WHITE, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14, pady=(8, 2))
        canvas = tk.Canvas(grafico_card, height=150, bg=WHITE, highlightthickness=0)
        canvas.pack(fill="x", padx=14, pady=(0, 8))
        self.desenhar_grafico_barras(canvas, vendas_por_modelo)

        por_pagamento = self.db.query("""
            SELECT forma_pagamento, COUNT(*) quantidade, COALESCE(SUM(valor_total), 0) total
            FROM vendas
            GROUP BY forma_pagamento
            ORDER BY total DESC
        """)
        por_mes = self.db.query("""
            SELECT substr(data_venda, 4, 7) mes, COUNT(*) quantidade, COALESCE(SUM(valor_total), 0) total
            FROM vendas
            GROUP BY substr(data_venda, 4, 7)
            ORDER BY substr(data_venda, 7, 4) DESC, substr(data_venda, 4, 2) DESC
            LIMIT 5
        """)
        resumo_linhas = ["Por pagamento:"]
        resumo_linhas.extend([f"{r['forma_pagamento']}: {r['quantidade']} venda(s) - {dinheiro(r['total'])}" for r in por_pagamento] or ["Nenhuma venda registrada."])
        resumo_linhas.append("")
        resumo_linhas.append("Ultimos meses:")
        resumo_linhas.extend([f"{r['mes']}: {r['quantidade']} venda(s) - {dinheiro(r['total'])}" for r in por_mes] or ["Nenhuma venda registrada."])
        resumo_linhas.extend(["", f"Carros vendidos: {vendidos}", f"Banco: {DB_PATH}"])

        tabela_card = tk.Frame(corpo, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
        tabela_card.grid(row=1, column=0, sticky="nsew")
        tk.Label(tabela_card, text="Tudo que vendeu", bg=WHITE, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14, pady=(8, 4))
        self.montar_tabela_vendas(tabela_card)

        boletos_tab.columnconfigure(0, weight=1)
        boletos_tab.rowconfigure(1, weight=1)
        boletos_info = tk.Frame(boletos_tab, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
        boletos_info.grid(row=0, column=0, sticky="ew", pady=(8, 8))
        tk.Label(boletos_info, text="Boletos e pagamentos", bg=WHITE, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14, pady=(8, 4))
        tk.Label(boletos_info, text="\n".join(resumo_linhas), bg=WHITE, fg=TEXT, font=("Segoe UI", 9), justify="left").pack(anchor="w", padx=14, pady=(0, 8))
        ttk.Button(boletos_info, text="Abrir pasta dos boletos", command=lambda: abrir_arquivo(BOLETOS_DIR)).pack(anchor="w", padx=14, pady=(0, 8))

        boletos_lista = tk.Frame(boletos_tab, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
        boletos_lista.grid(row=1, column=0, sticky="nsew")
        tk.Label(boletos_lista, text="Boletos gerados", bg=WHITE, fg=TEXT, font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=14, pady=(8, 4))
        self.montar_tabela_boletos(boletos_lista)

    def card_resumo(self, parent, titulo, valor, coluna):
        card = tk.Frame(parent, bg=WHITE, highlightthickness=1, highlightbackground=BLACK)
        card.grid(row=0, column=coluna, sticky="nsew", padx=6, ipady=6)
        parent.columnconfigure(coluna, weight=1)
        tk.Label(card, text=str(valor), bg=WHITE, fg=PRIMARY, font=("Segoe UI", 17, "bold")).pack()
        tk.Label(card, text=titulo, bg=WHITE, fg=MUTED, font=("Segoe UI", 9)).pack()

    def desenhar_grafico_barras(self, canvas, dados):
        canvas.update_idletasks()
        largura = max(canvas.winfo_width(), 720)
        altura = 150
        canvas.delete("all")
        canvas.configure(scrollregion=(0, 0, largura, altura))
        if not dados:
            canvas.create_text(largura / 2, altura / 2, text="Nenhuma venda registrada ainda.", fill=MUTED, font=("Segoe UI", 13, "bold"))
            return

        margem_esq = 58
        margem_dir = 24
        base_y = altura - 34
        topo_y = 14
        max_qtd = max(int(item["quantidade"]) for item in dados) or 1
        espaco = (largura - margem_esq - margem_dir) / max(len(dados), 1)
        barra_largura = min(72, max(32, espaco * 0.52))

        canvas.create_line(margem_esq, topo_y, margem_esq, base_y, fill=BLACK, width=2)
        canvas.create_line(margem_esq, base_y, largura - margem_dir, base_y, fill=BLACK, width=2)
        for i, item in enumerate(dados):
            qtd = int(item["quantidade"])
            x_centro = margem_esq + espaco * i + espaco / 2
            bar_h = (base_y - topo_y - 18) * (qtd / max_qtd)
            x1 = x_centro - barra_largura / 2
            y1 = base_y - bar_h
            x2 = x_centro + barra_largura / 2
            canvas.create_rectangle(x1, y1, x2, base_y, fill=PRIMARY, outline=BLACK)
            canvas.create_text(x_centro, y1 - 8, text=str(qtd), fill=TEXT, font=("Segoe UI", 9, "bold"))
            modelo = str(item["modelo"])
            if len(modelo) > 12:
                modelo = modelo[:11] + "."
            canvas.create_text(x_centro, base_y + 13, text=modelo, fill=TEXT, font=("Segoe UI", 8))
            canvas.create_text(x_centro, base_y + 26, text=dinheiro(item["total"]), fill=MUTED, font=("Segoe UI", 7))

    def montar_tabela_vendas(self, parent):
        cols = ("contrato", "cliente", "carro", "valor", "entrada", "parcela", "pagamento", "status", "data")
        wrap = ttk.Frame(parent)
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        tree = ttk.Treeview(wrap, columns=cols, show="headings", height=5)
        sb_tree = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb_tree.set)
        colunas = [
            ("contrato", "Contrato", 155),
            ("cliente", "Cliente", 170),
            ("carro", "Carro", 140),
            ("valor", "Valor total", 110),
            ("entrada", "Entrada", 100),
            ("parcela", "Parcela", 100),
            ("pagamento", "Pagamento", 120),
            ("status", "Status", 90),
            ("data", "Data", 130),
        ]
        for col, texto, largura in colunas:
            tree.heading(col, text=texto)
            tree.column(col, width=largura, anchor="w")
        tree.pack(side="left", fill="both", expand=True)
        sb_tree.pack(side="right", fill="y")
        tree.bind("<Enter>", lambda e: tree.bind_all("<MouseWheel>", lambda ev: tree.yview_scroll(int(-1 * (ev.delta / 120)), "units")))
        tree.bind("<Leave>", lambda e: tree.unbind_all("<MouseWheel>"))

        vendas = self.db.query("""
            SELECT v.*, c.nome cliente, ca.modelo carro
            FROM vendas v
            JOIN clientes c ON c.id = v.cliente_id
            JOIN carros ca ON ca.id = v.carro_id
            ORDER BY v.id DESC
        """)
        for venda in vendas:
            tree.insert("", "end", values=(
                venda["contrato"],
                venda["cliente"],
                venda["carro"],
                dinheiro(venda["valor_total"]),
                dinheiro(venda["valor_entrada"]),
                dinheiro(venda["valor_parcela"]),
                venda["forma_pagamento"],
                venda["status"],
                venda["data_venda"],
            ))

    def montar_tabela_boletos(self, parent):
        cols = ("numero", "contrato", "cliente", "carro", "valor", "vencimento", "criado")
        botoes = ttk.Frame(parent)
        botoes.pack(fill="x", padx=14, pady=(0, 6))
        ttk.Button(botoes, text="Abrir boleto selecionado", command=lambda: self.abrir_boleto_relatorio(tree)).pack(side="left")

        wrap = ttk.Frame(parent)
        wrap.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        tree = ttk.Treeview(wrap, columns=cols, show="headings", height=5)
        sb_tree = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sb_tree.set)
        colunas = [
            ("numero", "Boleto", 170),
            ("contrato", "Contrato", 155),
            ("cliente", "Cliente", 180),
            ("carro", "Carro", 140),
            ("valor", "Valor", 110),
            ("vencimento", "Vencimento", 120),
            ("criado", "Criado em", 130),
        ]
        for col, texto, largura in colunas:
            tree.heading(col, text=texto)
            tree.column(col, width=largura, anchor="w")
        tree.pack(side="left", fill="both", expand=True)
        sb_tree.pack(side="right", fill="y")
        tree.bind("<Enter>", lambda e: tree.bind_all("<MouseWheel>", lambda ev: tree.yview_scroll(int(-1 * (ev.delta / 120)), "units")))
        tree.bind("<Leave>", lambda e: tree.unbind_all("<MouseWheel>"))
        tree.bind("<Double-1>", lambda e: self.abrir_boleto_relatorio(tree))

        boletos = self.db.query("""
            SELECT b.*, v.contrato, c.nome cliente, ca.modelo carro
            FROM boletos b
            JOIN vendas v ON v.id = b.venda_id
            JOIN clientes c ON c.id = v.cliente_id
            JOIN carros ca ON ca.id = v.carro_id
            ORDER BY b.id DESC
        """)
        for boleto in boletos:
            tree.insert("", "end", values=(
                boleto["numero_boleto"],
                boleto["contrato"],
                boleto["cliente"],
                boleto["carro"],
                dinheiro(boleto["valor"]),
                boleto["vencimento"],
                boleto["criado_em"],
            ))

    def abrir_boleto_relatorio(self, tree):
        item = tree.focus()
        if not item:
            messagebox.showerror("Erro", "Selecione um boleto.")
            return
        numero_boleto = tree.item(item, "values")[0]
        boleto = self.db.one("SELECT caminho_pdf FROM boletos WHERE numero_boleto=?", (numero_boleto,))
        if not boleto or not boleto["caminho_pdf"]:
            messagebox.showerror("Erro", "Arquivo do boleto nao encontrado.")
            return
        abrir_arquivo(boleto["caminho_pdf"])


if __name__ == "__main__":
    AutoFacilApp()
