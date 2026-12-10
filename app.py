#!/usr/bin/env python3
"""Local photo printing UI for CUPS. Requires system python3-pil and python3-cups."""
import argparse
import io
import json
import os
import secrets
import subprocess
import tempfile
import threading
import warnings
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

import cups
from PIL import Image, ImageOps, UnidentifiedImageError

ROOT = Path(__file__).resolve().parent
TOKEN = secrets.token_urlsafe(32)
MAX_UPLOAD = 30 * 1024 * 1024
DRIVER = ROOT / "driver"
DRIVER_BINARY = Path(os.environ.get("ML1860_QPDL_DRIVER", DRIVER / "rastertoqpdl-ml1865"))
PAPERS = {"A4": (210, 297), "A5": (148, 210), "A6": (105, 148)}
warnings.simplefilter("error", Image.DecompressionBombWarning)


def printers():
    connection = cups.Connection()
    return [
        {"name": name, "state": data.get("printer-state", 0),
         "accepting": data.get("printer-is-accepting-jobs", False),
         "description": data.get("printer-info", name)}
        for name in connection.getPrinters()
        for data in [connection.getPrinterAttributes(name)]
    ]


def render_pdf(data, paper="A4", orientation="portrait", mode="fit", margin=10):
    """Make one centered grayscale page at 300 dpi, respecting physical margins."""
    if paper not in PAPERS or orientation not in ("portrait", "landscape"):
        raise ValueError("Неверный формат бумаги или ориентация")
    if mode not in ("fit", "fill", "10x15") or not 5 <= margin <= 30:
        raise ValueError("Неверный режим или поля")
    with Image.open(io.BytesIO(data)) as source:
        source.seek(0)
        image = ImageOps.exif_transpose(source).convert("RGBA")
    white = Image.new("RGBA", image.size, "white")
    white.alpha_composite(image)
    image = white.convert("L")
    w, h = PAPERS[paper]
    if orientation == "landscape":
        w, h = h, w
    pixels = lambda mm: round(mm * 300 / 25.4)
    page = Image.new("L", (pixels(w), pixels(h)), 255)
    box = (pixels(w - 2 * margin), pixels(h - 2 * margin))
    if mode == "10x15":
        target = (150, 100) if image.width > image.height else (100, 150)
        if target[0] > w - 2 * margin or target[1] > h - 2 * margin:
            raise ValueError("Фото 10×15 не помещается с выбранными полями. Выберите A4 или уменьшите поля.")
        box = tuple(pixels(v) for v in target)
    if mode == "fill":
        image = ImageOps.fit(image, box, method=Image.Resampling.LANCZOS)
    else:
        image = ImageOps.contain(image, box, method=Image.Resampling.LANCZOS)
    page.paste(image, ((page.width - image.width) // 2, (page.height - image.height) // 2))
    result = io.BytesIO()
    page.save(result, "PDF", resolution=300)
    return result.getvalue()


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, content, content_type="application/json"):
        if isinstance(content, (dict, list)):
            content = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if self.path == "/":
            self.reply(200, (ROOT / "index.html").read_bytes().replace(b"__TOKEN__", TOKEN.encode()),
                       "text/html; charset=utf-8")
        elif self.path == "/api/printers":
            try:
                self.reply(200, printers())
            except cups.IPPError:
                self.reply(503, {"error": "Не удалось подключиться к службе печати CUPS"})
            except RuntimeError as error:
                self.reply(503, {"error": str(error)})
        elif urlsplit(self.path).path == "/api/job":
            if self.headers.get("X-Print-Token") != TOKEN:
                self.reply(403, {"error": "Обновите страницу программы"})
                return
            try:
                job = int(parse_qs(urlsplit(self.path).query)["id"][0])
                attributes = cups.Connection().getJobAttributes(job)
                self.reply(200, {"state": attributes.get("job-state"),
                                 "reason": attributes.get("job-state-reasons", ""),
                                 "sheets_completed": attributes.get("job-media-sheets-completed")})
            except (ValueError, KeyError, IndexError, cups.IPPError, RuntimeError) as error:
                self.reply(400, {"error": str(error)})
        else:
            self.reply(404, {"error": "Не найдено"})

    def do_POST(self):
        if self.path not in ("/api/print", "/api/preview", "/api/thumbnail"):
            self.reply(404, {"error": "Не найдено"})
            return
        if self.headers.get("X-Print-Token") != TOKEN:
            self.reply(403, {"error": "Обновите страницу программы"})
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_UPLOAD:
                raise ValueError("Размер файла должен быть от 1 байта до 30 МБ")
            options = json.loads(self.headers.get("X-Print-Options", "{}"))
            name = options.get("printer")
            if self.path == "/api/print" and name not in {p["name"] for p in printers() if p["accepting"]}:
                raise ValueError("Выберите принтер, принимающий задания")
            copies = int(options.get("copies", 1))
            if not 1 <= copies <= 20:
                raise ValueError("Количество копий: от 1 до 20")
            paper = options.get("paper", "A4")
            if paper not in PAPERS:
                raise ValueError("Неверный формат бумаги")
            kind = options.get("kind", "image")
            if kind not in ("image", "pdf", "doc", "docx"):
                raise ValueError("Неподдерживаемый формат файла")
            data = self.rfile.read(size)
            if len(data) != size:
                raise ValueError("Файл передан не полностью")
            if self.path in ("/api/preview", "/api/thumbnail"):
                if kind not in ("pdf", "doc", "docx"):
                    raise ValueError("Неподдерживаемый формат предпросмотра")
                with tempfile.TemporaryDirectory(prefix="photo-preview-") as directory:
                    folder = Path(directory)
                    path = folder / "document.pdf"
                    if kind == "pdf":
                        if not data.startswith(b"%PDF-"):
                            raise ValueError("Файл не является PDF")
                        path.write_bytes(data)
                    else:
                        source = folder / ("document." + kind)
                        source.write_bytes(data)
                        subprocess.run(["libreoffice", "-env:UserInstallation=" + (folder / "profile").as_uri(),
                                        "--headless", "--convert-to", "pdf", "--outdir", directory, str(source)],
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=120)
                    if not path.exists():
                        raise ValueError("LibreOffice не смог подготовить предпросмотр")
                    if self.path == "/api/thumbnail":
                        result = subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-singlefile",
                                                 "-scale-to", "250", "-png", str(path)],
                                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                check=True, timeout=60)
                        self.reply(200, result.stdout, "image/png")
                    else:
                        self.reply(200, path.read_bytes(), "application/pdf")
                return
            # CUPS copies the submitted file into its spool before printFile returns.
            with tempfile.TemporaryDirectory(prefix="photo-print-") as directory:
                folder = Path(directory)
                path = folder / "document.pdf"
                if kind == "image":
                    path.write_bytes(render_pdf(data, paper, options.get("orientation", "portrait"),
                                                options.get("mode", "fit"), int(options.get("margin", 10))))
                elif kind == "pdf":
                    if not data.startswith(b"%PDF-"):
                        raise ValueError("Файл не является PDF")
                    path.write_bytes(data)
                else:
                    source = folder / ("document." + kind)
                    source.write_bytes(data)
                    subprocess.run(["libreoffice", "-env:UserInstallation=" + (folder / "profile").as_uri(),
                                    "--headless", "--convert-to", "pdf", "--outdir", directory, str(source)],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=120)
                    if not path.exists():
                        raise ValueError("LibreOffice не смог преобразовать документ Word в PDF")
                if name == "ML-1860_Series":
                    # This printer needs QPDL v5; the system ML-1660 PPD emits v3.
                    # Generate raster and QPDL locally, then bypass the queue driver.
                    raster = Path(directory) / "photo.raster"
                    spl = Path(directory) / "photo.spl"
                    ppd = DRIVER / "ml1865.ppd"
                    with raster.open("wb") as output:
                        subprocess.run(["cupsfilter", "-p", str(ppd), "-m",
                                        "application/vnd.cups-raster", "-o", f"PageSize={paper}",
                                        "-o", "print-scaling=none", str(path)],
                                       stdout=output, stderr=subprocess.PIPE, check=True, timeout=120)
                    env = os.environ.copy()
                    env["PPD"] = str(ppd)
                    with spl.open("wb") as output:
                        subprocess.run([str(DRIVER_BINARY), "1", "photo-printer",
                                        "Photo", "1", f"PageSize={paper}", str(raster)],
                                       env=env, stdout=output, stderr=subprocess.PIPE,
                                       check=True, timeout=120)
                    if spl.stat().st_size == 0:
                        raise ValueError("Драйвер создал пустое задание")
                    jobs = []
                    for _ in range(copies):
                        try:
                            jobs.append(cups.Connection().printFile(name, str(spl), "Photo", {"raw": ""}))
                        except cups.IPPError as error:
                            raise RuntimeError(f"Отправлено копий: {len(jobs)} из {copies}. Ошибка: {error}") from error
                    message = f"Отправлено копий: {len(jobs)}. Номера заданий: {', '.join(map(str, jobs))}"
                else:
                    job = cups.Connection().printFile(name, str(path), "Фотография", {
                        "copies": str(copies), "PageSize": paper, "media": paper,
                        "print-scaling": "none",
                    })
                    message = f"Задание №{job} отправлено на {name}"
                    jobs = [job]
            self.reply(200, {"message": message, "jobs": jobs})
        except (ValueError, TypeError, UnidentifiedImageError, OSError,
                Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
            self.reply(400, {"error": str(error)})
        except (cups.IPPError, RuntimeError) as error:
            self.reply(503, {"error": f"Ошибка печати: {error}"})
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as error:
            details = getattr(error, "stderr", b"") or b""
            if isinstance(details, bytes):
                details = details.decode(errors="replace")
            self.reply(500, {"error": f"Ошибка преобразования драйвером: {str(error)}\n{details[-1500:]}"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{server.server_port}"
    print(f"Печать фотографий: {url}", flush=True)
    if not args.no_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
