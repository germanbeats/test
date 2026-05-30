#!/usr/bin/env python3
"""
Recherche-Skript für True-Crime-Buchprojekt.
Durchsucht DuckDuckGo zu drei Themen und speichert strukturierte PDF-Berichte.

Benötigte Pakete:
    pip install ddgs reportlab requests beautifulsoup4
"""

import time
import textwrap
import random
from datetime import datetime
from pathlib import Path

# Unterstützt sowohl das alte als auch das neue Paket
try:
    from ddgs import DDGS
except ImportError:
    try:
        from duckduckgo_search import DDGS
    except ImportError:
        raise SystemExit("Fehler: Suchpaket fehlt.\n"
                         "Bitte ausführen: pip install ddgs")

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import (
        SimpleDocTemplate, Paragraph, Spacer, HRFlowable,
        PageBreak, ListFlowable, ListItem,
    )
    from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
except ImportError:
    raise SystemExit("Fehler: 'reportlab' nicht installiert.\n"
                     "Bitte ausführen: pip install reportlab")

try:
    import requests
    from bs4 import BeautifulSoup
    WEB_FETCH_AVAILABLE = True
except ImportError:
    WEB_FETCH_AVAILABLE = False
    print("Hinweis: 'requests' oder 'beautifulsoup4' fehlt – nur Snippets werden genutzt.")


# ---------------------------------------------------------------------------
# Recherche-Konfiguration
# ---------------------------------------------------------------------------

OUTPUT_DIR = Path("recherche_ergebnisse")

TOPICS = [
    {
        "filename": "01_Epstein_Files_Verschwoerungstheorien.pdf",
        "title": "Die Epstein-Akten: Inhalt, Netzwerke & Verschwörungstheorien",
        "subtitle": (
            "Dokumentierte Fakten, Gerichtsakten und Theorien rund um "
            "Jeffrey Epsteins Missbrauchsnetzwerk – satanistische und "
            "pädophile Bezüge im öffentlichen Diskurs"
        ),
        "queries": [
            "Jeffrey Epstein files documents court records evidence",
            "Epstein client list names released documents 2024 2025",
            "Epstein island Little Saint James rituals occult allegations",
            "Epstein Ghislaine Maxwell trafficking network pedophile ring",
            "Epstein files satanic ritual abuse conspiracy theories",
            "Epstein temple island blue stripes meaning theories",
            "Epstein connections elite politicians royals celebrities",
            "Epstein Wexner intelligence services Mossad CIA theories",
            "Epstein files unsealed documents revelations 2024",
            "Maxwell Epstein victims testimonies abuse details",
        ],
    },
    {
        "filename": "02_Son_of_Sam_Maury_Terry_Ultimate_Evil.pdf",
        "title": "Son of Sam & Maury Terry: Der Kult hinter den Morden",
        "subtitle": (
            "David Berkowitz, The Ultimate Evil und Maury Terrys Theorie "
            "eines organisierten Satanisten-Netzwerks hinter den "
            "Son-of-Sam-Morden 1976–1977"
        ),
        "queries": [
            "Son of Sam David Berkowitz murders 1976 1977 New York",
            "Maury Terry Ultimate Evil book Son of Sam cult theory",
            "Maury Terry investigation Process Church Son of Sam connection",
            "David Berkowitz satanic cult confession Order of the Rising Sun",
            "Son of Sam multiple shooters conspiracy Maury Terry evidence",
            "Berkowitz Harvey dog demon story truth cult orders",
            "Son of Sam Westchester cult satanic murders connection",
            "Maury Terry journalist investigation findings Son of Sam",
            "Process Church Son of Sam satanic cult New York 1970s",
            "Son of Sam case unsolved aspects cult members identified",
        ],
    },
    {
        "filename": "03_Process_Church_Satanismus_Paedophilie.pdf",
        "title": "The Process Church of the Final Judgment",
        "subtitle": (
            "Geschichte, Ideologie und Vorwürfe: Satanismus, Missbrauch "
            "und die Verbindungen zu Gewaltverbrechen im Amerika der "
            "1960er–1980er Jahre"
        ),
        "queries": [
            "Process Church of the Final Judgment history founded beliefs",
            "Process Church Robert de Grimston Mary Ann MacLean London",
            "Process Church satanism Jehovah Satan Lucifer Christ worship",
            "Process Church Charles Manson connection relationship",
            "Process Church Son of Sam Maury Terry allegations",
            "Process Church child abuse pedophilia allegations evidence",
            "Process Church members activities United States chapters",
            "Process Church Foundation Faith dissolution transformation",
            "Process Church occult rituals practices documented",
            "Process Church criminal investigations law enforcement",
        ],
    },
]


# ---------------------------------------------------------------------------
# Hilfsfunktionen – Websuche & Textabruf
# ---------------------------------------------------------------------------

def search_ddg(query: str, max_results: int = 8, retries: int = 4) -> list[dict]:
    """
    Führt eine DuckDuckGo-Textsuche aus.
    Bei Rate-Limit-Fehlern wird exponentiell zurückgezogen.
    """
    delay = 3.0
    for attempt in range(1, retries + 1):
        try:
            with DDGS() as ddgs:
                results = list(ddgs.text(query, max_results=max_results))
            # Jitter nach erfolgreichem Request
            time.sleep(random.uniform(2.0, 4.5))
            return results
        except Exception as exc:
            msg = str(exc)
            if "Ratelimit" in msg or "429" in msg or "403" in msg:
                wait = delay * (2 ** (attempt - 1)) + random.uniform(0, 2)
                print(f"    Rate-Limit (Versuch {attempt}/{retries}) – warte {wait:.0f}s …")
                time.sleep(wait)
            else:
                print(f"    DDG-Fehler: {exc}")
                break
    return []


def fetch_page_text(url: str, max_chars: int = 3000) -> str:
    """Lädt eine Webseite und extrahiert lesbaren Fließtext."""
    if not WEB_FETCH_AVAILABLE:
        return ""
    try:
        headers = {
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            )
        }
        resp = requests.get(url, headers=headers, timeout=12)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        text = soup.get_text(separator=" ", strip=True)
        import re
        text = re.sub(r"\s+", " ", text)
        return text[:max_chars]
    except Exception:
        return ""


def collect_topic_data(topic: dict) -> list[dict]:
    """
    Sammelt Suchergebnisse für alle Queries eines Themas.
    Gibt deduplizierte Liste von Ergebnis-Dicts zurück.
    """
    seen_urls: set[str] = set()
    all_results: list[dict] = []

    print(f"\n{'='*60}")
    print(f"Thema: {topic['title']}")
    print(f"{'='*60}")

    for i, query in enumerate(topic["queries"], 1):
        print(f"  [{i}/{len(topic['queries'])}] Suche: {query}")
        results = search_ddg(query, max_results=8)

        for r in results:
            url = r.get("href", "")
            if url in seen_urls:
                continue
            seen_urls.add(url)

            body = r.get("body", "")
            if WEB_FETCH_AVAILABLE and len(body) < 300:
                extra = fetch_page_text(url, max_chars=2000)
                if extra:
                    body = extra

            all_results.append({
                "title": r.get("title", "Kein Titel"),
                "url": url,
                "snippet": body,
                "query": query,
            })

    print(f"  → {len(all_results)} eindeutige Quellen gesammelt")
    return all_results


# ---------------------------------------------------------------------------
# PDF-Generierung
# ---------------------------------------------------------------------------

DARK_GRAY   = HexColor("#1a1a2e")
ACCENT_RED  = HexColor("#8b0000")
ACCENT_GOLD = HexColor("#b8860b")
MID_GRAY    = HexColor("#4a4a4a")
LIGHT_GRAY  = HexColor("#e8e8e8")
WHITE       = HexColor("#ffffff")


def build_styles() -> dict:
    styles = {
        "cover_title": ParagraphStyle(
            "cover_title",
            fontName="Helvetica-Bold",
            fontSize=22,
            leading=28,
            textColor=DARK_GRAY,
            alignment=TA_CENTER,
            spaceAfter=12,
        ),
        "cover_subtitle": ParagraphStyle(
            "cover_subtitle",
            fontName="Helvetica",
            fontSize=13,
            leading=18,
            textColor=MID_GRAY,
            alignment=TA_CENTER,
            spaceAfter=8,
        ),
        "cover_meta": ParagraphStyle(
            "cover_meta",
            fontName="Helvetica-Oblique",
            fontSize=10,
            leading=14,
            textColor=MID_GRAY,
            alignment=TA_CENTER,
        ),
        "section_header": ParagraphStyle(
            "section_header",
            fontName="Helvetica-Bold",
            fontSize=14,
            leading=18,
            textColor=ACCENT_RED,
            spaceBefore=16,
            spaceAfter=6,
        ),
        "source_title": ParagraphStyle(
            "source_title",
            fontName="Helvetica-Bold",
            fontSize=10,
            leading=14,
            textColor=ACCENT_GOLD,
            spaceBefore=8,
            spaceAfter=2,
        ),
        "body": ParagraphStyle(
            "body",
            fontName="Helvetica",
            fontSize=10,
            leading=14,
            textColor=MID_GRAY,
            alignment=TA_JUSTIFY,
            spaceAfter=4,
        ),
        "url": ParagraphStyle(
            "url",
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=11,
            textColor=HexColor("#555577"),
            spaceAfter=6,
        ),
        "disclaimer": ParagraphStyle(
            "disclaimer",
            fontName="Helvetica-Oblique",
            fontSize=8,
            leading=12,
            textColor=MID_GRAY,
            alignment=TA_CENTER,
        ),
    }
    return styles


def build_summary_paragraphs(results: list[dict], styles: dict) -> list:
    """Gruppiert Ergebnisse nach Suchquery und baut ReportLab-Story."""
    story = []

    by_query: dict[str, list[dict]] = {}
    for r in results:
        by_query.setdefault(r["query"], []).append(r)

    for query, items in by_query.items():
        story.append(Paragraph(f"Suchquery: {query}", styles["section_header"]))
        story.append(HRFlowable(width="100%", thickness=1,
                                color=ACCENT_RED, spaceAfter=4))

        for item in items:
            title   = " ".join(item["title"].split())
            snippet = " ".join(item["snippet"].split()) if item["snippet"] else "(kein Textauszug verfügbar)"
            url     = item["url"]

            story.append(Paragraph(title, styles["source_title"]))
            story.append(Paragraph(url, styles["url"]))

            for chunk in textwrap.wrap(snippet, width=140):
                story.append(Paragraph(chunk, styles["body"]))
            story.append(Spacer(1, 0.2 * cm))

        story.append(Spacer(1, 0.4 * cm))

    return story


def save_pdf(topic: dict, results: list[dict], output_dir: Path) -> Path:
    """Erzeugt die strukturierte PDF-Datei für ein Thema."""
    styles  = build_styles()
    filepath = output_dir / topic["filename"]

    doc = SimpleDocTemplate(
        str(filepath),
        pagesize=A4,
        leftMargin=2.5 * cm,
        rightMargin=2.5 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
        title=topic["title"],
        author="Buchprojekt-Recherche",
        subject="True Crime / Investigative Research",
    )

    story = []

    # ---- Titelseite ----
    story.append(Spacer(1, 2 * cm))
    story.append(Paragraph("BUCHPROJEKT – RECHERCHE-DOSSIER", styles["cover_meta"]))
    story.append(Spacer(1, 0.5 * cm))
    story.append(HRFlowable(width="100%", thickness=2, color=ACCENT_RED, spaceAfter=12))
    story.append(Paragraph(topic["title"], styles["cover_title"]))
    story.append(HRFlowable(width="100%", thickness=2, color=ACCENT_RED, spaceAfter=12))
    story.append(Spacer(1, 0.4 * cm))
    story.append(Paragraph(topic["subtitle"], styles["cover_subtitle"]))
    story.append(Spacer(1, 1.5 * cm))

    for line in [
        f"Erstellt am: {datetime.now().strftime('%d.%m.%Y %H:%M')}",
        f"Quellen gesamt: {len(results)}",
        f"Suchanfragen: {len(topic['queries'])}",
        "Datenquelle: DuckDuckGo-Websuche",
    ]:
        story.append(Paragraph(line, styles["cover_meta"]))
        story.append(Spacer(1, 0.15 * cm))

    story.append(Spacer(1, 1 * cm))
    story.append(Paragraph(
        "Dieses Dokument ist ausschließlich für den privaten Gebrauch im Rahmen eines "
        "Sachbuch-Projekts bestimmt. Alle Inhalte stammen aus öffentlich zugänglichen "
        "Quellen. Verschwörungstheorien sind als solche gekennzeichnet und stellen keine "
        "Tatsachenbehauptungen dar.",
        styles["disclaimer"],
    ))
    story.append(PageBreak())

    # ---- Suchbereiche ----
    story.append(Paragraph("Übersicht der Suchbereiche", styles["section_header"]))
    story.append(HRFlowable(width="100%", thickness=1, color=ACCENT_GOLD, spaceAfter=8))
    story.append(ListFlowable(
        [ListItem(Paragraph(q, styles["body"]), leftIndent=12) for q in topic["queries"]],
        bulletType="bullet", start="•",
    ))
    story.append(Spacer(1, 0.5 * cm))
    story.append(PageBreak())

    # ---- Hauptinhalt ----
    story.append(Paragraph("Recherche-Ergebnisse", styles["section_header"]))
    story.append(HRFlowable(width="100%", thickness=1, color=ACCENT_RED, spaceAfter=8))
    story.append(Spacer(1, 0.3 * cm))

    if results:
        story.extend(build_summary_paragraphs(results, styles))
    else:
        story.append(Paragraph(
            "Keine Ergebnisse gefunden. Bitte Internetverbindung prüfen und das "
            "Skript erneut ausführen. DuckDuckGo drosselt manchmal Anfragen temporär.",
            styles["body"],
        ))

    # ---- Abschluss ----
    story.append(PageBreak())
    story.append(Spacer(1, 2 * cm))
    story.append(HRFlowable(width="100%", thickness=1, color=MID_GRAY))
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph("Ende des Dossiers", styles["cover_meta"]))
    story.append(Paragraph(
        f"Generiert: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')} | "
        "Buchprojekt-Recherche | Alle Rechte beim Autor",
        styles["cover_meta"],
    ))

    doc.build(story)
    print(f"  ✓ PDF gespeichert: {filepath}")
    return filepath


# ---------------------------------------------------------------------------
# Hauptprogramm
# ---------------------------------------------------------------------------

def main():
    print("\n" + "=" * 60)
    print("  BUCHPROJEKT-RECHERCHE  |  DuckDuckGo → PDF")
    print("=" * 60)
    print(f"Ausgabeverzeichnis: {OUTPUT_DIR.resolve()}\n")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    generated_files = []

    for topic in TOPICS:
        results = collect_topic_data(topic)
        pdf_path = save_pdf(topic, results, OUTPUT_DIR)
        generated_files.append(pdf_path)
        # Pause zwischen Themen – verhindert Rate-Limiting
        print("  Pause vor nächstem Thema …")
        time.sleep(random.uniform(8, 15))

    print("\n" + "=" * 60)
    print("  FERTIG – Generierte Dateien:")
    print("=" * 60)
    for f in generated_files:
        size_kb = f.stat().st_size // 1024
        print(f"  • {f.name}  ({size_kb} KB)")

    print(f"\nAlle Dateien im Ordner: {OUTPUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
