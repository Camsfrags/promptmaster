"""Command-line interface for Prompt Master."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.syntax import Syntax

from . import __version__, config, history
from .agent import GenerationResult, PromptMasterAgent

console = Console()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require_api_key() -> str:
    api_key = config.get_api_key()
    if not api_key:
        console.print(
            "[bold red]Erro:[/] não encontrei a API key da Anthropic.\n"
            "Configure de uma destas formas:\n"
            "  1. [cyan]export ANTHROPIC_API_KEY=sk-ant-...[/cyan]\n"
            "  2. [cyan]promptmaster init[/cyan]  (salva em ~/.config/promptmaster/config.toml)"
        )
        sys.exit(1)
    return api_key


def _print_generated(result: GenerationResult) -> None:
    """Render a GenerationResult nicely to the terminal."""
    if result.generated_prompt:
        console.print()
        console.print(
            Panel(
                Syntax(result.generated_prompt, "xml", theme="monokai", word_wrap=True),
                title="[bold green]📝 Prompt Gerado (EN)[/bold green]",
                border_style="green",
            )
        )
    if result.rationale:
        console.print()
        console.print(
            Panel(
                Markdown(result.rationale),
                title="[bold cyan]💭 Decisões de Design[/bold cyan]",
                border_style="cyan",
            )
        )
    if not result.generated_prompt and not result.rationale:
        # Agent asked clarifying questions
        console.print()
        console.print(Markdown(result.raw_response))


def _run_test_flow(agent: PromptMasterAgent, generated_prompt: str) -> tuple[dict, str] | tuple[None, None]:
    """If user wants, generate sample inputs and execute the prompt. Returns (inputs, output) or (None, None)."""
    if not Confirm.ask("\n[yellow]🧪 Quer testar o prompt agora com um input de exemplo?[/yellow]", default=True):
        return None, None

    with console.status("[bold cyan]Gerando input de exemplo realista..."):
        sample_inputs = agent.generate_sample_inputs(generated_prompt)

    if sample_inputs:
        console.print()
        console.print(
            Panel(
                Syntax(
                    json.dumps(sample_inputs, indent=2, ensure_ascii=False),
                    "json",
                    theme="monokai",
                    word_wrap=True,
                ),
                title="[bold magenta]🎲 Input de Exemplo[/bold magenta]",
                border_style="magenta",
            )
        )
    else:
        console.print("[dim]O prompt não tem variáveis {{...}}, vou executá-lo direto.[/dim]")

    with console.status("[bold cyan]Executando prompt com Claude..."):
        output = agent.run_generated_prompt(generated_prompt, sample_inputs)

    console.print()
    console.print(
        Panel(
            Markdown(output),
            title="[bold yellow]✨ Output do Prompt[/bold yellow]",
            border_style="yellow",
        )
    )
    return sample_inputs, output


def _maybe_save(
    *,
    task_description: str,
    result: GenerationResult,
    sample_inputs: dict | None,
    sample_output: str | None,
) -> None:
    if not result.generated_prompt:
        return
    if not Confirm.ask("\n[dim]Salvar no histórico?[/dim]", default=True):
        return
    path = history.save_prompt(
        task_description=task_description,
        generated_prompt=result.generated_prompt,
        rationale=result.rationale,
        sample_inputs=sample_inputs,
        sample_output=sample_output,
    )
    console.print(f"[dim]💾 Salvo em {path}[/dim]")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

@click.group(invoke_without_command=True)
@click.version_option(__version__, prog_name="promptmaster")
@click.pass_context
def main(ctx: click.Context) -> None:
    """Prompt Master — agent que constrói prompts production-grade pra LLMs.

    Sem subcomando, abre o modo interativo (equivalente a `promptmaster new`).
    """
    if ctx.invoked_subcommand is None:
        ctx.invoke(new)


@main.command()
@click.argument("task", required=False)
@click.option("--no-test", is_flag=True, help="Pula a etapa de teste com input de exemplo.")
@click.option("--no-stream", is_flag=True, help="Desativa streaming da resposta.")
def new(task: str | None, no_test: bool, no_stream: bool) -> None:
    """Cria um novo prompt. TASK é a descrição do que você quer (opcional)."""
    api_key = _require_api_key()
    agent = PromptMasterAgent(api_key=api_key)

    console.print(
        Panel.fit(
            "[bold]🧠 Prompt Master[/bold] — vou te ajudar a construir um prompt em inglês.\n"
            "[dim]Conversa em PT-BR. Prompt gerado em EN. Saída do prompt no idioma que ele pedir.[/dim]",
            border_style="blue",
        )
    )

    if not task:
        console.print("\n[bold]O que você precisa que o prompt faça?[/bold]")
        console.print("[dim](Descreva a tarefa, o contexto, a audiência. Quanto mais detalhe, melhor.)[/dim]\n")
        task = Prompt.ask("[cyan]>>>[/cyan]")
        if not task.strip():
            console.print("[red]Descrição vazia. Saindo.[/red]")
            return

    # First turn
    _send_turn(agent, task, stream=not no_stream)
    result = agent.parse_last_response()
    assert result is not None

    # Refinement loop
    while True:
        if result.needs_clarification:
            # Agent asked clarifying questions
            follow_up = Prompt.ask("\n[cyan]Sua resposta (ou 'sair')[/cyan]")
            if follow_up.strip().lower() in {"sair", "exit", "quit"}:
                return
            _send_turn(agent, follow_up, stream=not no_stream)
            result = agent.parse_last_response()
            assert result is not None
            continue

        # We have a generated prompt. Offer test + refine + save.
        sample_inputs: dict | None = None
        sample_output: str | None = None
        if not no_test and result.generated_prompt:
            sample_inputs, sample_output = _run_test_flow(agent, result.generated_prompt)

        _maybe_save(
            task_description=task,
            result=result,
            sample_inputs=sample_inputs,
            sample_output=sample_output,
        )

        console.print("\n[bold]Quer refinar?[/bold] [dim](descreva o ajuste, ou 'sair')[/dim]")
        follow_up = Prompt.ask("[cyan]>>>[/cyan]", default="sair", show_default=False)
        if follow_up.strip().lower() in {"sair", "exit", "quit", ""}:
            console.print("\n[green]✓ Pronto! Bom prompt aí. 👋[/green]")
            return
        _send_turn(agent, follow_up, stream=not no_stream)
        result = agent.parse_last_response()
        assert result is not None


def _send_turn(agent: PromptMasterAgent, message: str, *, stream: bool) -> None:
    """Send a message to the agent and render the response (streamed or buffered)."""
    if stream:
        console.print("\n[dim]Prompt Master:[/dim]\n")
        try:
            for chunk in agent.chat_stream(message):
                console.print(chunk, end="", soft_wrap=True)
            console.print()  # newline at end
        except KeyboardInterrupt:
            console.print("\n[red]Interrompido.[/red]")
            sys.exit(130)
        result = agent.parse_last_response()
        if result and result.generated_prompt:
            _print_generated(result)
    else:
        with console.status("[bold cyan]Prompt Master pensando..."):
            result = agent.chat(message)
        _print_generated(result)


@main.command()
def init() -> None:
    """Configura a API key da Anthropic em ~/.config/promptmaster/config.toml."""
    existing = config.config_file()
    if existing.exists():
        if not Confirm.ask(f"[yellow]Já existe config em {existing}. Sobrescrever?[/yellow]", default=False):
            return
    api_key = Prompt.ask("[cyan]Cole sua ANTHROPIC_API_KEY[/cyan]", password=True)
    if not api_key.strip().startswith("sk-ant-"):
        console.print("[yellow]Aviso: a key não começa com 'sk-ant-'. Continuando mesmo assim.[/yellow]")
    path = config.write_initial_config(api_key.strip())
    console.print(f"[green]✓ Salvo em {path} (permissões 600)[/green]")
    console.print("[dim]Lembrete: a env var ANTHROPIC_API_KEY, se definida, tem prioridade.[/dim]")


@main.command(name="history")
@click.option("-n", "--limit", default=20, help="Quantos itens mostrar (default: 20).")
@click.argument("item", required=False)
def history_cmd(limit: int, item: str | None) -> None:
    """Lista prompts salvos. Passe um nome de arquivo pra abrir um específico."""
    files = history.list_history(limit=limit)
    if not files:
        console.print("[dim]Nenhum prompt no histórico ainda.[/dim]")
        return

    if item is None:
        console.print(f"[bold]Últimos {len(files)} prompts:[/bold]\n")
        for i, f in enumerate(files, 1):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                desc = data.get("task_description", "")[:80]
                console.print(f"  [cyan]{i:2}.[/cyan] [dim]{f.stem}[/dim]  {desc}")
            except (OSError, json.JSONDecodeError):
                console.print(f"  [cyan]{i:2}.[/cyan] [dim]{f.stem}[/dim]  [red](erro ao ler)[/red]")
        console.print(f"\n[dim]Pasta: {config.history_dir()}[/dim]")
        console.print("[dim]Use: promptmaster history <nome-do-arquivo> pra abrir um.[/dim]")
        return

    # Show a specific item (by stem or index)
    target: Path | None = None
    if item.isdigit():
        idx = int(item) - 1
        if 0 <= idx < len(files):
            target = files[idx]
    else:
        for f in files:
            if f.stem == item or f.name == item:
                target = f
                break

    if target is None:
        console.print(f"[red]Não encontrei: {item}[/red]")
        sys.exit(1)

    data = json.loads(target.read_text(encoding="utf-8"))
    console.print(Panel.fit(f"[bold]{data.get('task_description', '')}[/bold]", border_style="blue"))
    console.print(
        Panel(
            Syntax(data.get("generated_prompt", ""), "xml", theme="monokai", word_wrap=True),
            title="[green]Prompt[/green]",
            border_style="green",
        )
    )
    if data.get("rationale"):
        console.print(Panel(Markdown(data["rationale"]), title="[cyan]Rationale[/cyan]", border_style="cyan"))
    if data.get("sample_output"):
        console.print(Panel(Markdown(data["sample_output"]), title="[yellow]Output do teste[/yellow]", border_style="yellow"))


if __name__ == "__main__":
    main()
