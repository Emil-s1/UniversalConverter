import os
import csv
import subprocess
import tempfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path

APP_NAME = "Universal Converter"

IMAGE_FORMATS = {"png", "jpg", "jpeg", "webp", "bmp", "gif", "ico", "tiff"}
AUDIO_FORMATS = {"mp3", "wav", "flac", "ogg", "m4a", "aac"}
VIDEO_FORMATS = {"mp4", "avi", "mkv", "mov", "webm", "wmv"}
DOC_FORMATS = {"txt", "pdf", "docx", "rtf"}
SHEET_FORMATS = {"csv", "xlsx"}


def resource_path(name):
    """Путь к ресурсу и при обычном запуске, и внутри PyInstaller EXE."""
    base = Path(getattr(__import__("sys"), "_MEIPASS", Path(__file__).resolve().parent))
    return base / name


def create_app_icon():
    """Создаёт icon.ico рядом с app.py, если Pillow установлен."""
    icon_path = Path(__file__).resolve().parent / "icon.ico"
    if icon_path.exists():
        return icon_path

    try:
        from PIL import Image, ImageDraw
        image = Image.new("RGBA", (256, 256), (11, 16, 32, 255))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            (8, 8, 248, 248), radius=55,
            fill=(24, 20, 65, 255), outline=(139, 92, 246, 255), width=8
        )
        draw.arc((48, 48, 208, 208), 35, 205, fill=(65, 130, 255, 255), width=22)
        draw.arc((48, 48, 208, 208), 215, 385, fill=(168, 85, 247, 255), width=22)
        draw.polygon([(48, 112), (42, 65), (88, 82)], fill=(65, 130, 255, 255))
        draw.polygon([(208, 144), (214, 191), (168, 174)], fill=(168, 85, 247, 255))
        image.save(
            icon_path, format="ICO",
            sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)]
        )
        return icon_path
    except Exception as exc:
        print("Не удалось создать иконку:", exc)
        return None


def ffmpeg_path():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def convert_image(src, dst, fmt):
    from PIL import Image, ImageOps, ImageEnhance
    src, dst = Path(src), Path(dst)
    pil_format = {"jpg": "JPEG", "jpeg": "JPEG", "tif": "TIFF", "tiff": "TIFF"}.get(fmt, fmt.upper())
    fd, temp_name = tempfile.mkstemp(prefix="uc_", suffix="." + fmt, dir=str(dst.parent))
    os.close(fd)
    try:
        with Image.open(src) as original:
            im = ImageOps.exif_transpose(original)
            im.load()
            if pil_format == "ICO":
                im = im.convert("RGBA")
                w, h = im.size
                side = max(w, h)
                canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
                canvas.alpha_composite(im, ((side - w) // 2, (side - h) // 2))
                master_size = min(256, side)
                master = canvas.resize((master_size, master_size), Image.Resampling.LANCZOS)
                if side >= 256:
                    master = ImageEnhance.Sharpness(master).enhance(1.08)
                master.save(
                    temp_name, format="ICO",
                    sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
                )
            else:
                if pil_format == "JPEG" and im.mode not in ("RGB", "L"):
                    background = Image.new("RGB", im.size, "white")
                    if "A" in im.getbands():
                        background.paste(im, mask=im.getchannel("A"))
                    else:
                        background.paste(im.convert("RGB"))
                    im = background
                save_args = {}
                if pil_format == "JPEG":
                    save_args.update(quality=96, subsampling=0, optimize=True)
                if pil_format == "PNG":
                    save_args["optimize"] = True
                im.save(temp_name, format=pil_format, **save_args)
        with Image.open(temp_name) as check:
            check.verify()
        os.replace(temp_name, dst)
    except Exception:
        try:
            os.remove(temp_name)
        except OSError:
            pass
        raise


def convert_media(src, dst):
    cmd = [ffmpeg_path(), "-y", "-i", str(src), "-map_metadata", "0", str(dst)]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode:
        Path(dst).unlink(missing_ok=True)
        raise RuntimeError(result.stderr[-1400:] or "Ошибка FFmpeg")


def convert_text_doc(src, dst, fmt):
    ext = src.suffix.lower()
    text = ""
    if ext == ".txt":
        text = src.read_text(encoding="utf-8-sig", errors="replace")
    elif ext == ".rtf":
        import re
        raw = src.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"\\'[0-9a-fA-F]{2}", " ", raw)
        text = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", text)
        text = text.replace("{", "").replace("}", "").replace("\\", "")
    elif ext == ".docx":
        from docx import Document
        doc = Document(src)
        text = "\n".join(p.text for p in doc.paragraphs)
    elif ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(str(src))
        text = "\n".join(page.extract_text() or "" for page in reader.pages)
    else:
        raise ValueError("Этот исходный формат документов пока не поддерживается.")

    if fmt == "txt":
        Path(dst).write_text(text, encoding="utf-8")
    elif fmt == "docx":
        from docx import Document
        doc = Document()
        for line in text.splitlines():
            doc.add_paragraph(line)
        doc.save(dst)
    elif fmt == "pdf":
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.lib.utils import simpleSplit
        c = canvas.Canvas(str(dst), pagesize=A4)
        width, height = A4
        font_name = "Helvetica"
        for candidate in [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"]:
            if os.path.exists(candidate):
                try:
                    pdfmetrics.registerFont(TTFont("UnicodeFont", candidate))
                    font_name = "UnicodeFont"
                    break
                except Exception:
                    pass
        c.setFont(font_name, 10)
        y = height - 48
        for paragraph in text.splitlines() or [""]:
            for line in simpleSplit(paragraph, font_name, 10, width - 90):
                if y < 48:
                    c.showPage()
                    c.setFont(font_name, 10)
                    y = height - 48
                c.drawString(45, y, line)
                y -= 14
            y -= 4
        c.save()
    elif fmt == "rtf":
        escaped = text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}")
        Path(dst).write_text(r"{\rtf1\ansi\deff0 " + escaped.replace("\n", r"\par ") + "}", encoding="utf-8")
    else:
        raise ValueError("Неподдерживаемый формат документа.")


def convert_sheet(src, dst, fmt):
    if src.suffix.lower() == ".csv":
        if fmt != "xlsx":
            raise ValueError("CSV можно преобразовать в XLSX.")
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        with open(src, "r", encoding="utf-8-sig", newline="") as f:
            sample = f.read(4096)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample)
            except Exception:
                dialect = csv.excel
            for row in csv.reader(f, dialect):
                ws.append(row)
        wb.save(dst)
    else:
        if fmt != "csv":
            raise ValueError("XLSX можно преобразовать в CSV.")
        from openpyxl import load_workbook
        wb = load_workbook(src, read_only=True, data_only=True)
        ws = wb.active
        with open(dst, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            for row in ws.iter_rows(values_only=True):
                writer.writerow(["" if v is None else v for v in row])


def image_size(path):
    from PIL import Image
    with Image.open(path) as im:
        return im.size


def convert_file(src, fmt, out_dir):
    src = Path(src)
    fmt = fmt.lower().lstrip(".")
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"{src.stem}_converted.{fmt}"
    source_ext = src.suffix.lower().lstrip(".")
    if source_ext in IMAGE_FORMATS and fmt in IMAGE_FORMATS:
        convert_image(src, dst, fmt)
    elif source_ext in AUDIO_FORMATS | VIDEO_FORMATS and fmt in AUDIO_FORMATS | VIDEO_FORMATS:
        convert_media(src, dst)
    elif source_ext in DOC_FORMATS and fmt in DOC_FORMATS:
        convert_text_doc(src, dst, fmt)
    elif source_ext in SHEET_FORMATS and fmt in SHEET_FORMATS:
        convert_sheet(src, dst, fmt)
    else:
        raise ValueError("Нельзя преобразовать выбранный тип в этот формат. Выберите формат из той же категории.")
    return dst


class App:
    def __init__(self, root):
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("820x590")
        self.root.minsize(720, 520)
        self.root.configure(bg="#0b1020")

        self.files = []
        self.out_dir = str(Path.home() / "Desktop" / "Converted")

        # Ошибка иконки не должна мешать запуску интерфейса.
        icon_path = create_app_icon()
        if icon_path:
            try:
                self.root.iconbitmap(str(icon_path))
            except tk.TclError as exc:
                print("Иконка окна не установлена:", exc)

        self._style()
        self._build()

    def _style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#0b1020")
        style.configure("TLabel", background="#0b1020", foreground="#eef2ff", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 23, "bold"), foreground="#ffffff")
        style.configure("Sub.TLabel", foreground="#9ca3c7")
        style.configure("TButton", background="#6d28d9", foreground="white", borderwidth=0,
                        padding=9, font=("Segoe UI", 10, "bold"))
        style.map("TButton", background=[("active", "#8b5cf6")])
        style.configure("TCombobox", fieldbackground="#171f35", background="#171f35",
                        foreground="#ffffff", arrowcolor="#c4b5fd")
        style.configure("Treeview", background="#111a30", fieldbackground="#111a30",
                        foreground="#e5e7eb", rowheight=30, borderwidth=0)
        style.configure("Treeview.Heading", background="#202b46", foreground="#ddd6fe",
                        font=("Segoe UI", 9, "bold"))
        style.map("Treeview", background=[("selected", "#4c1d95")])

    def _build(self):
        outer = ttk.Frame(self.root, padding=22)
        outer.pack(fill="both", expand=True)

        ttk.Label(outer, text="UNIVERSAL CONVERTER", style="Title.TLabel").pack(anchor="w")
        ttk.Label(outer, text="Конвертация изображений, аудио, видео и документов",
                  style="Sub.TLabel").pack(anchor="w", pady=(3, 18))

        panel = tk.Frame(outer, bg="#121b31", highlightbackground="#293653", highlightthickness=1)
        panel.pack(fill="both", expand=True)

        top = tk.Frame(panel, bg="#121b31")
        top.pack(fill="x", padx=16, pady=15)
        ttk.Button(top, text="＋ Добавить файлы", command=self.add_files).pack(side="left")
        ttk.Button(top, text="Очистить список", command=self.clear).pack(side="left", padx=8)
        self.count = ttk.Label(top, text="Файлов: 0", style="Sub.TLabel")
        self.count.pack(side="right")

        self.tree = ttk.Treeview(panel, columns=("name", "type", "size"), show="headings", height=10)
        self.tree.heading("name", text="ФАЙЛ")
        self.tree.heading("type", text="ФОРМАТ")
        self.tree.heading("size", text="РАЗМЕР")
        self.tree.column("name", width=420)
        self.tree.column("type", width=100, anchor="center")
        self.tree.column("size", width=120, anchor="e")
        self.tree.pack(fill="both", expand=True, padx=16, pady=(0, 14))

        controls = tk.Frame(panel, bg="#121b31")
        controls.pack(fill="x", padx=16, pady=(0, 16))

        ttk.Label(controls, text="Формат результата").grid(row=0, column=0, sticky="w")
        self.format_var = tk.StringVar(value="png")
        self.format_box = ttk.Combobox(
            controls, textvariable=self.format_var, state="readonly", width=16,
            values=sorted(IMAGE_FORMATS)
        )
        self.format_box.grid(row=1, column=0, sticky="w", pady=(5, 0))

        ttk.Label(controls, text="Папка для сохранения результата").grid(
            row=0, column=1, sticky="w", padx=(18, 0)
        )
        self.out_label = ttk.Label(controls, text=self.out_dir, style="Sub.TLabel", wraplength=310)
        self.out_label.grid(row=1, column=1, sticky="w", padx=(18, 0), pady=(5, 0))

        ttk.Button(controls, text="ВЫБРАТЬ ПАПКУ…", command=self.choose_folder).grid(
            row=1, column=2, padx=(12, 0), pady=(5, 0), sticky="e"
        )
        ttk.Button(controls, text="КОНВЕРТИРОВАТЬ", command=self.convert).grid(
            row=2, column=0, columnspan=3, sticky="ew", pady=(14, 0), ipady=4
        )
        controls.grid_columnconfigure(1, weight=1)

        self.status = ttk.Label(outer, text="Готов к работе", style="Sub.TLabel")
        self.status.pack(anchor="w", pady=(12, 0))
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

    def add_files(self):
        paths = filedialog.askopenfilenames(title="Выберите файлы")
        for p in paths:
            if p not in self.files:
                self.files.append(p)
                path = Path(p)
                self.tree.insert("", "end", values=(
                    path.name, path.suffix.upper().lstrip("."),
                    self.human_size(path.stat().st_size)
                ))
        self.count.configure(text=f"Файлов: {len(self.files)}")
        if self.files:
            self.update_formats(Path(self.files[0]).suffix.lower().lstrip("."))

    @staticmethod
    def human_size(n):
        for unit in ("Б", "КБ", "МБ", "ГБ"):
            if n < 1024 or unit == "ГБ":
                return f"{n:.1f} {unit}" if unit != "Б" else f"{n} Б"
            n /= 1024

    def update_formats(self, ext):
        if ext in IMAGE_FORMATS:
            vals = sorted(IMAGE_FORMATS)
        elif ext in AUDIO_FORMATS:
            vals = sorted(AUDIO_FORMATS)
        elif ext in VIDEO_FORMATS:
            vals = sorted(VIDEO_FORMATS)
        elif ext in DOC_FORMATS:
            vals = sorted(DOC_FORMATS)
        elif ext in SHEET_FORMATS:
            vals = sorted(SHEET_FORMATS)
        else:
            vals = []
        self.format_box.configure(values=vals)
        if vals:
            self.format_var.set("jpg" if ext == "jpeg" else ext if ext in vals else vals[0])

    def on_select(self, _event):
        selected = self.tree.selection()
        if selected:
            index = self.tree.index(selected[0])
            self.update_formats(Path(self.files[index]).suffix.lower().lstrip("."))

    def clear(self):
        self.files.clear()
        for item in self.tree.get_children():
            self.tree.delete(item)
        self.count.configure(text="Файлов: 0")
        self.format_box.configure(values=sorted(IMAGE_FORMATS))
        self.format_var.set("png")

    def choose_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.out_dir = folder
            self.out_label.configure(text=folder)

    def convert(self):
        if not self.files:
            messagebox.showwarning(APP_NAME, "Сначала добавьте файлы.")
            return
        fmt = self.format_var.get()
        done, errors = [], []
        for p in self.files:
            try:
                done.append(convert_file(p, fmt, self.out_dir).name)
            except Exception as exc:
                errors.append(f"{Path(p).name}: {exc}")
        self.status.configure(text=f"Готово: {len(done)} | Ошибок: {len(errors)}")
        if errors:
            messagebox.showwarning(
                "Результат конвертации",
                "Успешно: " + str(len(done)) + "\n\nОшибки:\n" + "\n".join(errors[:5])
            )
        else:
            extra = ""
            if fmt == "ico":
                small = [Path(f).name for f in self.files if max(image_size(f)) < 256]
                if small:
                    extra = (
                        "\n\nВнимание: некоторые исходники меньше 256×256. "
                        "Для более чёткой иконки используйте исходник 512×512 или больше."
                    )
            messagebox.showinfo(
                "Готово",
                f"Успешно преобразовано файлов: {len(done)}\nПапка: {self.out_dir}" + extra
            )


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
