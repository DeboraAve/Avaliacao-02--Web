from queue import Queue
import json, os, uuid, datetime
from difflib import SequenceMatcher
from faker import Faker
from PIL import Image, ImageDraw, ImageFont
import io
from matplotlib.colors import to_rgb

faker = Faker("pt_BR")

# --- Bancos e filas ---
bancoItensAchados = {}
bancoItensPerdidos = {}
notificacoes = []
filaItensPerdidos = Queue()   # ✅ fila real para simulação de processamento assíncrono

# --- Funções auxiliares ---
def calcularSimilaridade(a, b):
    return SequenceMatcher(None, a.lower(), b.lower()).ratio()

def timestamp():
    return datetime.datetime.utcnow().isoformat() + "Z"

# --- Banco de achados ---
def loadAchadosFromJson(path):
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} não encontrado")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    for item in data:
        bancoItensAchados[item["id"]] = item
    print(f"✅ {len(data)} itens achados carregados de {path}")

# --- Banco de perdidos ---
def loadItensPerdidosFromJson(path):
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        for item in data:
            bancoItensPerdidos[item["id"]] = item
        print(f"✅ {len(data)} itens perdidos carregados de {path}")

def saveItensPerdidosToJson(itens, path=None):
    if path is None:
        base = os.path.dirname(__file__)
        data_folder = os.path.join(base, "..", "data")
        os.makedirs(data_folder, exist_ok=True)
        path = os.path.join(data_folder, "itens_perdidos.json")

    existentes = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            existentes = json.load(f)

    ids_existentes = {item["id"] for item in existentes}
    novos = [item for item in itens.values() if item["id"] not in ids_existentes]
    todos = existentes + novos

    with open(path, "w", encoding="utf-8") as f:
        json.dump(todos, f, indent=4, ensure_ascii=False)

# --- Notificações ---
def notificar(tipo, para, msg, **extra):
    notificacoes.append({
        "tipo": tipo,
        "para": para,
        "mensagem": msg,
        **extra
    })

def drainNotifications():
    out = notificacoes.copy()
    notificacoes.clear()
    return out

# --- Fake S3 ---
def ensureS3Folder(base=None):
    if base is None:
        base = os.path.dirname(__file__)
    bucket = os.path.abspath(os.path.join(base, "..", "data", "s3_bucket"))
    os.makedirs(bucket, exist_ok=True)
    return bucket

def uploadImageToFakeS3(fileBytes, originalName="upload.png", base=None):
    bucket = ensureS3Folder(base)
    ext = os.path.splitext(originalName)[1] or ".png"
    key = f"{uuid.uuid4().hex}{ext}"
    path = os.path.join(bucket, key)
    with open(path, "wb") as f:
        f.write(fileBytes)
    return f"file://{path}"

# --- Gerar imagem placeholder ---
def makePlaceholderImage(text="item", corNome="cinza", corFundo="gray", size=(400, 300)):
    from matplotlib.colors import to_rgb
    import random

    try:
        rgbCor = tuple(int(x * 255) for x in to_rgb(corFundo))
    except ValueError:
        rgbCor = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))

    img = Image.new("RGB", size, rgbCor)
    d = ImageDraw.Draw(img)

    try:
        font = ImageFont.truetype("arial.ttf", 42)
    except:
        font = ImageFont.load_default()

    corTexto = (255, 255, 255)
    bbox = d.textbbox((0, 0), text, font=font)
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text(((size[0] - w) / 2, (size[1] - h) / 2), text, fill=corTexto, font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

# --- Função principal ---
def registrarItensPerdidos(descricao, imagemBytes=None, imagemNome="img.png", alunoId="anonimo"):
    itemId = str(uuid.uuid4())
    item = {
        "id": itemId,
        "alunoId": alunoId,
        "descricao": descricao,
        "imagem": "sem_imagem.png",
        "status": "PENDENTE",
        "createdAt": timestamp()
    }

    bancoItensPerdidos[itemId] = item
    filaItensPerdidos.put(item)

    matches = []
    for idA, achado in bancoItensAchados.items():
        score = calcularSimilaridade(descricao, achado["descricao"])
        if score >= 0.6:
            matches.append({
                "idAchado": idA,
                "descricaoAchado": achado["descricao"],
                "score": round(score, 2)
            })

    if matches:
        notificar(
            "MATCH_ENCONTRADO", "aluno",
            f"Item semelhante encontrado ({matches[0]['descricaoAchado']})",
            matchId=matches[0]["idAchado"]
        )
        notificar(
            "MATCH_ENCONTRADO", "universidade",
            (
                f"Aluno {alunoId} relatou item parecido:\n"
                f"  → Item perdido:     {descricao}\n"
                f"    ID: {itemId}\n"
                f"  → Item correspondente: {matches[0]['descricaoAchado']}\n"
                f"    ID: {matches[0]['idAchado']}"
            ),
            matchId=matches[0]["idAchado"],
            itemPerdidoId=itemId
        )
    else:
        notificar(
            "NOVO_ITEM_PERDIDO", "universidade",
            f"Novo item perdido: {descricao}",
            itemId=itemId
        )

    if imagemBytes:
        imagemUrl = uploadImageToFakeS3(imagemBytes, imagemNome)
        item["imagem"] = imagemUrl
        bancoItensPerdidos[itemId]["imagem"] = imagemUrl

    saveItensPerdidosToJson(bancoItensPerdidos)
    return {"id": itemId, "descricao": descricao, "matches": len(matches), "imagem": item["imagem"]}

# --- Consumidor da fila ---
def processarFilaItensPerdidos():
    while not filaItensPerdidos.empty():
        item = filaItensPerdidos.get()
        print(f"[FILA] Processando item perdido {item['id']} - {item['descricao']}")

# --- Teste ---
if __name__ == "__main__":
    base = os.path.dirname(__file__)
    dataFolder = os.path.abspath(os.path.join(base, "..", "data"))
    os.makedirs(dataFolder, exist_ok=True)

    achadosPath = os.path.join(dataFolder, "achados.json")
    itensPath = os.path.join(dataFolder, "itens_perdidos.json")

    loadAchadosFromJson(achadosPath)
    loadItensPerdidosFromJson(itensPath)

    print("\n--- TESTE FAKER ---")
    palavrasValidas = ["chave", "carteira", "mochila", "celular", "caderno"]

    cores = [("vermelho(a)", "red"),("azul", "blue"),("verde", "green"),("amarelo(a)", "yellow"),("roxo(a)", "purple"),("rosa", "pink"),
    ("marrom", "brown"),("preta", "black"),("cinza", "gray"),("laranja", "orange"),("bege", "wheat"),("branca", "white"),
    ("turquesa", "turquoise"),("dourada", "gold"),("prateada", "silver"),("violeta", "violet"),("ciano", "cyan"),
    ("magenta", "magenta"),("oliva", "olive"),("salmon", "salmon")]

    for _ in range(5):
        palavraReal = faker.random_element(palavrasValidas)
        corPt, corEn = faker.random_element(cores)
        desc = f"Perdi um(a) {palavraReal} {corPt} no campus"
        aluno = f"A{faker.random_int(100, 999)}"
        imgBytes = makePlaceholderImage(f"{palavraReal} {corPt}", corNome=corPt, corFundo=corEn)
        res = registrarItensPerdidos(desc, imagemBytes=imgBytes, imagemNome=f"{palavraReal}_{corPt}.png", alunoId=aluno)
        print(res)

    print("\n--- PROCESSANDO FILA ---")
    processarFilaItensPerdidos()

    print("\n--- NOTIFICAÇÕES ---")
    for n in drainNotifications():
        print(f"[{n['para'].upper()}] {n['mensagem']}")
