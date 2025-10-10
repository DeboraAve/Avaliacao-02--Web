# registrarItemPerdido.py
# ------------------------------------------------------------
# Permite que o aluno registre um item perdido.
# Os itens são salvos, comparados com os achados e
# notificações são geradas em caso de correspondência.
# ------------------------------------------------------------
import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from queue import Queue
import uuid
from faker import Faker
from functions.utils import (
    calcularSimilaridade, timestamp,
    uploadImageToFakeS3, makePlaceholderImage,
    notificar, dispararNotificacoes,
    loadJsonToDict, saveDictToJson
)

faker = Faker("pt_BR")

# --- Bancos e filas ---
bancoItensAchados = {}
bancoItensPerdidos = {}
filaItensPerdidos = Queue()  # Fila para notificações

# --- Banco de dados ---
def loadBancos(dataFolder):
    """Carrega os bancos locais de achados e perdidos a partir do diretório data."""
    global bancoItensAchados, bancoItensPerdidos
    bancoItensAchados = loadJsonToDict(os.path.join(dataFolder, "achados.json"))
    bancoItensPerdidos = loadJsonToDict(os.path.join(dataFolder, "itens_perdidos.json"))
    print(f"✅ {len(bancoItensAchados)} itens achados carregados")
    print(f"✅ {len(bancoItensPerdidos)} itens perdidos carregados")

# --- Função principal ---
def registrarItemPerdido(descricao, imagemBytes=None, imagemNome="img.png", alunoId="anonimo"):
    """Registra um novo item perdido e tenta encontrar correspondências."""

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

    # Verifica possíveis matches com itens achados
    matches = [
        {"idAchado": idA, "descricaoAchado": a["descricao"], "score": round(calcularSimilaridade(descricao, a["descricao"]), 2)}
        for idA, a in bancoItensAchados.items()
        if calcularSimilaridade(descricao, a["descricao"]) >= 0.6
    ]

    if matches:
        match = matches[0]
        notificar("MATCH_ENCONTRADO", "aluno", f"Item semelhante encontrado ({match['descricaoAchado']})", matchId=match["idAchado"])
        notificar(
            "MATCH_ENCONTRADO", "universidade",
            f"Aluno {alunoId} relatou item parecido:\n"
            f"  → Item perdido: {descricao}\n"
            f"    ID: {itemId}\n"
            f"  → Item correspondente: {match['descricaoAchado']}\n"
            f"    ID: {match['idAchado']}",
            matchId=match["idAchado"],
            itemPerdidoId=itemId
        )
    else:
        notificar("NOVO_ITEM_PERDIDO", "universidade", f"Novo item perdido: {descricao}", itemId=itemId)

    # Salva imagem
    if imagemBytes:
        imagemUrl = uploadImageToFakeS3(imagemBytes, imagemNome)
        item["imagem"] = imagemUrl

    saveDictToJson(bancoItensPerdidos, os.path.join(os.path.dirname(__file__), "..", "data", "itens_perdidos.json"))
    return {"id": itemId, "descricao": descricao, "matches": len(matches), "imagem": item["imagem"]}

# --- Consumidor da fila ---
def processarFilaItensPerdidos():
    """Simula o processamento assíncrono dos itens perdidos."""
    while not filaItensPerdidos.empty():
        item = filaItensPerdidos.get()
        print(f"[FILA] Processando item perdido {item['id']} - {item['descricao']}")

# --- TESTE LOCAL ---
if __name__ == "__main__":
    print("\n=== TESTE DE REGISTRO DE ITENS PERDIDOS ===")

    base = os.path.dirname(__file__)
    dataFolder = os.path.abspath(os.path.join(base, "..", "data"))
    os.makedirs(dataFolder, exist_ok=True)

    loadBancos(dataFolder)

    palavrasValidas = ["chave", "carteira", "mochila", "celular", "caderno"]
    cores = [
        ("vermelho(a)", "red"), ("azul", "blue"), ("verde", "green"),
        ("amarelo(a)", "yellow"), ("roxo(a)", "purple"), ("rosa", "pink"),
        ("marrom", "brown"), ("preta", "black"), ("cinza", "gray"), ("laranja", "orange")
    ]

    for _ in range(3):
        palavra, corIngles = faker.random_element(palavrasValidas), faker.random_element([c[1] for c in cores])
        desc = f"Perdi um(a) {palavra} {corIngles} no campus"
        aluno = f"A{faker.random_int(100, 999)}"
        imgBytes = makePlaceholderImage(f"{palavra}", corIngles)
        res = registrarItemPerdido(desc, imagemBytes=imgBytes, imagemNome=f"{palavra}_{corIngles}.png", alunoId=aluno)
        print("→", res)

    # Processamento da fila
    print("\n--- PROCESSANDO FILA ---")
    processarFilaItensPerdidos()

    # Notificações
    print("\n--- NOTIFICAÇÕES ---")
    dispararNotificacoes()

