from datetime import datetime
from pathlib import Path
from mineru.parser import MinerUParser, ParseResult
from mineru.parser.writer import FileBasedDataWriter
from rich import print as rprint


def main():
    # Added the missing closing parenthesis here
    parser = MinerUParser(
        tier="standard", parse_mode="auto", image_analysis=True, vlm_config=None
    )

    image_dir = Path("dataset")
    output_base_dir = Path("my_predictions")

    # Ensure the dataset directory exists before iterating
    if not image_dir.exists():
        rprint(f"[red]Error: Directory '{image_dir}' not found.[/red]")
        return

    image_paths = [p for p in sorted(image_dir.iterdir()) if p.is_file()]
    failed_to_parse = []

    for img_path in image_paths:
        file_name = img_path.stem
        output_dir = output_base_dir / file_name

        if output_dir.is_dir():
            continue

        try:
            rprint(f"Parsing [cyan]{img_path.name}[/cyan]...")
            result = parser.parse(img_path)
        except Exception as e:
            rprint(f"[red]Failed:[/red] {img_path.name} -> {e}")
            failed_to_parse.append({str(img_path): str(e)})
        else:
            writer = FileBasedDataWriter(str(output_dir))
            result.save(writer)

    # Log failed files only if there were failures (or remove the 'if' to log every run)
    if failed_to_parse:
        now = datetime.now()
        with open("dlq.txt", "a", encoding="utf-8") as dlq_file:
            dlq_file.write(f"\n\n{now}---->")
            dlq_file.writelines(f"  {item}," for item in failed_to_parse)
        rprint(
            f"[yellow]Logged {len(failed_to_parse)} failures to dlq.txt[/yellow]"
        )
    else:
        rprint("[green]Batch processing complete with 0 errors.[/green]")


if __name__ == "__main__":
    main()
