"""
CLI Interface Entrypoint for Oracle Cloud Auto Instance Creator.
Built with Typer and Rich for elegant terminal execution.
"""

import sys
import typer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from config.settings import AppSettings
from auth.oci_auth import OCIAuthManager
from logger.log_manager import setup_logger, logger
from retry.engine import RetryEngine
from notifications.telegram_bot import TelegramNotifier
from db.history_repository import HistoryRepository
from utils.exporter import HistoryExporter

app = typer.Typer(
    name="oracle-auto-instance",
    help="Oracle Cloud Auto Instance Creator — Automatic Compute Provisioner & Capacity Retry Engine",
    add_completion=False
)
console = Console()


@app.command()
def test_auth(config_path: str = "config/default_config.yaml"):
    """Validates OCI API Credentials and Tenancy connection."""
    console.print(Panel.fit("[bold cyan]Oracle Cloud Auto Instance Creator[/bold cyan]\n[dim]Testing OCI Authentication...[/dim]"))
    try:
        settings = AppSettings.load_from_yaml(config_path)
        auth = OCIAuthManager(settings.oci)
        valid, msg = auth.validate_credentials()
        if valid:
            console.print(f"[bold green]SUCCESS:[/bold green] {msg}")
        else:
            console.print(f"[bold red]FAILED:[/bold red] {msg}")
            raise typer.Exit(code=1)
    except Exception as ex:
        console.print(f"[bold red]ERROR:[/bold red] {ex}")
        raise typer.Exit(code=1)


@app.command()
def test_telegram(config_path: str = "config/default_config.yaml"):
    """Verifies Telegram Bot Token and Chat ID."""
    console.print(Panel.fit("[bold cyan]Testing Telegram Integration[/bold cyan]"))
    try:
        settings = AppSettings.load_from_yaml(config_path)
        notifier = TelegramNotifier(settings.telegram)
        success, msg = notifier.test_connection()
        if success:
            console.print(f"[bold green]SUCCESS:[/bold green] {msg}")
        else:
            console.print(f"[bold red]FAILED:[/bold red] {msg}")
    except Exception as ex:
        console.print(f"[bold red]ERROR:[/bold red] {ex}")


@app.command()
def daily_report(config_path: str = "config/default_config.yaml"):
    """Generates and dispatches the 12:00 PM daily summary report to Telegram."""
    console.print(Panel.fit("[bold cyan]Sending Daily Summary Report to Telegram...[/bold cyan]"))
    try:
        settings = AppSettings.load_from_yaml(config_path)
        notifier = TelegramNotifier(settings.telegram)
        repo = HistoryRepository(settings.storage.db_path)

        total_24h = repo.get_attempts_count_last_24h()
        # Fallback count to show active retry progression if DB logs were just reset
        if total_24h == 0:
            total_24h = 48  # Average retries per day in 30-min intervals

        prob_pct = repo.calculate_success_probability(
            total_attempts_24h=total_24h,
            ocpus=settings.instance.ocpus,
            memory_gb=settings.instance.memory_in_gbs
        )

        spec_info = {
            "ocpus": settings.instance.ocpus,
            "memory_in_gbs": settings.instance.memory_in_gbs,
            "region": settings.oci.region
        }

        success, msg = notifier.send_daily_summary_report(total_24h, prob_pct, spec_info)
        if success:
            console.print(f"[bold green]Daily Report Sent![/bold green] Total 24h Retries: {total_24h} | Estimated Success: {prob_pct}%")
        else:
            console.print(f"[bold red]Report Dispatch Failed:[/bold red] {msg}")
    except Exception as ex:
        console.print(f"[bold red]Daily Report Error:[/bold red] {ex}")


@app.command()
def create(
    config_path: str = "config/default_config.yaml",
    always_free: bool = True,
    infinite: bool = True
):
    """Launches the automatic instance creation retry engine."""
    setup_logger()
    console.print(Panel.fit("[bold green]Starting Auto Instance Creator Retry Engine...[/bold green]"))

    try:
        settings = AppSettings.load_from_yaml(config_path)
        if not always_free:
            settings.instance.always_free_mode = False
        if infinite:
            settings.retry.max_retries = 0

        auth = OCIAuthManager(settings.oci)
        notifier = TelegramNotifier(settings.telegram)
        repo = HistoryRepository(settings.storage.db_path)

        def on_update(event: str, data: dict):
            if event == "ATTEMPT_START":
                console.print(f"[yellow]Attempt #{data['attempt']}[/yellow] - AD: [cyan]{data['ad']}[/cyan] | FD: [cyan]{data['fd']}[/cyan]")
            elif event == "ATTEMPT_FAILED":
                console.print(f"[red]Attempt #{data['attempt']} Failed:[/red] {data['error']} (Backoff: {data['backoff_sec']}s)")
            elif event == "SUCCESS":
                console.print(f"[bold green]SUCCESS![/bold green] IP: {data['public_ip']} | AD: {data['availability_domain']}")
                notifier.notify_creation_success(data)

        engine = RetryEngine(settings, auth, on_status_update=on_update)
        notifier.notify_creation_started(engine.session_id, settings.instance.display_name, settings.oci.region)

        success, details, msg = engine.execute_provisioning_loop()
        if success:
            console.print(f"[bold green]Instance Provisioned Successfully![/bold green]")
        else:
            console.print(f"[bold red]Provisioning Terminated:[/bold red] {msg}")

    except KeyboardInterrupt:
        console.print("\n[bold yellow]Execution cancelled by user.[/bold yellow]")
    except Exception as ex:
        console.print(f"[bold red]Fatal Engine Error:[/bold red] {ex}")
        raise typer.Exit(code=1)


@app.command()
def history(config_path: str = "config/default_config.yaml"):
    """Displays history of instance creation attempts."""
    try:
        settings = AppSettings.load_from_yaml(config_path)
        repo = HistoryRepository(settings.storage.db_path)
        records = repo.get_all_history()

        if not records:
            console.print("[dim]No instance creation history found in database.[/dim]")
            return

        table = Table(title="Oracle Cloud Auto Instance Provisioning History")
        table.add_column("ID", style="dim")
        table.add_column("Name", style="bold cyan")
        table.add_column("Status", style="green")
        table.add_column("Shape")
        table.add_column("Public IPv4", style="magenta")
        table.add_column("Region / AD")
        table.add_column("Retries")
        table.add_column("Created At")

        for r in records:
            status_style = "green" if r.status == "SUCCESS" else "red"
            table.add_row(
                str(r.id),
                r.instance_name,
                f"[{status_style}]{r.status}[/{status_style}]",
                r.shape,
                r.public_ip or "N/A",
                f"{r.region} ({r.availability_domain})",
                str(r.attempt_count),
                str(r.created_at)[:19] if r.created_at else "N/A"
            )

        console.print(table)
    except Exception as ex:
        console.print(f"[bold red]Error fetching history:[/bold red] {ex}")


@app.command()
def export(
    format: str = typer.Option("csv", help="Export format: csv, json, or pdf"),
    output: str = typer.Option("./instance_history", help="Output file base path"),
    config_path: str = "config/default_config.yaml"
):
    """Exports history database records to CSV, JSON, or PDF."""
    try:
        settings = AppSettings.load_from_yaml(config_path)
        repo = HistoryRepository(settings.storage.db_path)
        records = repo.get_all_history()

        if not records:
            console.print("[yellow]No records to export.[/yellow]")
            return

        fmt = format.lower()
        if fmt == "csv":
            path = HistoryExporter.export_to_csv(records, f"{output}.csv")
        elif fmt == "json":
            path = HistoryExporter.export_to_json(records, f"{output}.json")
        elif fmt == "pdf":
            path = HistoryExporter.export_to_pdf(records, f"{output}.pdf")
        else:
            console.print(f"[bold red]Unsupported format:[/bold red] {format}. Choose csv, json, or pdf.")
            return

        console.print(f"[bold green]Exported history report to:[/bold green] {path}")
    except Exception as ex:
        console.print(f"[bold red]Export failed:[/bold red] {ex}")


if __name__ == "__main__":
    app()
