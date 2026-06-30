"""
Simula o joystick do Dudu publicando na fila dele.
Uso:
    python3 simular_dudu.py ABRINDO
    python3 simular_dudu.py FECHANDO
    python3 simular_dudu.py PARADO
"""
import asyncio
import json
import sys
import aio_pika

LAVINMQ_URL = "amqps://xnkqxuir:A70tNQLrg_T3_GnRxKULAveH_pRUaFCl@jaragua.lmq.cloudamqp.com/xnkqxuir"
QUEUE_NAME = "fila_joystick"

async def publicar(comando: str):
    connection = await aio_pika.connect_robust(LAVINMQ_URL)
    async with connection:
        channel = await connection.channel()
        queue = await channel.declare_queue(QUEUE_NAME, durable=True)
        
        payload = {"comando": comando}
        await channel.default_exchange.publish(
            aio_pika.Message(body=json.dumps(payload).encode()),
            routing_key=QUEUE_NAME,
        )
        print(f"[DUDU] Joystick publicou na fila '{QUEUE_NAME}': {payload}")

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("ABRINDO", "FECHANDO", "PARADO"):
        print("Uso: python3 simular_dudu.py [ABRINDO|FECHANDO|PARADO]")
        sys.exit(1)
    asyncio.run(publicar(sys.argv[1]))