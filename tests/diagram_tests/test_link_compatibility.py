"""Test serialized destinations, not Python's unrelated Page.id."""

from pathlib import Path
import xml.etree.ElementTree as ET

import pytest

import drawpyo
from drawpyo.diagram import Edge, Object


def read_again(tmp_path: Path, file):
    path = tmp_path / "roundtrip.drawio"
    path.write_text(file.xml, encoding="utf-8")
    return drawpyo.load_diagrams(str(path))


@pytest.mark.parametrize("via", ["constructor", "assignment", "helper"])
@pytest.mark.parametrize("element", [Object, Edge])
def test_anchor_points_at_an_exported_diagram(via, element):
    file = drawpyo.File()
    page = drawpyo.Page(file=file)
    dest = drawpyo.Page(file=file, name="Destination")
    kwargs = {"link": dest} if via == "constructor" else {}
    node = element(page=page, **kwargs)
    if via == "assignment":
        node.link = dest
    elif via == "helper":
        node.add_link(dest, link_target=None)
    xml = ET.fromstring(file.xml)
    target = xml.find("./diagram[@name='Destination']")
    wrapper = xml.find(".//UserObject")
    assert wrapper.get("link") == "data:page/id," + target.get("id")
    if via == "helper":
        assert "linkTarget" not in wrapper.attrib


def test_editing_a_plain_object_does_not_create_a_wrapper():
    node = Object(value="v1", id="node")
    node.value = "v2"
    cell = ET.fromstring(node.xml)
    assert cell.tag == "mxCell"
    assert cell.get("value") == "v2" and cell.get("id") == "node"


def test_url_roundtrip_then_clear_preserves_only_the_legacy_custom_fields(tmp_path):
    file = drawpyo.File()
    page = drawpyo.Page(file=file)
    url = 'https://example.invalid/?k=A&B="β"'
    node = Object(
        id="node",
        page=page,
        value="A&B",
        link=url,
        link_target="_self",
        object_attributes={"custom": "retained"},
    )
    assert file.xml.count('link="https://example.invalid/?k=A&amp;B=&quot;β&quot;"') == 1
    (imported,) = read_again(tmp_path, file)
    link = imported.get_by_id(str(node.id))
    assert (link.value, link.link, link.link_target) == ("A&B", url, "_self")
    assert link.user_object_attributes["custom"] == "retained"
    link.link = None
    link.value = "重命名"
    output = drawpyo.File()
    imported.add_to(drawpyo.Page(file=output))
    wrapper = ET.fromstring(output.xml).find(".//UserObject")
    assert "link" not in wrapper.attrib and "linkTarget" not in wrapper.attrib
    (again,) = read_again(tmp_path, output)
    copy = again.get_by_id("node")
    assert copy.link is None and copy.link_target is None
    assert copy.value == "重命名"
    assert copy.user_object_attributes["custom"] == "retained"


def test_clear_wrapper_only_link_does_not_obscure_plain_cell():
    node = Object(value="plain", tag="tag", tooltip="tip", link="https://example.invalid")
    node.link = node.tag = node.tooltip = None
    assert ET.fromstring(node.xml).tag == "mxCell"


def test_known_self_other_and_external_survive_reexport(tmp_path):
    file = drawpyo.File()
    first = drawpyo.Page(file=file, name="One")
    second = drawpyo.Page(file=file, name="Two")
    cross = f"data:page/id,{second.diagram.id}"
    back = f"data:page/id,{first.diagram.id}"
    one = Object(id="a", value="Cross", page=first, link=cross)
    two = Object(id="b", value="Self", page=first, link=back)
    Edge(id="edge", page=first, source=one, target=two, label="Jump", link=cross)
    Object(id="c", page=second, link="data:page/id,outside")
    Object(id="d", page=second, link="https://example.invalid/?x=1&y=2")
    originals = read_again(tmp_path, file)
    output = drawpyo.File()
    pages = {d.page_id: drawpyo.Page(file=output, name=d.name) for d in originals}
    for d in originals:
        d.add_to(pages[d.page_id], page_map=pages)
    first_copy, second_copy = read_again(tmp_path, output)
    assert first_copy.get_by_id("a").link == "data:page/id," + second_copy.page_id
    assert first_copy.get_by_id("b").link == "data:page/id," + first_copy.page_id
    edge = first_copy.get_by_id("edge")
    assert edge.label == "Jump" and edge.link == "data:page/id," + second_copy.page_id
    assert (edge.source.id, edge.target.id) == ("a", "b")
    assert second_copy.get_by_id("c").link == "data:page/id,outside"
    assert second_copy.get_by_id("d").link == "https://example.invalid/?x=1&y=2"


@pytest.mark.parametrize("ambiguous", ["multiple_targets", "multiple_pages", "opt_out"])
def test_no_invented_self_link_for_unknown_sources(tmp_path, ambiguous):
    file = drawpyo.File()
    page = drawpyo.Page(file=file)
    Object(id="a", page=page, link="data:page/id,one")
    if ambiguous == "multiple_targets":
        Object(id="b", page=page, link="data:page/id,two")
    if ambiguous == "multiple_pages":
        drawpyo.Page(file=file)
    root = ET.fromstring(file.xml)
    root.find("./diagram").attrib.pop("id")
    path = tmp_path / "no_id.drawio"
    ET.ElementTree(root).write(path, encoding="utf-8")
    parsed = drawpyo.load_diagrams(str(path))[0]
    assert parsed.page_id is None
    if ambiguous == "opt_out":
        parsed.add_to(drawpyo.Page(), page_map={})
    else:
        parsed.add_to(drawpyo.Page())
    assert parsed.get_by_id("a").link == "data:page/id,one"


def test_unmapped_foreign_anchor_survives_reimport(tmp_path):
    file = drawpyo.File()
    page = drawpyo.Page(file=file)
    Object(id="x", page=page, link="data:page/id,other-page")
    (source,) = read_again(tmp_path, file)
    output = drawpyo.File()
    source.add_to(drawpyo.Page(file=output))
    (copy,) = read_again(tmp_path, output)
    assert copy.get_by_id("x").link == "data:page/id,other-page"


def test_explicit_map_does_not_redirect_sibling_or_external_targets(tmp_path):
    file = drawpyo.File()
    page = drawpyo.Page(file=file)
    Object(id="self", page=page, link=page)
    Object(id="known", page=page, link="data:page/id,alias")
    Object(id="foreign", page=page, link="data:page/id,unmapped")
    (parsed,) = read_again(tmp_path, file)
    output = drawpyo.File()
    first = drawpyo.Page(file=output)
    mapped = drawpyo.Page(file=output)
    parsed.add_to(first, page_map={"alias": mapped})
    head, tail = read_again(tmp_path, output)
    assert head.get_by_id("self").link == "data:page/id," + head.page_id
    assert head.get_by_id("known").link == "data:page/id," + tail.page_id
    assert head.get_by_id("foreign").link == "data:page/id,unmapped"
