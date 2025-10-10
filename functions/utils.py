# utils.py
# ------------------------------------------------------------
# Módulo utilitário compartilhado entre as funções de
# registrar itens perdidos e achados.
# Contém funções genéricas para manipulação de dados,
# geração de imagens e envio de notificações.
# ------------------------------------------------------------

import os, io, uuid, json, datetime, random
from PIL import Image, ImageDraw, ImageFont
from matplotlib.colors import to_rgb
from difflib import SequenceMatcher

# --- Cálculo de similaridade de textos (usado para matches) ---
def calcularSimilaridade(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()

# --- Geração de timestamp padronizado ---
def timestamp():
    return datetime.datetime.utcnow().isoformat() + "Z"

# --- Notificações simuladas ---
filaNotificacoes = Queue()  # Fila para notificações

def notificar(tipo, para, msg, **extra):
    notificacao = {
        "tipo": tipo,
        "para": para,
        "mensagem": msg,
        **extra
    }
    filaNotificacoes.put(notificacao)  # Adiciona na fila


def dispararNotificacoes():
    while not filaNotificacoes.empty():
        n = filaNotificacoes.get()
        # Aqui simulamos o envio, por exemplo exibindo no console
        print(f"[NOTIFICAÇÃO] Para {n['para'].upper()}: {n['mensagem']}")


# --- Simulação de bucket S3 ---
def ensureS3Folder(base=None):
    """Garante que o diretório simulado de S3 exista."""
    if base is None:
        base = os.path.dirname(__file__)
    bucket = os.path.abspath(os.path.join(base, "..", "data", "s3_bucket"))
    os.makedirs(bucket, exist_ok=True)
    return bucket

def uploadImageToFakeS3(fileBytes, originalName="upload.png", base=None):
    """Salva uma imagem simulando upload em um bucket S3."""
    bucket = ensureS3Folder(base)
    ext = os.path.splitext(originalName)[1] or ".png"
    key = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(bucket, key)
    with open(path, "wb") as f:
        f.write(fileBytes)
    return f"file://{path}"

# --- Geração de imagem placeholder colorida ---
def makePlaceholderImage(text="item", cor="gray", size=(400, 300)):
    """Gera imagem com fundo colorido e texto centralizado."""
    try:
        rgbCor = tuple(int(x * 255) for x in to_rgb(cor))
    except ValueError:
        rgbCor = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))

    img = Image.new("RGB", size, rgbCor)
    d = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("arial.ttf", 40)
    except:
        font = ImageFont.load_default()

    corTexto = (255, 255, 255)
    bbox = d.textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text(((size[0] - w) / 2, (size[1] - h) / 2), text, fill=corTexto, font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

# --- Manipulação genérica de JSON ---
def loadJsonToDict(path):
    """Carrega arquivo JSON como dicionário indexado por ID."""
    if not os.path.exists(path):
        return {}
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {item["id"]: item for item in data}

def saveDictToJson(data, path):
    """Salva dicionário de itens em formato de lista JSON."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump(list(data.values()), f, indent=4, ensure_ascii=False)
