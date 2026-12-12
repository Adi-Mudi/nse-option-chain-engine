import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"


def test_modules_importable():
    import communication.nse_client
    import repository.sqlite_repository
    import service.chain_service
    import main
    import scheduler

    assert communication.nse_client is not None
    assert service.chain_service is not None
    assert repository.sqlite_repository is not None
    assert scheduler is not None
    assert main is not None


def test_layer_import_boundaries():
    forbidden = {"service", "repository"}
    for path in sorted((SRC / "communication").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = {node.module.split(".")[0]}
            else:
                continue
            assert not (names & forbidden), (
                f"{path.name} must not import {sorted(names & forbidden)}"
            )
