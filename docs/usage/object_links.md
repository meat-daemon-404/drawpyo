# Object links

Drawpyo can attach hyperlinks to diagram objects (and edges) through the
`link` / `link_target` properties. Links are serialized with Draw.io's
`UserObject` wrapper, alongside optional `tag` and `tooltip` metadata.

## External URL

```python
import drawpyo
from drawpyo.diagram import Object

file = drawpyo.File()
page = drawpyo.Page(file=file)
Object(
    value="Docs",
    page=page,
    link="https://example.com/docs",
    link_target="_blank",
)
```

## Internal page link

Internal navigation uses Draw.io's `data:page/id,<diagram_id>` form. The id
must be the destination **page's diagram id** (`page.diagram.id`), which is
what Draw.io writes on the `<diagram>` element:

```python
overview = drawpyo.Page(file=file, name="Overview")
details = drawpyo.Page(file=file, name="Details")
Object(
    value="Open details",
    page=overview,
    link=f"data:page/id,{details.diagram.id}",
)
```

## Metadata ownership

`tag`, `tooltip`, `link`, and `link_target` are the source of truth. When an
object also carries `user_object_attributes` / `object_attributes` for custom
keys, those custom keys are preserved, but the owned fields above always
follow the properties on export (including clearing a link by setting
`obj.link = None`).

### Linking to a Page directly

`Object(page=overview, link=details)` and `edge.add_link(details, link_target=None)`
use the id from the destination's exported `<diagram>`, not the Python Page
object's identity. No link is opened during serialization.

To copy a whole document, create the output pages first, then map the
original diagram ids to them. This preserves links even when the output
pages have different ids. For documents with distinct, nonempty page ids:

```python
parsed = drawpyo.load_diagrams("input.drawio")
output = drawpyo.File()
pages = {p.page_id: drawpyo.Page(file=output, name=p.name) for p in parsed}
for p in parsed:
    p.add_to(pages[p.page_id], page_map=pages)
```

Targets outside this map are preserved. Links back to the source page
follow the new page. A legacy one-page file without a diagram id may have
only one internal target: by default that is treated as a self-link for
compatibility. If the target is external to the file, pass `page_map={}`
to preserve it instead. Multiple unknown targets are never guessed.
