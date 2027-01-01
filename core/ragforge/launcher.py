"""python -m ragforge chat: comprueba lo que hace falta, arranca las dos partes del chat y las detiene juntas."""
import os
import shutil
import subprocess
import time
import webbrowser
from pathlib import Path

import httpx

URL = "http://127.0.0.1:5080"


def prepare(root: Path) -> Path:
    """Comprueba los requisitos y compila la API. Cada fallo dice cómo resolverlo."""
    if not (root / "api/RagForge.Api/wwwroot/index.html").exists():
        raise ValueError("Falta compilar el chat: entra en web/ y ejecuta npm install y npm run build")
    if not shutil.which("dotnet"):
        raise ValueError("Falta el SDK de .NET 10: https://dotnet.microsoft.com/download")
    # Docker instala en Windows dos archivos, `docker` y `docker.exe`, y solo el segundo se puede ejecutar aquí.
    if docker := shutil.which("docker.exe" if os.name == "nt" else "docker"):  # si ya está en marcha, no hace nada
        done = subprocess.run([docker, "compose", "up", "-d", "--wait"], cwd=root, capture_output=True)
        if done.returncode:
            raise ValueError("No se pudo arrancar PostgreSQL. ¿Está abierto Docker Desktop?")
    print("Compilando la API...", flush=True)
    out = root / "api/RagForge.Api/bin/chat"
    done = subprocess.run(["dotnet", "build", "RagForge.Api", "-c", "Release", "-o", str(out), "--nologo", "-v", "q"],
                          cwd=root / "api", capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise ValueError("La API no compila:\n" + done.stdout[-1500:])
    return out / "RagForge.Api.dll"


def start_api(root: Path, dll: Path, engine_port: int) -> subprocess.Popen:
    # Desde su carpeta, que es donde está wwwroot. El .dll directamente: `dotnet run` dejaría otro proceso suelto.
    api = subprocess.Popen(["dotnet", str(dll)], cwd=root / "api/RagForge.Api",
                           env=os.environ | {"Engine": f"http://127.0.0.1:{engine_port}", "Urls": URL})
    try:
        for _ in range(100):
            if api.poll() is not None:
                raise ValueError(f"La API no arrancó. ¿Está ocupado el puerto de {URL}?")
            try:
                httpx.get(f"{URL}/icon.svg", timeout=1).raise_for_status()
                return api
            except httpx.HTTPError:
                time.sleep(0.2)
        raise ValueError("La API tarda demasiado en arrancar")
    except BaseException:
        stop(api)
        raise


def stop(api: subprocess.Popen) -> None:
    api.terminate()
    try:
        api.wait(10)
    except subprocess.TimeoutExpired:
        api.kill()


def open_browser() -> None:
    webbrowser.open(URL)
