"""KiosTap menu import parsing. Pure, bounded and independent of live databases.

Supports CSV (UTF-8), XLSX (Excel/Numbers exports) and pasted rows.
Never creates products: caller must explicitly confirm a server transaction.
"""
from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

MAX_MENU_ROWS = 200
MAX_MENU_FILE_BYTES = 2 * 1024 * 1024
MAX_MENU_UNPACKED_BYTES = 9 * 1024 * 1024
MAX_PASTE_CHARS = 60_000
HEADERS = {
    "name": {"nombre", "producto", "articulo", "artículo", "platillo", "name"},
    "category": {"categoria", "categoría", "seccion", "sección", "category", "tipo"},
    "price": {"precio", "price", "costo", "precio mxn", "precio (mxn)"},
    "description": {"descripcion", "descripción", "detalle", "description"},
    "available": {"disponible", "activo", "available", "estado"},
}


class MenuImportError(ValueError):
    pass


def key(value):
    return " ".join(str(value or "").strip().casefold().split())


def heading(value):
    raw = key(value)
    raw = "".join(ch for ch in unicodedata.normalize("NFKD", raw) if not unicodedata.combining(ch))
    return next((k for k, names in HEADERS.items()
                 if raw in {''.join(ch for ch in unicodedata.normalize("NFKD", n)
                                    if not unicodedata.combining(ch)) for n in names}), None)


def price_cents(value):
    if value is None or isinstance(value, bool):
        raise MenuImportError("Indica un precio válido en pesos")
    if isinstance(value, (int, float, Decimal)):
        raw = str(value)
    else:
        raw = str(value).strip().replace("$", "").replace("MXN", "").replace("mxn", "").strip()
        raw = raw.replace(" ", "")
        # Mexico commonly uses comma grouping and dot decimals; support a single
        # comma as decimal separator for European/Numbers exports.
        if "," in raw and "." in raw:
            raw = raw.replace(",", "") if raw.rfind(".") > raw.rfind(",") else raw.replace(".", "").replace(",", ".")
        elif raw.count(",") == 1:
            left, right = raw.split(",")
            raw = left + right if len(right) == 3 else left + "." + right
    try:
        num = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise MenuImportError("Precio no numérico")
    if not num.is_finite() or num < 0 or num > 100000 or num.as_tuple().exponent < -2:
        raise MenuImportError("Precio fuera de rango o con más de dos decimales")
    return int(num * 100)


def is_available(value):
    if value is None or str(value).strip() == "":
        return True
    word = key(value)
    if word in ("1", "si", "sí", "true", "yes", "activo", "disponible"):
        return True
    if word in ("0", "no", "false", "inactivo", "agotado", "no disponible"):
        return False
    raise MenuImportError("Disponible debe ser Sí o No")


def _sheet_rows(filename, raw):
    if not raw or len(raw) > MAX_MENU_FILE_BYTES:
        raise MenuImportError("El archivo debe pesar menos de 2 MB")
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".xlsx":
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                if sum(z.file_size for z in zf.infolist()) > MAX_MENU_UNPACKED_BYTES:
                    raise MenuImportError("El Excel descomprimido supera el tamaño permitido")
            book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
            try:
                sheet = book.active
                rows = list(sheet.iter_rows(min_row=1, max_row=MAX_MENU_ROWS + 2,
                                            max_col=12, values_only=True))
            finally:
                book.close()
            return rows
        except (ValueError, OSError, KeyError, zipfile.BadZipFile) as exc:
            if isinstance(exc, MenuImportError):
                raise
            raise MenuImportError("No se pudo leer el Excel; exporta como .xlsx") from exc
    if suffix != ".csv":
        raise MenuImportError("Admitimos archivos .csv o .xlsx")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise MenuImportError("Guarda el CSV en UTF-8") from exc
    return _text_rows(text)


def _text_rows(text):
    if not text or len(text) > MAX_PASTE_CHARS:
        raise MenuImportError("El texto no puede superar 60 000 caracteres")
    first = next((line for line in text.splitlines() if line.strip()), "")
    if not first:
        raise MenuImportError("Añade al menos un producto")
    # Pasted list: "Café | Bebidas | 50 | Americano".
    delimiter = max(("|", "\t", ";", ","), key=lambda char: first.count(char))
    if first.count(delimiter) == 0:
        raise MenuImportError("Separa las columnas con | o utiliza la plantilla CSV")
    try:
        return list(csv.reader(io.StringIO(text), delimiter=delimiter))
    except csv.Error as exc:
        raise MenuImportError("No se pudo interpretar el formato de la lista") from exc


def parse_menu_import(filename="", raw=None, pasted_text=""):
    if raw is not None and pasted_text.strip():
        raise MenuImportError("Selecciona un archivo o pega una lista, no ambos")
    rows = _sheet_rows(filename, raw) if raw is not None else _text_rows(pasted_text)
    visible = [(i, list(row)) for i, row in enumerate(rows, start=1)
               if any(str(c or "").strip() for c in row)]
    if not visible:
        raise MenuImportError("La lista está vacía")
    header = {heading(cell): index for index, cell in enumerate(visible[0][1])
              if heading(cell) is not None}
    has_header = "name" in header or "price" in header
    if has_header:
        if "name" not in header or "price" not in header:
            raise MenuImportError("La cabecera necesita columnas Nombre y Precio")
        visible = visible[1:]
    if len(visible) > MAX_MENU_ROWS:
        raise MenuImportError("Importa como máximo 200 productos por lote")
    if not visible:
        raise MenuImportError("No hay productos debajo de la cabecera")

    result, errors = [], []
    for line, cells in visible:
        try:
            if has_header:
                value = lambda field, fallback="": cells[header[field]] if field in header and header[field] < len(cells) else fallback
                name, category, price = value("name"), value("category", "General"), value("price")
                desc, available = value("description"), value("available")
            elif len(cells) == 2:
                name, price = cells
                category, desc, available = "General", "", ""
            else:
                name, category, price = cells[:3] if len(cells) >= 3 else ("", "", "")
                desc = cells[3] if len(cells) >= 4 else ""
                available = cells[4] if len(cells) >= 5 else ""
            title = str(name or "").strip()
            section = str(category or "General").strip() or "General"
            description = str(desc or "").strip()
            if not title or len(title) > 100:
                raise MenuImportError("Nombre vacío o de más de 100 caracteres")
            if len(section) > 60 or len(description) > 200:
                raise MenuImportError("Categoría o descripción demasiado larga")
            price = price_cents(price)
            result.append({"line": line, "name": title, "category": section,
                           "price_cents": price, "description": description,
                           "available": is_available(available)})
        except (MenuImportError, TypeError, IndexError) as exc:
            errors.append({"line": line, "message": str(exc), "name": str(cells[0] or "")[:80] if cells else ""})
    return result, errors
