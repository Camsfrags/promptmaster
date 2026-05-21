# 🧠 Prompt Master

Agent CLI especializado em **construir prompts production-grade** para LLMs (Claude, GPT, etc), seguindo as melhores práticas de prompt engineering da Anthropic.

Você descreve em **português** o que precisa. Ele entrega o **prompt em inglês**, estruturado com XML tags, few-shot examples, output format e guardrails. E ainda **roda o prompt num input de exemplo** pra você ver o resultado antes de levar pra produção.

---

## ✨ O que ele faz

- 🇧🇷 → 🇺🇸 Você fala PT-BR, ele entrega prompt em EN (prompts em inglês performam melhor).
- 🏗️ Aplica anatomia completa: role, context, task, inputs, output format, examples, guardrails.
- 🧪 **Gera + testa**: produz um input de exemplo realista e roda o prompt pra você ver o output.
- 🔁 **Refinamento conversacional**: critique e ele melhora.
- 💾 Histórico persistente em `~/.local/share/promptmaster/history/`.
- 🎨 Output bonito no terminal com `rich`.

---

## 📦 Instalação

```bash
cd promptmaster
pip install -e .
```

Isso instala dois comandos equivalentes: `promptmaster` e `pm` (atalho).

> **Requer Python 3.10+**

---

## 🔑 Configuração da API Key

A resolução segue esta ordem de prioridade:

1. **Variável de ambiente** `ANTHROPIC_API_KEY` (recomendado)
2. **Arquivo de config** em `~/.config/promptmaster/config.toml`

### Opção 1: env var

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

### Opção 2: arquivo de config

```bash
promptmaster init
```

---

## 🚀 Uso

### Modo interativo (recomendado)

```bash
promptmaster
# ou simplesmente:
pm
```

Ele abre o REPL, pede a descrição da tarefa, gera o prompt, oferece testar, e abre loop pra refinar.

### Modo one-shot (passa a tarefa direto)

```bash
pm new "Quero um prompt que analise transcripts de discovery e extraia JTBD em formato JSON estruturado"
```

### Sem teste (mais rápido, só gera)

```bash
pm new "..." --no-test
```

### Histórico

```bash
pm history              # lista os últimos 20
pm history 3            # abre o terceiro item
pm history 20260521-143022   # abre por timestamp
```

---

## 🧩 Estrutura do projeto

```
promptmaster/
├── pyproject.toml
├── README.md
└── src/promptmaster/
    ├── __init__.py
    ├── cli.py              # CLI Click + Rich
    ├── agent.py            # Lógica de chamadas à API
    ├── config.py           # Resolução de API key + paths
    ├── history.py          # Persistência de prompts gerados
    └── prompts/
        ├── system.md           # ← System prompt do Prompt Master (edite aqui pra evoluir)
        └── input_generator.md  # ← System prompt do gerador de inputs de teste
```

> 💡 **Tip:** os system prompts estão em `.md` separados do código — você pode iterar no comportamento do agent sem mexer em Python. Reinstalar não é necessário (lê em runtime via `importlib.resources`).

---

## 🛠️ Modelo usado

Por padrão: `claude-sonnet-4-6` (o sweet spot atual de custo/qualidade).

Pra trocar, edite `~/.config/promptmaster/config.toml`:

```toml
[anthropic]
api_key = "sk-ant-..."
model = "claude-opus-4-7"
```

---

## 🗺️ Roadmap (ideias pra próximas versões)

- [ ] Comando `pm eval` — rodar o mesmo prompt N vezes pra checar consistência
- [ ] Comando `pm critique <arquivo>` — auditar um prompt existente
- [ ] Export pra Anthropic Console (deep-link com prompt + variables)
- [ ] Templates por domínio (discovery, copy, code review, RAG, etc)
- [ ] Multi-modelo: testar o mesmo prompt em Sonnet vs Opus vs Haiku side-by-side

---

Built with ❤️ for Cams / Climb Strategy.
