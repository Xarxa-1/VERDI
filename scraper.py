#!/usr/bin/env python3
"""Genera un fitxer EPG (XMLTV) per al canal TEM1 a partir de l'API de 3Cat."""
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime
from xml.dom import minidom
from xml.etree.ElementTree import Element, SubElement, tostring

API_URL = (
    "https://api-media.3cat.cat/pvideo/media.jsp"
    "?media=video&versio=vast&idint=tem1&desplacament=0&profile=pc_3cat"
)
OUTPUT_FILE = "epg.xml"
CHANNEL_ID = "tem1"
CHANNEL_NAME = "TEM1"
TIMEOUT = 30


class EPGError(Exception):
    """Error controlat en generar l'EPG."""


def fetch_api(url=API_URL):
    """Descarrega i decodifica la resposta JSON de l'API."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
            raw = response.read().decode("utf-8")
    except urllib.error.URLError as e:
        raise EPGError(f"No s'ha pogut connectar amb l'API: {e}") from e
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise EPGError(f"La resposta de l'API no és JSON vàlid: {e}") from e


def parse_iso(value):
    """Converteix una data ISO 8601 amb zona horària en un datetime."""
    if not isinstance(value, str) or not value:
        raise ValueError("data buida o no textual")
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError(f"data sense zona horària: {value}")
    return dt


def format_xmltv_time(dt):
    """Formata un datetime com a XMLTV (YYYYMMDDHHMMSS +HHMM)."""
    return dt.strftime("%Y%m%d%H%M%S %z")


def get_utc(prog, key):
    """Obté el valor UTC d'un camp de data, que pot ser un diccionari amb 'utc'."""
    value = prog.get(key)
    if isinstance(value, dict):
        value = value.get("utc")
    return value


def add_programme(root, prog):
    """Afegeix un programa a l'XML. Retorna True si s'ha afegit."""
    if not isinstance(prog, dict):
        return False

    title_text = prog.get("titol") or "Sense títol"

    try:
        start = parse_iso(get_utc(prog, "data_emissio"))
        stop = parse_iso(get_utc(prog, "data_caducitat"))
    except ValueError as e:
        print(f"Avís: programa omès ({title_text}): {e}", file=sys.stderr)
        return False

    if stop <= start:
        print(f"Avís: programa omès, fi anterior o igual a l'inici: {title_text}",
              file=sys.stderr)
        return False

    programme = SubElement(root, "programme", attrib={
        "start": format_xmltv_time(start),
        "stop": format_xmltv_time(stop),
        "channel": CHANNEL_ID,
    })

    title = SubElement(programme, "title", lang="ca")
    title.text = str(title_text)

    description = prog.get("descripcio")
    if description:
        desc = SubElement(programme, "desc", lang="ca")
        desc.text = str(description)

    category = prog.get("programa")
    if category:
        cat = SubElement(programme, "category", lang="ca")
        cat.text = str(category)

    return True


def build_epg(data):
    """Construeix l'arbre XML a partir de les dades de l'API."""
    if not isinstance(data, dict):
        raise EPGError("La resposta de l'API no té el format esperat.")

    info = data.get("informacio")
    if not isinstance(info, dict):
        raise EPGError("Falta el camp 'informacio' a la resposta de l'API.")

    tv = Element("tv", attrib={"generator-info-name": "3cat-epg-scraper"})

    channel = SubElement(tv, "channel", id=CHANNEL_ID)
    display_name = SubElement(channel, "display-name", lang="ca")
    display_name.text = CHANNEL_NAME

    added = 0
    for key in ("arafem", "despresfem"):  # programa actual i següent
        if add_programme(tv, info.get(key)):
            added += 1

    if added == 0:
        raise EPGError("No s'ha afegit cap programa vàlid; no es genera el fitxer.")

    return tv, added


def write_epg(tv, path=OUTPUT_FILE):
    """Escriu l'XML amb format llegible i declaració UTF-8."""
    rough = tostring(tv, encoding="unicode")
    pretty = minidom.parseString(rough).toprettyxml(indent="  ")
    pretty = pretty.replace(
        '<?xml version="1.0" ?>',
        '<?xml version="1.0" encoding="UTF-8"?>',
        1,
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(pretty)


def main():
    try:
        data = fetch_api()
        tv, added = build_epg(data)
        write_epg(tv)
    except EPGError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
    except OSError as e:
        print(f"Error escrivint {OUTPUT_FILE}: {e}", file=sys.stderr)
        sys.exit(1)

    print(f"EPG generat correctament a {OUTPUT_FILE} ({added} programes)")


if __name__ == "__main__":
    main()
