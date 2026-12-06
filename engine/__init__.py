from __future__ import annotations

from pathlib import Path


def register(ctx):
    from .muster import cli, gateway, hold

    root = Path(__file__).resolve().parent
    ctx.register_cli_command(
        name="muster",
        help="GitHub label → coding agent in a herdr or Orca pane, reporting to a kanban card",
        setup_fn=cli.setup,
        handler_fn=lambda args: cli.main(args, ctx),
    )
    # Hermes serves the registered file whole, so the skills are the files themselves.
    skill = root / "skills" / "coordinate" / "SKILL.md"
    ctx.register_skill("coordinate", skill, description=skill.read_text().split("\ndescription: ", 1)[1].split("\n", 1)[0])
    ctx.register_skill("review", root / "prompts" / "standards" / "review.md",
                       description="Severities, verdicts, the finding shape and the probe-log rule every review uses.")
    ctx.register_skill("design", root / "prompts" / "standards" / "design.md",
                       description="How to write a design with the human: questions in rounds with a recommended answer, the cut test, the file's four sections, who approves.")
    hold.CTX = ctx  # ctx.llm: the duplicate check before an automatic approval launches
    if hasattr(ctx, "register_auxiliary_task"):
        try:
            ctx.register_auxiliary_task(
                hold.TASK, display_name="muster duplicate check",
                description="Judges whether a new error issue reports the same incident as a run already under way; "
                            "a cheap model is enough")
        except Exception as error:  # noqa: BLE001 - never stop the plugin loading: the check then fails open
            print(f"muster: auxiliary task {hold.TASK} not registered: {error}")
    gateway.setup(ctx)  # the configured channel's surfaces; config loads lazily, when Hermes connects the adapter
    if hasattr(ctx, "register_hook"):
        ctx.register_hook("pre_gateway_dispatch", gateway.on_dispatch)
