from __future__ import annotations

from pathlib import Path
from typing import Iterable

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


PAGE_WIDTH, PAGE_HEIGHT = letter


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        'title': ParagraphStyle(
            'AuraTitle',
            parent=base['Title'],
            fontName='Helvetica-Bold',
            fontSize=24,
            leading=30,
            textColor=colors.HexColor('#1C1814'),
            spaceAfter=14,
        ),
        'subtitle': ParagraphStyle(
            'AuraSubtitle',
            parent=base['Heading2'],
            fontName='Helvetica',
            fontSize=12,
            leading=16,
            textColor=colors.HexColor('#6B5A49'),
            spaceAfter=12,
        ),
        'heading': ParagraphStyle(
            'AuraHeading',
            parent=base['Heading2'],
            fontName='Helvetica-Bold',
            fontSize=15,
            leading=20,
            textColor=colors.HexColor('#3C2A35'),
            spaceAfter=10,
            spaceBefore=10,
        ),
        'body': ParagraphStyle(
            'AuraBody',
            parent=base['BodyText'],
            fontName='Helvetica',
            fontSize=10.5,
            leading=15,
            textColor=colors.HexColor('#1C1814'),
            spaceAfter=8,
        ),
        'meta': ParagraphStyle(
            'AuraMeta',
            parent=base['BodyText'],
            fontName='Helvetica',
            fontSize=9,
            leading=13,
            textColor=colors.HexColor('#786C60'),
            spaceAfter=5,
        ),
    }


def _page_decor(canvas, _doc) -> None:
    canvas.saveState()
    canvas.setFillColor(colors.HexColor('#F5F0E8'))
    canvas.rect(0, 0, PAGE_WIDTH, PAGE_HEIGHT, fill=1, stroke=0)
    canvas.setStrokeColor(colors.HexColor('#D4A017'))
    canvas.setLineWidth(1)
    canvas.line(0.75 * inch, PAGE_HEIGHT - 0.7 * inch, PAGE_WIDTH - 0.75 * inch, PAGE_HEIGHT - 0.7 * inch)
    canvas.line(0.75 * inch, 0.65 * inch, PAGE_WIDTH - 0.75 * inch, 0.65 * inch)
    canvas.setFont('Helvetica', 8)
    canvas.setFillColor(colors.HexColor('#786C60'))
    canvas.drawRightString(PAGE_WIDTH - 0.75 * inch, 0.45 * inch, f'Aura Atelier Lookbook  |  Page {canvas.getPageNumber()}')
    canvas.restoreState()


def _fit_image(path: Path, width: float = 5.6 * inch, max_height: float = 7.0 * inch) -> Image:
    image = Image(str(path))
    image._restrictSize(width, max_height)
    image.hAlign = 'CENTER'
    return image


def _materials_table(material_lines: Iterable[str], styles: dict[str, ParagraphStyle]) -> Table:
    rows = [[Paragraph('Material Notes', styles['heading'])]]
    for line in material_lines:
        rows.append([Paragraph(line, styles['body'])])
    table = Table(rows, colWidths=[6.6 * inch])
    table.setStyle(
        TableStyle(
            [
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E8DCCB')),
                ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#D4A017')),
                ('INNERGRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#D8C7B0')),
                ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#FFF9F2')),
                ('TOPPADDING', (0, 0), (-1, -1), 8),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
                ('LEFTPADDING', (0, 0), (-1, -1), 10),
                ('RIGHTPADDING', (0, 0), (-1, -1), 10),
            ]
        )
    )
    return table


def build_lookbook_pdf(
    output_path: Path,
    *,
    title: str,
    subtitle: str,
    piece_name: str,
    client_name: str,
    conversation_title: str,
    intention_text: str,
    summary_text: str,
    material_lines: list[str],
    conversation_excerpt: list[str],
    image_paths: list[Path],
    closing_note: str,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    story = [
        Spacer(1, 0.7 * inch),
        Paragraph(title, styles['title']),
        Paragraph(subtitle, styles['subtitle']),
        Paragraph(f'Piece: {piece_name or "Untitled Aura Piece"}', styles['meta']),
        Paragraph(f'Client: {client_name or "Private chamber"}', styles['meta']),
        Paragraph(f'Conversation: {conversation_title or "Vision Chamber"}', styles['meta']),
        Spacer(1, 0.15 * inch),
        Paragraph('Lookbook Overview', styles['heading']),
        Paragraph(summary_text or 'This lookbook gathers the active Aura field, the material language, and the strongest visual studies from the current chamber.', styles['body']),
        Paragraph('Intention', styles['heading']),
        Paragraph(intention_text or 'No explicit intention text was recorded for this chamber.', styles['body']),
    ]

    if material_lines:
        story.extend([Spacer(1, 0.15 * inch), _materials_table(material_lines, styles)])

    if conversation_excerpt:
        story.extend(
            [
                Spacer(1, 0.25 * inch),
                Paragraph('Conversation Trace', styles['heading']),
            ]
        )
        for line in conversation_excerpt[:8]:
            story.append(Paragraph(line, styles['body']))

    if image_paths:
        for index, path in enumerate(image_paths, start=1):
            story.extend(
                [
                    PageBreak(),
                    Paragraph(f'Visual Study {index}', styles['heading']),
                    Paragraph(path.name, styles['meta']),
                    Spacer(1, 0.2 * inch),
                    _fit_image(path),
                ]
            )

    story.extend(
        [
            PageBreak(),
            Paragraph('Closing Note', styles['heading']),
            Paragraph(closing_note or 'This document preserves the chamber in a form that can be revisited, refined, and researched over time.', styles['body']),
        ]
    )

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=letter,
        leftMargin=0.8 * inch,
        rightMargin=0.8 * inch,
        topMargin=0.8 * inch,
        bottomMargin=0.8 * inch,
        title=title,
        author='Aura Studio',
    )
    doc.build(story, onFirstPage=_page_decor, onLaterPages=_page_decor)
