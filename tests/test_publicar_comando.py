"""
Script de teste — simula o comando que vai vir do joystick do Dudu via LavinMQ.

Use isso pra testar o gateway_garra.py sozinho, sem precisar do hardware
do Dudu pronto ainda. Quando ele terminar o dele, esse script pode ser
descartado (ou mantido só pra debug).

Uso:
    python test_publicar_comando.py open
    python test_publicar_comando.py closed
"""

import asyncio
import json
import os
import sys

import aio_pika
from dotenv import load_dotenv

load_dotenv()

LAVINMQ_URL = os.getenv("LAVINMQ_URL", "amqp://usuario:senha@host:porta/vhost")
EXCHANGE_NAME = os.getenv("EXCHANGE_NAME", "sensors_actuators_exchange")
ROUTING_KEY_COMANDOS = os.getenv("ROUTING_KEY_COMANDOS", "garra.comando")


async def publicar(comando: str) -> None:
    connection = await aio_pika.connect_robust(LAVINMQ_URL)
    async with connection:
        channel = await connection.channel()
        exchange = await channel.declare_exchange(
            EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True
        )
        mensagem = json.dumps({"status": comando})
        await exchange.publish(
            aio_pika.Message(body=mensagem.encode()),
            routing_key=ROUTING_KEY_COMANDOS,
        )
        print(f"Comando '{comando}' publicado na exchange '{EXCHANGE_NAME}'.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("open", "closed"):
        print("Uso: python test_publicar_comando.py [open|closed]")
        sys.exit(1)

    asyncio.run(publicar(sys.argv[1]))
