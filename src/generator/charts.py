"""PPTX chart and table helpers using python-pptx chart API."""

from __future__ import annotations

from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.slide import Slide
from pptx.util import Cm, Pt
from pptx.dml.color import RGBColor

from src.models.schemas import PrognosisResult, YearlyProjection


def _hex_to_rgb(hex_color: str) -> RGBColor:
    """Convert hex color string to RGBColor."""
    h = hex_color.lstrip("#")
    return RGBColor(int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _fmt_czk(value: float) -> str:
    """Format CZK value in millions."""
    m = value / 1_000_000
    if abs(m) >= 1:
        return f"{m:,.1f} mil."
    return f"{value/1_000:,.0f} tis."


def add_bar_chart(
    slide: Slide,
    categories: list[str],
    series_data: dict[str, list[float]],
    left: float,
    top: float,
    width: float,
    height: float,
    title: str = "",
    colors: list[str] | None = None,
) -> None:
    """Add a clustered bar chart to a slide."""
    chart_data = CategoryChartData()
    chart_data.categories = categories
    for name, values in series_data.items():
        chart_data.add_series(name, values)

    chart_frame = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        Cm(left), Cm(top), Cm(width), Cm(height),
        chart_data,
    )
    chart = chart_frame.chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False

    if title:
        chart.has_title = True
        chart.chart_title.text_frame.text = title
        chart.chart_title.text_frame.paragraphs[0].font.size = Pt(11)

    if colors:
        for i, color in enumerate(colors):
            if i < len(chart.series):
                chart.series[i].format.fill.solid()
                chart.series[i].format.fill.fore_color.rgb = _hex_to_rgb(color)


def add_line_chart(
    slide: Slide,
    categories: list[str],
    series_data: dict[str, list[float]],
    left: float,
    top: float,
    width: float,
    height: float,
    title: str = "",
    colors: list[str] | None = None,
) -> None:
    """Add a line chart to a slide."""
    chart_data = CategoryChartData()
    chart_data.categories = categories
    for name, values in series_data.items():
        chart_data.add_series(name, values)

    chart_frame = slide.shapes.add_chart(
        XL_CHART_TYPE.LINE_MARKERS,
        Cm(left), Cm(top), Cm(width), Cm(height),
        chart_data,
    )
    chart = chart_frame.chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False

    if title:
        chart.has_title = True
        chart.chart_title.text_frame.text = title
        chart.chart_title.text_frame.paragraphs[0].font.size = Pt(11)

    if colors:
        for i, color in enumerate(colors):
            if i < len(chart.series):
                chart.series[i].format.line.color.rgb = _hex_to_rgb(color)
                chart.series[i].format.line.width = Pt(2.5)


def add_comparison_chart(
    slide: Slide,
    prognosis: PrognosisResult,
    left: float,
    top: float,
    width: float,
    height: float,
) -> None:
    """Add a 'scissors' effect comparison chart (profit with vs without AI)."""
    years = [str(p.rok) for p in prognosis.bez_ai]
    bez_profit = [p.zisk / 1_000_000 for p in prognosis.bez_ai]
    s_profit = [p.zisk / 1_000_000 for p in prognosis.s_ai]

    add_line_chart(
        slide,
        categories=years,
        series_data={
            "Bez AI": bez_profit,
            "S AI": s_profit,
        },
        left=left, top=top, width=width, height=height,
        title="Srovnání zisku (mil. Kč)",
        colors=["#E74C3C", "#27AE60"],
    )


def add_investment_table(
    slide: Slide,
    prognosis: PrognosisResult,
    left: float,
    top: float,
    width: float,
    height: float,
) -> None:
    """Add investment vs. returns summary table."""
    rows_data = [
        ("Celková investice", _fmt_czk(prognosis.celkova_investice)),
        ("Návratnost (ROI)", f"{prognosis.roi_mesice:.0f} měsíců"),
        ("Úspora za 5 let", _fmt_czk(prognosis.celkova_uspora_5let)),
        ("Roční úspora (rok 3+)", _fmt_czk(
            prognosis.s_ai[2].ai_uspory if len(prognosis.s_ai) > 2 else 0
        )),
    ]

    rows = len(rows_data) + 1
    cols = 2
    table_shape = slide.shapes.add_table(rows, cols, Cm(left), Cm(top), Cm(width), Cm(height))
    table = table_shape.table

    # Header
    for j, header in enumerate(["Ukazatel", "Hodnota"]):
        cell = table.cell(0, j)
        cell.text = header
        for p in cell.text_frame.paragraphs:
            p.font.bold = True
            p.font.size = Pt(11)

    # Data rows
    for i, (label, value) in enumerate(rows_data, start=1):
        table.cell(i, 0).text = label
        table.cell(i, 1).text = value
        for j in range(cols):
            for p in table.cell(i, j).text_frame.paragraphs:
                p.font.size = Pt(10)
