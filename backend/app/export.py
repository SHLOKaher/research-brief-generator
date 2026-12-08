from __future__ import annotations

import html
import io
import re
from pathlib import Path

from playwright.async_api import async_playwright
from pypdf import PdfReader

from backend.schemas.brief import Brief


def brief_to_markdown(brief: Brief) -> str:
    lines: list[str] = [
        f"# {brief.title}",
        "",
        f"**Topic:** {brief.topic}  ",
        f"**Generated:** {brief.generated_at}  ",
        (
            f"**Fact-Check Score:** {brief.fact_check_summary.verified}/"
            f"{brief.fact_check_summary.claims_extracted} claims verified | "
            f"{brief.fact_check_summary.conflicts} conflict(s) | "
            f"{brief.fact_check_summary.dropped} dropped"
        ),
        "",
        "## Executive Summary",
        brief.executive_summary,
        "",
    ]

    if brief.key_figures:
        lines.append("## Key Verified Figures")
        lines.append("| Metric | Value | Unit | Period | Citations |")
        lines.append("| --- | --- | --- | --- | --- |")
        for kf in brief.key_figures:
            cites = ", ".join(f"[{c}]" for c in kf.citation_ids)
            lines.append(f"| {kf.label} | {kf.value} | {kf.unit} | {kf.period} | {cites} |")
        lines.append("")

    for sec in brief.sections:
        lines.append(f"## {sec.heading}")
        lines.append(sec.text)
        lines.append("")

    if brief.conflicts:
        lines.append("## Source Conflicts (>10% Divergence)")
        for conf in brief.conflicts:
            parts = [
                f"{v.get('publisher')}: {v.get('value')} {v.get('unit', '')} ({v.get('period')}) [{v.get('citation_id')}]"
                for v in conf.values
            ]
            lines.append(f"- **{conf.metric}**: " + " vs ".join(parts) + (f" — {conf.note}" if conf.note else ""))
        lines.append("")

    if brief.limitations:
        lines.append("## Methodology & Limitations")
        for lim in brief.limitations:
            lines.append(f"- {lim}")
        lines.append("")

    lines.append("## Verified Sources")
    for src in brief.sources:
        pub_date = src.published_date or "Date n/a"
        lines.append(
            f"[{src.id}] **{src.publisher}** (Tier {src.tier}, {pub_date}) — [{src.title}]({src.url}) *(Accessed {src.accessed_at[:10]})*"
        )

    return "\n".join(lines)


def _format_prose_html(text: str) -> str:
    escaped = html.escape(text)
    return re.sub(
        r"\[(\d+)\]",
        r'<sup class="cite">[\1]</sup>',
        escaped,
    )


def brief_to_html(brief: Brief) -> str:
    fc = brief.fact_check_summary
    kf_cards = ""
    for kf in brief.key_figures[:6]:
        cites = "".join(f"[{c}]" for c in kf.citation_ids)
        kf_cards += f"""
        <div class="kf-card">
          <div class="kf-label">{html.escape(kf.label)}</div>
          <div class="kf-val">{html.escape(kf.value)} <span class="kf-unit">{html.escape(kf.unit)}</span></div>
          <div class="kf-meta">{html.escape(kf.period)} · <span class="cite-inline">{html.escape(cites)}</span></div>
        </div>
        """

    sections_html = ""
    for sec in brief.sections:
        sections_html += f"""
        <div class="section">
          <h2>{html.escape(sec.heading)}</h2>
          <p>{_format_prose_html(sec.text)}</p>
        </div>
        """

    conflicts_html = ""
    if brief.conflicts:
        items = ""
        for c in brief.conflicts:
            vals = " &nbsp;vs&nbsp; ".join(
                f"<strong>{html.escape(str(v.get('publisher', '')))}</strong>: {html.escape(str(v.get('value', '')))} {html.escape(str(v.get('unit', '')))} ({html.escape(str(v.get('period', '')))}) [{v.get('citation_id')}]"
                for v in c.values
            )
            items += f"<li><strong>{html.escape(c.metric)}:</strong> {vals}</li>"
        conflicts_html = f"""
        <div class="conflict-box">
          <div class="box-title">Source Conflicts (&gt;10% Variance Retained)</div>
          <ul>{items}</ul>
        </div>
        """

    limitations_html = ""
    if brief.limitations:
        lim_items = "".join(f"<li>{html.escape(l)}</li>" for l in brief.limitations[:4])
        limitations_html = f"""
        <div class="limitations">
          <span class="lim-label">Scope &amp; Source Discipline Notes:</span>
          <ul>{lim_items}</ul>
        </div>
        """

    sources_html = ""
    for s in brief.sources:
        pdate = s.published_date or "n/a"
        stale_badge = ' <span class="stale">[&gt;24m]</span>' if s.recency_status == "stale_flagged" else ""
        sources_html += f"""
        <div class="source-row">
          <span class="src-id">[{s.id}]</span>
          <span class="tier tier-{s.tier}">T{s.tier}</span>
          <strong>{html.escape(s.publisher)}</strong> ({html.escape(pdate)}{stale_badge}) —
          <a href="{html.escape(s.url)}">{html.escape(s.title)}</a>
        </div>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>{html.escape(brief.title)}</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 10mm 12mm;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: "Segoe UI", Inter, -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    color: #2A0C1B;
    font-size: 9pt;
    line-height: 1.38;
    background: #ffffff;
  }}
  .page {{
    width: 100%;
  }}
  .header {{
    border-bottom: 2.5px solid #2A0C1B;
    padding-bottom: 7px;
    margin-bottom: 9px;
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 12px;
  }}
  .kicker {{
    font-size: 7pt;
    font-weight: 700;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: #BE2C55;
    margin-bottom: 2px;
  }}
  h1 {{
    font-size: 14.5pt;
    font-weight: 800;
    line-height: 1.15;
    color: #2A0C1B;
  }}
  .meta-right {{
    text-align: right;
    font-size: 7.5pt;
    color: #5C2B42;
    white-space: nowrap;
  }}
  .score-pill {{
    display: inline-block;
    background: #FFE0EB;
    color: #2A0C1B;
    border: 1px solid #BE2C55;
    border-radius: 4px;
    padding: 2px 6px;
    font-weight: 700;
    font-size: 7.5pt;
    margin-top: 3px;
  }}
  .exec-summary {{
    background: #FFF3F7;
    border-left: 3.5px solid #BE2C55;
    padding: 7px 10px;
    margin-bottom: 9px;
    font-size: 9pt;
  }}
  .exec-label {{
    font-size: 7pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #BE2C55;
    margin-bottom: 2px;
  }}
  .kf-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 6px;
    margin-bottom: 9px;
  }}
  .kf-card {{
    border: 1px solid #F8C6D8;
    border-radius: 5px;
    padding: 5px 7px;
    background: #FFF9FB;
  }}
  .kf-label {{
    font-size: 6.8pt;
    color: #5C2B42;
    font-weight: 600;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }}
  .kf-val {{
    font-size: 11pt;
    font-weight: 800;
    color: #2A0C1B;
    margin: 1px 0;
  }}
  .kf-unit {{
    font-size: 7.5pt;
    font-weight: 600;
    color: #BE2C55;
  }}
  .kf-meta {{
    font-size: 6.8pt;
    color: #6B3B52;
  }}
  .cite, .cite-inline {{
    color: #BE2C55;
    font-weight: 700;
  }}
  .sections-wrap {{
    columns: 1;
    margin-bottom: 7px;
  }}
  .section {{
    margin-bottom: 6px;
  }}
  .section h2 {{
    font-size: 9.5pt;
    font-weight: 700;
    color: #2A0C1B;
    border-bottom: 1px solid #FFE0EB;
    padding-bottom: 1px;
    margin-bottom: 3px;
  }}
  .conflict-box {{
    background: #fffbeb;
    border: 1px solid #fcd34d;
    border-radius: 4px;
    padding: 5px 8px;
    margin-bottom: 7px;
    font-size: 8pt;
  }}
  .box-title {{
    font-weight: 700;
    color: #92400e;
    font-size: 7.5pt;
    text-transform: uppercase;
    margin-bottom: 2px;
  }}
  .conflict-box ul, .limitations ul {{
    margin-left: 14px;
  }}
  .limitations {{
    font-size: 7.4pt;
    color: #5C2B42;
    margin-bottom: 7px;
  }}
  .lim-label {{
    font-weight: 700;
    color: #2A0C1B;
  }}
  .sources {{
    border-top: 1.5px solid #2A0C1B;
    padding-top: 5px;
  }}
  .sources-title {{
    font-size: 7.5pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #BE2C55;
    margin-bottom: 3px;
  }}
  .source-row {{
    font-size: 7.2pt;
    color: #2A0C1B;
    margin-bottom: 2px;
    line-height: 1.28;
  }}
  .source-row a {{
    color: #BE2C55;
    text-decoration: none;
  }}
  .src-id {{
    font-weight: 700;
    color: #2A0C1B;
  }}
  .tier {{
    display: inline-block;
    padding: 0 4px;
    border-radius: 3px;
    font-weight: 700;
    font-size: 6.5pt;
    margin: 0 2px;
  }}
  .tier-1 {{ background: #dcfce7; color: #166534; }}
  .tier-2 {{ background: #FFE0EB; color: #2A0C1B; }}
  .tier-3 {{ background: #fef3c7; color: #92400e; }}
  .stale {{ color: #b45309; font-weight: 600; }}
</style>
</head>
<body>
  <div class="page" id="brief-root">
    <div class="header">
      <div>
        <div class="kicker">Verified Analyst Market Brief · Single-Page Edition</div>
        <h1>{html.escape(brief.title)}</h1>
      </div>
      <div class="meta-right">
        <div>Generated {html.escape(brief.generated_at[:10])}</div>
        <div class="score-pill">{fc.verified}/{fc.claims_extracted} Claims Verified · {len(brief.sources)} Sources</div>
      </div>
    </div>

    <div class="exec-summary">
      <div class="exec-label">Executive Summary</div>
      <div>{_format_prose_html(brief.executive_summary)}</div>
    </div>

    <div class="kf-grid">{kf_cards}</div>

    <div class="sections-wrap">{sections_html}</div>

    {conflicts_html}
    {limitations_html}

    <div class="sources">
      <div class="sources-title">Verified Source Ledger</div>
      {sources_html}
    </div>
  </div>
</body>
</html>
"""


async def render_brief_pdf(brief: Brief, output_path: Path | None = None) -> bytes:
    """Render Brief to a strictly single-page A4 PDF using Playwright Chromium."""
    html_str = brief_to_html(brief)
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            page = await browser.new_page(viewport={"width": 794, "height": 1123})
            await page.set_content(html_str, wait_until="load")
            # Measure scroll height and scale cleanly so content fits strictly on 1 A4 page
            scroll_height = await page.evaluate("document.documentElement.scrollHeight")
            target_height = 1010.0  # A4 height (1123px) minus top/bottom margins
            scale = 1.0
            if scroll_height > target_height:
                scale = max(0.35, min(1.0, target_height / float(scroll_height)))
            pdf_bytes = await page.pdf(
                format="A4",
                print_background=True,
                scale=scale,
                page_ranges="1",
            )
        finally:
            await browser.close()

    # Verify strict 1-page invariant
    reader = PdfReader(io.BytesIO(pdf_bytes))
    if len(reader.pages) != 1:
        raise RuntimeError(f"Expected 1-page A4 PDF, generated {len(reader.pages)} pages")

    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(pdf_bytes)
    return pdf_bytes
