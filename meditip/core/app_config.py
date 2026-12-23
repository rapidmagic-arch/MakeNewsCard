"""Local-only configuration loading. No API secrets are exposed to the web UI."""

from pathlib import Path

from dotenv import load_dotenv


def load_project_env(root):
    """Load project .env without overriding already-set environment variables."""
    return load_dotenv(dotenv_path=Path(root).resolve() / ".env", override=False)


def portable_config_paths(bundle_root, workspace):
    """Seed editable configuration once; never overwrite an installed copy."""
    target_dir = Path(workspace) / "config"
    target_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name in ("sources.yaml", "editorial.yaml"):
        target = target_dir / name
        if not target.exists():
            source = Path(bundle_root) / "config" / name
            data = source.read_bytes()
            try:
                with target.open("xb") as handle:
                    handle.write(data)
            except FileExistsError:
                pass  # A concurrent first launch already initialized it.
        paths.append(target)
    return tuple(paths)
