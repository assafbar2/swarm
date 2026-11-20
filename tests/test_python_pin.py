from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_one_python_everywhere():
    want = (ROOT / ".python-version").read_text().strip()
    assert want == "3.12"
    assert f'requires-python = "=={want}.*"' in (ROOT / "pyproject.toml").read_text()
    assert f"ARG PYTHON_VERSION={want}\n" in (ROOT / "Dockerfile").read_text()
    assert "python-version-file: .python-version" in (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert ".python-version" in (ROOT / "serve.sh").read_text()
    assert f"Python {want}" in (ROOT / "README.md").read_text()
    assert f"python{want} -m venv" in (ROOT / ".cursor" / "environment.json").read_text()
