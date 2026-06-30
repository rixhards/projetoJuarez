# Guia: Diagrama Arquitetural no Excalidraw

> **Entregável 3** — Diagrama de sequência/fluxo detalhando o caminho de um pacote desde o sensor até o Redis Cloud.  
> O professor disse que cada um desenha o seu e alguém fica responsável por montar o todo.  
> Este guia é para a **parte do Richard (Gateway de Borda — Garra)**.

---

## Acesse o Excalidraw

🔗 [https://excalidraw.com](https://excalidraw.com) — abre direto no navegador, sem login.

---

## Elementos a Desenhar

Monte o diagrama com **5 caixas** conectadas por **setas rotuladas**. Siga a ordem abaixo, da esquerda para a direita (ou de cima para baixo):

---

### Caixa 1 — Joystick (Dudu)

| Propriedade | Valor |
|-------------|-------|
| **Forma**   | Retângulo com cantos arredondados |
| **Cor de fundo** | 🟦 Azul claro (`#a5d8ff`) |
| **Texto**   | `Joystick (Dudu)` |
| **Subtexto**| `Sistema 5 — Sensor` |

---

### Seta 1→2: Joystick → LavinMQ

| Propriedade | Valor |
|-------------|-------|
| **Direção** | → (esquerda para direita) |
| **Rótulo**  | `Publica comando via AMQPS` |
| **Subtexto**| `exchange: sensors_actuators_exchange` |
|             | `routing_key: sistema5.atuador.garra` |
|             | `payload: {"comando": "ABRINDO"}` |

---

### Caixa 2 — LavinMQ (CloudAMQP)

| Propriedade | Valor |
|-------------|-------|
| **Forma**   | Retângulo |
| **Cor de fundo** | 🟧 Laranja claro (`#ffd8a8`) |
| **Texto**   | `LavinMQ (CloudAMQP)` |
| **Subtexto**| `Exchange TOPIC + Fila: fila_joystick` |
| **Ícone**   | (opcional) 📨 |

---

### Seta 2→3: LavinMQ → Gateway

| Propriedade | Valor |
|-------------|-------|
| **Direção** | → |
| **Rótulo**  | `Consome fila via AMQPS` |
| **Subtexto**| `aio-pika com connect_robust()` |
|             | `reconexão automática a cada 5s` |

---

### Caixa 3 — Gateway de Borda (Richard)

> **Esta é a caixa central e mais importante do seu diagrama.**

| Propriedade | Valor |
|-------------|-------|
| **Forma**   | Retângulo GRANDE (maior que as outras) |
| **Cor de fundo** | 🟩 Verde claro (`#b2f2bb`) |
| **Texto principal** | `Gateway de Borda (Python)` |
| **Subtexto** | `Notebook do Richard` |

**Dentro da caixa**, desenhe **3 sub-blocos menores** para representar as tarefas assíncronas:

```
┌─────────────────────────────────────────────┐
│         Gateway de Borda (Python)           │
│         Notebook do Richard                 │
│                                             │
│  ┌─────────────┐ ┌───────────┐ ┌─────────┐ │
│  │ Tarefa 1    │ │ Tarefa 2  │ │Tarefa 3 │ │
│  │ HTTP Server │ │ AMQP      │ │ Redis   │ │
│  │ aiohttp     │ │ aio-pika  │ │ Client  │ │
│  │ :8080       │ │           │ │         │ │
│  └─────────────┘ └───────────┘ └─────────┘ │
│                                             │
│     asyncio event loop (concorrente)        │
└─────────────────────────────────────────────┘
```

---

### Seta 3→4 (ida e volta): Gateway ↔ Arduino/ESP

São **DUAS setas** (bidirecional):

**Seta de ida (Gateway → Arduino):**

| Propriedade | Valor |
|-------------|-------|
| **Direção** | ← (Gateway responde ao Arduino) |
| **Rótulo**  | `GET /comando → {"status": "Aberta"}` |
| **Subtexto**| `HTTP polling a cada 2s` |

**Seta de volta (Arduino → Gateway):**

| Propriedade | Valor |
|-------------|-------|
| **Direção** | → (Arduino confirma execução) |
| **Rótulo**  | `POST /confirmacao → {"status": "Aberta"}` |

---

### Caixa 4 — Arduino/ESP (Simulador)

| Propriedade | Valor |
|-------------|-------|
| **Forma**   | Retângulo com cantos arredondados |
| **Cor de fundo** | 🟪 Roxo claro (`#d0bfff`) |
| **Texto**   | `Arduino + ESP8266` |
| **Subtexto**| `(Simulador Python)` |
|             | `Servo SG90 — Garra` |

---

### Seta 3→5: Gateway → Redis Cloud

| Propriedade | Valor |
|-------------|-------|
| **Direção** | ↓ (para baixo, saindo do Gateway) |
| **Rótulo**  | `Grava estado via Redis` |
| **Subtexto**| `SET sistema5:garra "Aberta"` |
|             | `INCR total_leituras_turma` |
|             | `Pipeline transacional` |

---

### Caixa 5 — Redis Cloud

| Propriedade | Valor |
|-------------|-------|
| **Forma**   | Cilindro (banco de dados) ou retângulo |
| **Cor de fundo** | 🟥 Vermelho claro (`#ffc9c9`) |
| **Texto**   | `Redis Cloud` |
| **Subtexto**| `Chave: sistema5:garra` |

---

### Seta 5→6: Redis → Dashboard

| Propriedade | Valor |
|-------------|-------|
| **Direção** | ↓ |
| **Rótulo**  | `Lê estado` |

---

### Caixa 6 — Dashboard (Vitória)

| Propriedade | Valor |
|-------------|-------|
| **Forma**   | Retângulo |
| **Cor de fundo** | 🟡 Amarelo claro (`#ffec99`) |
| **Texto**   | `Dashboard (Vitória)` |
| **Subtexto**| `Exibe estado em tempo real` |

---

## Layout Sugerido

Organize da seguinte forma no canvas:

```
    [Joystick]  ──AMQPS──▶  [LavinMQ]  ──AMQPS──▶  [Gateway]  ◀──HTTP──▶  [Arduino]
        (Dudu)                                          │
                                                        │ Redis
                                                        ▼
                                                  [Redis Cloud]
                                                        │
                                                        ▼
                                                  [Dashboard]
                                                   (Vitória)
```

---

## Dicas de Formatação no Excalidraw

1. **Fontes**: Use "Hand-drawn" para um visual mais agradável em trabalhos acadêmicos.
2. **Setas**: Use setas com ponta preenchida, estilo "round".
3. **Cores**: Use as cores sugeridas acima para diferenciar cada componente.
4. **Agrupamento**: Selecione todos os elementos e use `Ctrl+G` para agrupar.
5. **Exportar**: `Menu > Export image > PNG` (ou SVG para qualidade vetorial).
6. **Texto nos rótulos**: Clique duas vezes na seta para adicionar texto ao rótulo.

---

## Para o Diagrama Completo do Grupo

O professor pediu que cada um desenhe o seu e depois alguém monte o todo.  
Ao exportar, salve como **`.excalidraw`** (formato nativo) para que o responsável  
pela montagem possa importar seu diagrama e integrá-lo com os dos outros colegas.

> **Dica**: No Excalidraw, vá em `Menu > Export to file` para salvar o `.excalidraw`.
