"""
Gateway de borda — Sistema 5 (Garra)
=====================================

Roda no notebook do Richard. Faz a ponte entre:
  - o Arduino Uno + ESP8266 (garra), via HTTP (polling)
  - o LavinMQ (AMQP), de onde vêm os comandos do joystick do Dudu
  - o Redis Cloud, onde o estado final é gravado pro Dashboard ler

Três tarefas assíncronas concorrentes, conforme exigido no trabalho:
  Tarefa 1 — servidor HTTP (aiohttp): o Arduino faz polling em /comando
  Tarefa 2 — consumidor AMQP (aio-pika): escuta a fila de comandos da garra
  Tarefa 3 — cliente Redis (redis.asyncio): grava status/iterações/timestamp

IMPORTANTE: os nomes de exchange/fila/routing key abaixo são placeholders.
Ajuste com a Vitória e o Felipe quando o padrão da turma for definido.
"""

import asyncio
import json
import logging
import os
from datetime import datetime, timezone

import aio_pika
import redis.asyncio as redis
from aiohttp import web
from dotenv import load_dotenv

load_dotenv()

# ---------------------------------------------------------------------------
# CONFIGURAÇÃO — vem do arquivo .env (veja .env.example)
# ---------------------------------------------------------------------------
ID_ALUNO = os.getenv("ID_ALUNO", "SEU_ID_AQUI")
NOME_DISPOSITIVO = "garra"

REDIS_URL = os.getenv("REDIS_URL", "redis://usuario:senha@host:porta/0")

LAVINMQ_URL = os.getenv("LAVINMQ_URL", "amqp://usuario:senha@host:porta/vhost")
EXCHANGE_NAME = os.getenv("EXCHANGE_NAME", "sensors_actuators_exchange")  # AJUSTAR
QUEUE_COMANDOS = os.getenv("QUEUE_COMANDOS", "fila_comandos_garra_sistema5")  # AJUSTAR
ROUTING_KEY_COMANDOS = os.getenv("ROUTING_KEY_COMANDOS", "garra.comando")  # AJUSTAR

HTTP_HOST = "0.0.0.0"
HTTP_PORT = int(os.getenv("HTTP_PORT", "8080"))

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("gateway_garra")

# ---------------------------------------------------------------------------
# ESTADO COMPARTILHADO EM MEMÓRIA
# (é o que o Arduino vai ler quando fizer o polling em /comando)
# ---------------------------------------------------------------------------
estado = {
    "comando_atual": "closed",
    "ultima_atualizacao": None,
}

redis_client: redis.Redis | None = None


# ---------------------------------------------------------------------------
# TAREFA 1 — Servidor HTTP assíncrono (Arduino faz polling aqui)
# ---------------------------------------------------------------------------
async def handle_get_comando(request: web.Request) -> web.Response:
    """O Arduino chama isso pra saber qual comando deve executar agora."""
    return web.json_response({"status": estado["comando_atual"]})


async def handle_post_confirmacao(request: web.Request) -> web.Response:
    try:
        dados = await request.json()
    except Exception:
        return web.json_response({"erro": "JSON inválido"}, status=400)

    status = dados.get("status")
    if status not in ("Aberta", "Fechada"):
        return web.json_response({"erro": "status deve ser 'Aberta' ou 'Fechada'"}, status=400)

    log.info("Confirmação recebida do simulador: %s", dados)
    await persistir_estado_redis(status)
    return web.json_response({"ok": True})

async def iniciar_servidor_http() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/comando", handle_get_comando)
    app.router.add_post("/confirmacao", handle_post_confirmacao)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, HTTP_HOST, HTTP_PORT)
    await site.start()
    log.info("Servidor HTTP escutando em http://%s:%s", HTTP_HOST, HTTP_PORT)
    return runner


# ---------------------------------------------------------------------------
# TAREFA 2 — Consumidor AMQP assíncrono (LavinMQ)
# ---------------------------------------------------------------------------
async def consumir_lavinmq() -> None:
    """Conecta ao LavinMQ e escuta comandos pra garra, com reconexão automática."""
    while True:
        try:
            connection = await aio_pika.connect_robust(LAVINMQ_URL)
            async with connection:
                channel = await connection.channel()
                exchange = await channel.declare_exchange(
                    EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True
                )
                queue = await channel.declare_queue(QUEUE_COMANDOS, durable=True)
                await queue.bind(exchange, routing_key=ROUTING_KEY_COMANDOS)

                log.info("Conectado ao LavinMQ. Escutando fila '%s'...", QUEUE_COMANDOS)

                async with queue.iterator() as queue_iter:
                    async for message in queue_iter:
                        async with message.process():
                            await processar_mensagem_comando(message.body)

        except (aio_pika.exceptions.AMQPConnectionError, ConnectionError) as e:
            log.warning("Conexão com LavinMQ perdida (%s). Reconectando em 5s...", e)
            await asyncio.sleep(5)
        except Exception as e:
            log.exception("Erro inesperado no consumidor AMQP: %s", e)
            await asyncio.sleep(5)


async def processar_mensagem_comando(body: bytes) -> None:
    try:
        payload = json.loads(body.decode())
    except (json.JSONDecodeError, UnicodeDecodeError):
        log.warning("Mensagem AMQP não é JSON válido: %s", body)
        return

    # Joystick manda direção → garra traduz para Aberta/Fechada
    direcao = payload.get("comando") or payload.get("status")
    
    if direcao in ("RIGHT", "UP", "Direita", "Cima", "open"):
        comando = "Aberta"
    elif direcao in ("LEFT", "DOWN", "Esquerda", "Baixo", "closed"):
        comando = "Fechada"
    else:
        log.warning("Joystick parado: %s", payload)
        return

    log.info("Joystick: %s → Garra: %s", direcao, comando)
    estado["comando_atual"] = comando
    estado["ultima_atualizacao"] = datetime.now(timezone.utc).isoformat()
    await persistir_estado_redis(comando)


# ---------------------------------------------------------------------------
# TAREFA 3 — Cliente de persistência Redis
# ---------------------------------------------------------------------------
async def conectar_redis() -> redis.Redis:
    global redis_client
    while True:
        try:
            redis_client = redis.from_url(REDIS_URL, decode_responses=True)
            await redis_client.ping()
            log.info("Conectado ao Redis Cloud.")
            return redis_client
        except Exception as e:
            log.warning("Falha ao conectar no Redis (%s). Tentando de novo em 5s...", e)
            await asyncio.sleep(5)


async def persistir_estado_redis(status: str) -> None:
    global redis_client
    if redis_client is None:
        redis_client = await conectar_redis()

    try:
        async with redis_client.pipeline(transaction=True) as pipe:
            pipe.set("sistema5:garra", status)          # chave oficial da turma
            pipe.incr("total_leituras_turma")           # contador global
            await pipe.execute()
        log.info("Redis atualizado: sistema5:garra = %s", status)
    except Exception as e:
        log.warning("Falha ao gravar no Redis (%s). Reconectando...", e)
        redis_client = await conectar_redis()


# ---------------------------------------------------------------------------
# ORQUESTRAÇÃO
# ---------------------------------------------------------------------------
async def main() -> None:
    await conectar_redis()
    http_runner = await iniciar_servidor_http()

    try:
        await consumir_lavinmq()
    finally:
        await http_runner.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Gateway encerrado.")
