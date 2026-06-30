# Gateway de Borda — Sistema 5 (Garra)

> **Aluno:** Richard — RA 1135300  
> **Disciplina:** Computação Distribuída  
> **Sistema:** 5 — Garra robótica controlada por Joystick  
> **Papel:** Gateway de borda (ponte entre o Arduino/ESP e os serviços em nuvem)

---

## Sumário

1. [Visão Geral](#visão-geral)
2. [Arquitetura do Loop Assíncrono](#arquitetura-do-loop-assíncrono)
3. [IDs de Conexão](#ids-de-conexão)
4. [Como Rodar](#como-rodar)
5. [Estrutura de Arquivos](#estrutura-de-arquivos)
6. [Diagrama de Fluxo](#diagrama-de-fluxo)

---

## Visão Geral

O Gateway de Borda roda no notebook do Richard e faz a ponte entre três mundos:

| Componente          | Protocolo | Direção                |
|---------------------|-----------|------------------------|
| Arduino/ESP (Garra) | HTTP      | ← Arduino faz polling  |
| LavinMQ (Joystick)  | AMQP      | → Gateway consome fila |
| Redis Cloud          | Redis     | → Gateway grava estado |

O Dashboard da turma lê o Redis Cloud para exibir o estado em tempo real.

---

## Arquitetura do Loop Assíncrono

O gateway utiliza **`asyncio`** (biblioteca padrão do Python) para rodar **três tarefas concorrentes** dentro de um único processo, sem threads. Isso é feito através de um *event loop* que multiplexa I/O de forma cooperativa.

### Como funciona o event loop

```
┌─────────────────────────────────────────────────────────────┐
│                     asyncio.run(main())                     │
│                                                             │
│   ┌─────────────────┐  ┌──────────────┐  ┌──────────────┐  │
│   │  TAREFA 1        │  │  TAREFA 2     │  │  TAREFA 3    │  │
│   │  Servidor HTTP   │  │  Consumidor   │  │  Cliente     │  │
│   │  (aiohttp)       │  │  AMQP         │  │  Redis       │  │
│   │                  │  │  (aio-pika)   │  │  (redis.     │  │
│   │  Escuta :8080    │  │  Escuta fila  │  │   asyncio)   │  │
│   │  Responde GET    │  │  LavinMQ      │  │  Grava       │  │
│   │  /comando e POST │  │               │  │  estado      │  │
│   │  /confirmacao    │  │               │  │              │  │
│   └─────────────────┘  └──────────────┘  └──────────────┘  │
│                                                             │
│          Todas compartilham o mesmo event loop               │
│          e o dicionário `estado` em memória                  │
└─────────────────────────────────────────────────────────────┘
```

### Detalhes de cada tarefa

#### Tarefa 1 — Servidor HTTP (`aiohttp`)

- Expõe o endpoint `GET /comando` para o Arduino fazer polling.
- Expõe o endpoint `POST /confirmacao` para o Arduino confirmar execução.
- Usa `aiohttp.web`, que é totalmente assíncrono — cada request é tratada como uma coroutine sem bloquear as outras tarefas.

```python
async def iniciar_servidor_http() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/comando", handle_get_comando)
    app.router.add_post("/confirmacao", handle_post_confirmacao)
    # ... inicia TCPSite na porta 8080
```

#### Tarefa 2 — Consumidor AMQP (`aio-pika`)

- Conecta ao LavinMQ (CloudAMQP) via protocolo AMQPS.
- Declara a exchange `sensors_actuators_exchange` (tipo TOPIC) e a fila `fila_joystick`.
- Escuta mensagens com a routing key `sistema5.atuador.garra`.
- Quando recebe um comando do joystick do Dudu, traduz a direção para `"Aberta"` ou `"Fechada"` e atualiza o estado em memória.
- Possui **reconexão automática** com retry a cada 5 segundos.

```python
async def consumir_lavinmq() -> None:
    while True:
        try:
            connection = await aio_pika.connect_robust(LAVINMQ_URL)
            # ... declara exchange, fila, bind e itera mensagens
        except (AMQPConnectionError, ConnectionError):
            await asyncio.sleep(5)  # reconexão automática
```

#### Tarefa 3 — Cliente Redis (`redis.asyncio`)

- Conecta ao Redis Cloud usando a URL com autenticação.
- Grava o estado da garra na chave `sistema5:garra` (padrão da turma).
- Incrementa o contador global `total_leituras_turma`.
- Usa **pipeline transacional** para garantir atomicidade das duas operações.
- Possui reconexão automática em caso de falha.

```python
async def persistir_estado_redis(status: str) -> None:
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.set("sistema5:garra", status)
        pipe.incr("total_leituras_turma")
        await pipe.execute()
```

### Orquestração no `main()`

A função `main()` é o ponto de entrada. Ela:
1. Conecta ao Redis (Tarefa 3 — inicialização).
2. Inicia o servidor HTTP (Tarefa 1 — fica escutando em background).
3. Entra no loop do consumidor AMQP (Tarefa 2 — loop infinito).

As três tarefas são **concorrentes** mas **não paralelas** — compartilham o mesmo event loop do `asyncio`, cedendo controle nos pontos de I/O (`await`).

```python
async def main() -> None:
    await conectar_redis()          # Tarefa 3 — init
    http_runner = await iniciar_servidor_http()  # Tarefa 1 — background
    try:
        await consumir_lavinmq()    # Tarefa 2 — loop principal
    finally:
        await http_runner.cleanup()
```

---

## IDs de Conexão

Os IDs de conexão garantem que cada componente se identifique e se autentique corretamente nos serviços distribuídos. No projeto, utilizamos os seguintes:

### 1. Redis Cloud

| Parâmetro       | Valor (template)                                    |
|-----------------|-----------------------------------------------------|
| **Protocolo**   | `redis://`                                          |
| **Usuário**     | `default` (usuário padrão do Redis Cloud)           |
| **Senha**       | Fornecida pelo Redis Cloud no momento da criação     |
| **Host**        | `*.db.redis.io` (endpoint atribuído pelo provedor)  |
| **Porta**       | `15899` (porta TLS atribuída)                       |
| **Database**    | Não especificado (usa default `0`)                  |

A URL completa é montada no formato:
```
redis://default:<SENHA>@<HOST>:<PORTA>
```

Essa URL é usada pela biblioteca `redis.asyncio` para abrir uma conexão autenticada. O método `from_url()` faz o parse e o `ping()` valida que a conexão está ativa:

```python
redis_client = redis.from_url(REDIS_URL, decode_responses=True)
await redis_client.ping()  # valida autenticação
```

### 2. LavinMQ (CloudAMQP)

| Parâmetro       | Valor (template)                                          |
|-----------------|-----------------------------------------------------------|
| **Protocolo**   | `amqps://` (AMQP com TLS)                                |
| **Usuário**     | Fornecido pelo CloudAMQP (ex: `xnkqxuir`)                |
| **Senha**       | Token gerado pelo CloudAMQP                               |
| **Host**        | `*.lmq.cloudamqp.com`                                    |
| **Virtual Host**| Mesmo valor do usuário (padrão CloudAMQP)                 |

A URL completa segue o formato:
```
amqps://<USUARIO>:<SENHA>@<HOST>/<VHOST>
```

O `aio-pika` usa `connect_robust()` que, além de autenticar, mantém reconexão automática:

```python
connection = await aio_pika.connect_robust(LAVINMQ_URL)
```

### 3. HTTP (Arduino ↔ Gateway) — Identificação simplificada

A conexão entre o Arduino (ou simulador) e o Gateway é feita via HTTP local na rede:

| Parâmetro       | Valor                                   |
|-----------------|-----------------------------------------|
| **Protocolo**   | `http://`                               |
| **Host**        | IP local do notebook (ex: `10.2.179.16`)|
| **Porta**       | `8080`                                  |
| **Endpoints**   | `GET /comando`, `POST /confirmacao`     |

Não há autenticação nessa camada (rede local confiável), mas o JSON trocado identifica o estado:

```json
// GET /comando → resposta:
{"status": "Aberta"}

// POST /confirmacao → corpo enviado:
{"status": "Aberta"}
```

### Resumo visual dos IDs

```
Arduino/ESP ──HTTP──▶ Gateway ──AMQPS──▶ LavinMQ (CloudAMQP)
  (IP:porta)          (0.0.0.0:8080)    (usuario:senha@host/vhost)
                          │
                          └──redis://──▶ Redis Cloud
                                        (default:senha@host:porta)
```

---

## Como Rodar

### Pré-requisitos

- Python 3.11+
- Conta no Redis Cloud (grátis)
- Conta no CloudAMQP/LavinMQ (grátis)

### Passo a passo

```bash
# 1. Clone o repositório
git clone <URL_DO_REPO>
cd ProjetoFinalCompDist

# 2. Crie o ambiente virtual e instale dependências
cd gateway-garra
python3 -m venv venv
source venv/bin/activate      # Linux/Mac
pip install -r requirements.txt

# 3. Configure o .env
cp .env.example .env
# Edite o .env com suas credenciais reais

# 4. Rode o gateway
python gateway_garra.py

# 5. (Outro terminal) Rode o simulador do Arduino
python simulador_arduino.py

# 6. (Outro terminal) Teste enviando um comando via LavinMQ
cd ../tests
python test_publicar_comando.py open
```

---

## Estrutura de Arquivos

```
ProjetoFinalCompDist/
├── .gitignore
├── README.md                          ← esta documentação
├── gateway-garra/
│   ├── .env                           ← credenciais REAIS (não versionar)
│   ├── .env.example                   ← template sem credenciais
│   ├── gateway_garra.py               ← código principal do gateway
│   ├── simulador_arduino.py           ← substitui o Arduino+ESP real
│   └── requirements.txt               ← dependências Python
└── tests/
    ├── simulador_dudu.py              ← simula joystick publicando na fila
    └── test_publicar_comando.py       ← teste direto de publicação AMQP
```

---

## Diagrama de Fluxo

O diagrama abaixo mostra o caminho completo de um comando, desde o Joystick do Dudu até o Dashboard:

```
  ┌───────────────┐        AMQPS          ┌──────────────────┐
  │   Joystick    │ ───────────────────▶  │    LavinMQ        │
  │   (Dudu)      │   publica comando     │   (CloudAMQP)     │
  │   Sistema 5   │   na exchange TOPIC   │                    │
  └───────────────┘                       └────────┬───────────┘
                                                   │
                                          consome fila (AMQPS)
                                                   │
                                                   ▼
  ┌───────────────┐       HTTP polling    ┌──────────────────┐
  │  Arduino/ESP  │ ◀──────────────────── │   Gateway de     │
  │  (Simulador)  │   GET /comando        │   Borda (Python) │
  │  Servo SG90   │ ──────────────────▶   │   Notebook do    │
  │               │   POST /confirmacao   │   Richard        │
  └───────────────┘                       └────────┬───────────┘
                                                   │
                                          grava estado (Redis)
                                                   │
                                                   ▼
                                          ┌──────────────────┐
                                          │   Redis Cloud     │
                                          │   sistema5:garra  │
                                          └────────┬───────────┘
                                                   │
                                            lê estado (Redis)
                                                   │
                                                   ▼
                                          ┌──────────────────┐
                                          │   Dashboard       │
                                          │   (Vitória)       │
                                          └──────────────────┘
```

> Para o diagrama formal de entrega, veja o arquivo **`DIAGRAMA_EXCALIDRAW.md`** com instruções detalhadas de como montar no Excalidraw.
