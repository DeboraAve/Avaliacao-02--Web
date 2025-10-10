# registrarItemAchado.py
# ------------------------------------------------------------
# Permite que a universidade registre um item achado.
# O sistema verifica se há algum item perdido similar
# e envia notificações automáticas em caso de correspondência.
# ------------------------------------------------------------
import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))
from queue import Queue
import uuid
from faker import Faker
from functions.utils import (
    calcularSimilaridade, timestamp,
    uploadImageToFakeS3, makePlaceholderImage,
    notificar, drainNotifications,
    loadJsonToDict, saveDictToJson
)

faker = Faker("pt_BR")

# --- Bancos e filas ---
bancoItensAchados = {}
bancoItensPerdidos = {}
filaItensAchados = Queue()

# --- Banco de dados ---
def loadBancos(dataFolder):
    """Carrega os bancos locais de achados e perdidos."""
    global bancoItensAchados, bancoItensPerdidos
    bancoItensAchados = loadJsonToDict(os.path.join(dataFolder, "achados.json"))
    bancoItensPerdidos = loadJsonToDict(os.path.join(dataFolder, "itens_perdidos.json"))
    print(f"✅ {len(bancoItensAchados)} itens achados carregados")
    print(f"✅ {len(bancoItensPerdidos)} itens perdidos carregados")

# --- Função principal ---
def registrarItemAchado(descricao, imagemBytes=None, imagemNome="img.png"):
    """Registra um item achado pela universidade e verifica se há matches."""

    itemId = str(uuid.uuid4())
    item = {
        "id": itemId,
        "descricao": descricao,
        "imagem": "sem_imagem.png",
        "status": "PENDENTE",
        "createdAt": timestamp()
    }

    bancoItensAchados[itemId] = item
    filaItensAchados.put(item)

    # Procura possíveis correspondências com itens perdidos
    matches = [
        {"idPerdido": idP, "descricaoPerdido": p["descricao"], "score": round(calcularSimilaridade(descricao, p["descricao"]), 2)}
        for idP, p in bancoItensPerdidos.items()
        if calcularSimilaridade(descricao, p["descricao"]) >= 0.6
    ]

    if matches:
        match = matches[0]
        idAluno = bancoItensPerdidos[match["idPerdido"]].get("alunoId", "desconhecido")

        notificar(
            "MATCH_ENCONTRADO", "universidade",
            f"Possível correspondência encontrada:\n"
            f"  → Item achado: {descricao}\n"
            f"    ID: {itemId}\n"
            f"  → Item perdido: {match['descricaoPerdido']}\n"
            f"    ID: {match['idPerdido']}\n"
            f"  → Aluno: {idAluno}",
            matchId=match["idPerdido"],
            itemAchadoId=itemId,
            alunoId=idAluno
        )

        notificar(
            "MATCH_ENCONTRADO", "aluno",
            f"Seu item pode ter sido encontrado! ({descricao})",
            itemAchadoId=itemId
        )

    else:
        notificar("NOVO_ITEM_ACHADO", "universidade", f"Novo item achado: {descricao}", itemId=itemId)

    if imagemBytes:
        imagemUrl = uploadImageToFakeS3(imagemBytes, imagemNome)
        item["imagem"] = imagemUrl

    saveDictToJson(bancoItensAchados, os.path.join(os.path.dirname(__file__), "..", "data", "achados.json"))
    return {"id": itemId, "descricao": descricao, "matches": len(matches), "imagem": item["imagem"]}

# --- Consumidor da fila ---
def processarFilaItensAchados():
    """Simula o processamento assíncrono dos itens achados."""
    while not filaItensAchados.empty():
        item = filaItensAchados.get()
        print(f"[FILA] Processando item achado {item['id']} - {item['descricao']}")

# --- TESTE LOCAL ---
if __name__ == "__main__":
    print("\n=== TESTE DE REGISTRO DE ITENS ACHADOS ===")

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
        desc = f"{palavra} {corIngles} encontrada na biblioteca"
        imgBytes = makePlaceholderImage(f"{palavra}", corIngles)
        res = registrarItemAchado(desc, imagemBytes=imgBytes, imagemNome=f"{palavra}_{corIngles}.png")
        print("→", res)

    print("\n--- PROCESSANDO FILA ---")
    processarFilaItensAchados()

    print("\n--- NOTIFICAÇÕES ---")
    for n in drainNotifications():
        print(f"[{n['para'].upper()}] {n['mensagem']}")


