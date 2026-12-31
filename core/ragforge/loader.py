"""Paso 1: leer del disco los archivos que merece la pena indexar."""
import os
import re
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

# Lista blanca: solo entra lo que está aquí. Así no se cuelan .env, almacenes de claves ni binarios.
EXTENSIONS = {
    ".md", ".txt", ".py", ".js", ".jsx", ".ts", ".tsx", ".css", ".html", ".sql",
    ".cs", ".java", ".h", ".hpp", ".c", ".cpp", ".cmake", ".ps1", ".sh",
}
# Carpetas generadas o de terceros: llenarían el índice de texto que no es tuyo.
SKIP_DIRS = ("build", "build-*", "_deps", "node_modules", "dist", "bin", "obj", "target",
             "vendor", "venv", "__pycache__", ".*")
MAX_BYTES = 500_000

# Contraseñas escritas en el código: `-storepass abc`, `password = "abc"`, `API_KEY: 'abc'`.
# Es una red de seguridad, no una garantía: lo correcto es que no estén en los archivos.
SECRET = re.compile(
    r"""(-(?:store|key|ks-|key-)pass\s+(?:pass:)?|"""
    r"""[\w-]*(?:password|passwd|contraseña|secret|api[_-]?key)["']?\s*[:=]\s*(?=["']))"""
    r"""("[^"\n]+"|'[^'\n]+'|[^\s"']+)""",
    re.IGNORECASE,
)


def mask_secrets(text: str) -> str:
    return SECRET.sub(r"\1***", text)


@dataclass(frozen=True)
class Document:
    path: str  # relativa a la raíz y con "/", para que las citas sean iguales en todo sistema
    text: str


def load_documents(root: str | Path) -> list[Document]:
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(f"No existe la carpeta: {root}")
    docs = []
    for folder, dirs, files in os.walk(root):
        # Modificar `dirs` en el sitio evita que os.walk entre siquiera en esas carpetas.
        dirs[:] = sorted(d for d in dirs if not any(fnmatch(d.lower(), p) for p in SKIP_DIRS))
        for name in sorted(files):
            file = Path(folder, name)
            if file.suffix.lower() not in EXTENSIONS or file.stat().st_size > MAX_BYTES:
                continue
            text = file.read_text(encoding="utf-8-sig", errors="replace")
            # Un carácter nulo delata un binario o UTF-16 mal leído, y PostgreSQL no lo admite.
            if text.strip() and "\0" not in text:
                docs.append(Document(file.relative_to(root).as_posix(), mask_secrets(text)))
    return docs
