"""
Simulador do Arduino — Sistema 5 (Garra)
==========================================
Substitui o hardware real do Arduino + ESP-01 + servo SG90.
Faz polling no gateway exatamente como o Arduino faria,
e imprime a ação que seria executada pelo servo.
"""

import asyncio
import aiohttp

GATEWAY_URL = "http://10.2.179.16:8080"
INTERVALO_POLLING = 2

estado_atual = "Fechada" 


async def buscar_comando(session: aiohttp.ClientSession) -> str | None:
    try:
        async with session.get(f"{GATEWAY_URL}/comando", timeout=aiohttp.ClientTimeout(total=3)) as resp:
            dados = await resp.json()
            return dados.get("status")
    except Exception as e:
        print(f"[ERRO] Falha ao buscar comando: {e}")
        return None


async def confirmar_execucao(session: aiohttp.ClientSession, status: str) -> None:
    try:
        async with session.post(
            f"{GATEWAY_URL}/confirmacao",
            json={"status": status},  # "Aberta" ou "Fechada"
            timeout=aiohttp.ClientTimeout(total=3)
        ) as resp:
            await resp.json()
    except Exception as e:
        print(f"[ERRO] Falha ao confirmar execução: {e}")


async def main():
    global estado_atual
    print("=== Simulador do Arduino (Garra) iniciado ===")
    print(f"Conectado ao gateway em {GATEWAY_URL}")
    print(f"Polling a cada {INTERVALO_POLLING}s\n")

    async with aiohttp.ClientSession() as session:
        while True:
            novo_comando = await buscar_comando(session)

            if novo_comando and novo_comando != estado_atual:
                estado_atual = novo_comando

                if novo_comando == "Aberta":
                    print(f"[SERVO] Abrindo garra...  (0° → 90°)  ✅")
                else:
                    print(f"[SERVO] Fechando garra... (90° → 0°)  ✅")

                await confirmar_execucao(session, novo_comando)
                print(f"[OK] Confirmação enviada ao gateway: {novo_comando}\n")

            await asyncio.sleep(INTERVALO_POLLING)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nSimulador encerrado.")