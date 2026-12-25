import pytest
from pptx import Presentation
from pptx.util import Inches

from ..pptx import PPTXKnowledge

BOX = (Inches(1), Inches(1), Inches(4), Inches(1))


@pytest.fixture
def slide_path(tmp_path):
    """One slide with a title, a body, a table and a group of two text boxes."""
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[1])
    slide.shapes.title.text = "Quarterly results"
    slide.placeholders[1].text = "Revenue grew\nCosts fell"

    table = slide.shapes.add_table(5, 2, *BOX).table
    rows = [("Region", "Sales"), ("North\nEast", "120"), ("South", ""), ("Total", "")]
    for row, values in enumerate(rows):
        for column, value in enumerate(values):
            table.cell(row, column).text = value
    table.cell(3, 0).merge(table.cell(3, 1))

    group = slide.shapes.add_group_shape()
    group.shapes.add_textbox(*BOX).text_frame.text = "Plan"
    nested = group.shapes.add_group_shape()
    nested.shapes.add_textbox(*BOX).text_frame.text = "Build"

    presentation.slides.add_slide(
        presentation.slide_layouts[5]
    ).shapes.title.text = "Next steps"
    path = tmp_path / "slides.pptx"
    presentation.save(path)
    return str(path)


def test_load_from_pptx(slide_path):
    documents = PPTXKnowledge(file_path=slide_path).load()

    assert [document.content for document in documents] == [
        "Quarterly results\n"
        "Revenue grew\n"
        "Costs fell\n"
        "Region | Sales\n"
        "North East | 120\n"
        "South | \n"
        "Total | \n"
        "Plan\n"
        "Build",
        "Next steps",
    ]
    assert all(document.metadata["source"] == slide_path for document in documents)
