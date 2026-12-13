from typing import TYPE_CHECKING, Dict, Optional, Any, Union

if TYPE_CHECKING:
    from .page import Page


def _link_href(value: Optional[Union[str, "Page"]]) -> Optional[str]:
    if value is None or isinstance(value, str):
        return value
    # Avoid the import cycle: Page itself imports XMLBase.
    from .page import Page

    if isinstance(value, Page):
        return f"data:page/id,{value.diagram.id}"
    raise TypeError("link must be a URL, page link, Page, or None")


xmlize: Dict[str, str] = {}
xmlize[">"] = "&gt;"
xmlize["<"] = "&lt;"
xmlize["&"] = "&amp;"
xmlize['"'] = "&quot;"
xmlize["'"] = "&apos;"

# Escape control characters
xmlize["\n"] = "&#xa;"  # Newline
xmlize["\t"] = "&#x9;"  # Tab
xmlize["\r"] = "&#xd;"  # Carriage return


# When saving Draw.io uses this for single quotes and also has some funky XML character escaping
# (double escaping ampersands) but handles normal XML escapes (above) fine on loading
# xmlize["'"] = "&#39;"
# xmlize['"'] = "&#34;"
# xmlize["&"] = "&#38;"


class XMLBase:
    """
    XMLBase is the base class for all exportable objects in drawpyo. This class defines a few useful properties that drawpyo needs to use to generate a Draw.io file.
    """

    # Known UserObject / object wrapper keys owned by element properties.
    _WRAPPER_OWNED_KEYS = ("tags", "tooltip", "link", "linkTarget", "label")

    def __init__(self, **kwargs: Any) -> None:
        self._id: Union[int, str] = kwargs.get("id", id(self))
        self.xml_class: str = kwargs.get("xml_class", "xml_tag")

        # There's only one situation where XMLBase is called directly: to
        # create the two empty mxCell objects at the beginning of every
        # Draw.io diagram. The following declarations should be overwritten
        # in every other use case.
        self.xml_parent: Optional[Any] = kwargs.get("xml_parent", None)

        self._tag: Optional[str] = kwargs.get("tag", None)
        self._tooltip: Optional[str] = kwargs.get("tooltip", None)
        self._link = _link_href(kwargs.get("link"))
        self._link_target: Optional[str] = kwargs.get(
            "link_target", "_blank" if self._link else None
        )
        # Properties are the source of truth; sync into any existing wrapper dicts.
        self._sync_wrapper_owned_fields()

    @property
    def id(self) -> Union[int, str]:
        """
        id is a unique identifier. Draw.io generated diagrams use an ID many more characters but the app isn't picky when parsing so drawpyo just uses Python's built-in id() function as it guarantees unique identifiers.

        Returns:
            int: A unique identifier for the Draw.io object
        """
        return self._id

    @property
    def tag(self) -> Optional[str]:
        return self._tag

    @tag.setter
    def tag(self, value: Optional[str]) -> None:
        self._tag = value
        self._sync_wrapper_field("tags", value)

    @property
    def tooltip(self) -> Optional[str]:
        return self._tooltip

    @tooltip.setter
    def tooltip(self, value: Optional[str]) -> None:
        self._tooltip = value
        self._sync_wrapper_field("tooltip", value)

    @property
    def link(self) -> Optional[str]:
        return self._link

    @link.setter
    def link(self, value: Optional[Union[str, "Page"]]) -> None:
        self._link = _link_href(value)
        self._sync_wrapper_field("link", self._link)
        if value is None:
            # Clearing the link also drops linkTarget from wrappers.
            self._link_target = None
            self._sync_wrapper_field("linkTarget", None)

    @property
    def link_target(self) -> Optional[str]:
        return self._link_target

    @link_target.setter
    def link_target(self, value: Optional[str]) -> None:
        self._link_target = value
        if self._link:
            self._sync_wrapper_field("linkTarget", value)
        else:
            self._sync_wrapper_field("linkTarget", None)

    def add_link(
        self, link: Union[str, "Page"], link_target: Optional[str] = "_blank"
    ) -> None:
        """
        Add a link (external URL or internal draw.io page link such as
        ``data:page/id,<diagram_id>``) to this element.

        Args:
            link: The target URL, draw.io page link or destination Page.
            link_target (Optional[str]): The HTML link target attribute (e.g. ``"_blank"``).
                Defaults to ``"_blank"``. Pass ``None`` to omit ``linkTarget``.
        """
        self.link = link
        self.link_target = link_target

    def _wrapper_dicts(self) -> list:
        dicts = []
        for name in ("user_object_attributes", "object_attributes"):
            attrs = getattr(self, name, None)
            # Empty dicts are placeholders. Populating one would insert a new
            # wrapper on a plain cell or shadow the real wrapper's custom data.
            if isinstance(attrs, dict) and attrs:
                dicts.append(attrs)
        return dicts

    def _sync_wrapper_field(self, key: str, value: Optional[str]) -> None:
        for attrs in self._wrapper_dicts():
            if value is None:
                attrs.pop(key, None)
            else:
                attrs[key] = value

    def _sync_wrapper_owned_fields(self) -> None:
        self._sync_wrapper_field("tags", self._tag)
        self._sync_wrapper_field("tooltip", self._tooltip)
        self._sync_wrapper_field("link", self._link)
        if self._link:
            self._sync_wrapper_field("linkTarget", self._link_target)
        else:
            self._sync_wrapper_field("linkTarget", None)
        value = getattr(self, "value", None)
        if value is not None:
            self._sync_wrapper_field("label", value)

    def _apply_owned_fields_to_attrs(self, attrs: Dict[str, Any]) -> Dict[str, Any]:
        """Overlay property-owned wrapper keys onto a copy of ``attrs``.

        Properties are the source of truth: a ``None`` property removes the
        corresponding key even if it remains in the stored dictionary.
        """
        out = {k: v for k, v in attrs.items() if v is not None}
        if self.tag:
            out["tags"] = self.tag
        else:
            out.pop("tags", None)
        if self.tooltip:
            out["tooltip"] = self.tooltip
        else:
            out.pop("tooltip", None)
        if self.link:
            out["link"] = self.link
            if self.link_target:
                out["linkTarget"] = self.link_target
            else:
                out.pop("linkTarget", None)
        else:
            out.pop("link", None)
            out.pop("linkTarget", None)
        value = getattr(self, "value", None)
        if value is not None:
            out["label"] = value
        if "id" not in out:
            out["id"] = self.id
        return out

    def _format_wrapper_open_tag(self, tag: str, attrs: Dict[str, Any]) -> str:
        attrs = self._apply_owned_fields_to_attrs(attrs)
        open_tag = f"<{tag}"
        for att, value in attrs.items():
            xml_parameter = self.xml_ify(str(value))
            open_tag = open_tag + " " + att + '="' + xml_parameter + '"'
        return open_tag + ">"

    @property
    def attributes(self) -> Dict[str, Any]:
        """
        The most basic attributes of a Draw.io object. Extended by subclasses.

        Returns:
            dict: A dict containing an 'id' and 'xml_parent' object.
        """
        return {"id": self.id, "parent": self.xml_parent}

    ###########################################################
    # XML Tags
    ###########################################################

    @property
    def _has_wrapper_attributes(self) -> bool:
        return bool(
            getattr(self, "user_object_attributes", None)
            or getattr(self, "object_attributes", None)
        )

    @property
    def _uses_user_object_wrapper(self) -> bool:
        return bool(self.tag or self.tooltip or self.link) and not self._has_wrapper_attributes

    @property
    def xml_open_tag(self) -> str:
        """
        The open tag contains the name of the object but also the attribute tags. This property function concatenates all the attributes in the class along with the opening and closing angle brackets and returns them as a string.

        When the "tag" attribute tag is provided, a tags attribute is applied to the object. This allows for selecting, hiding, or displaying multiple elements in the diagram.
        When the "tooltip" attribute tag is provided, a tooltip attribute is applied to the object. This allows for extra information to be displayed when an element is hovered over in the diagram.
        When using tags or tooltips, the open_tag value and id are shifted to the <UserObject> tag.


        Example:
        <class_name attribute_name=attribute_value>

        Returns:
            str: The opening tag of the object with all the attributes.
        """
        if self._uses_user_object_wrapper:
            value = getattr(self, "value", None)
            label = "" if value is None else str(value)
            attrs = {"label": label, "id": self.id}
            open_user_object_tag = self._format_wrapper_open_tag("UserObject", attrs)

            open_tag = "<" + self.xml_class
            for att, value in self.attributes.items():
                if att == "id" or att == "value":
                    continue
                if value is not None:
                    xml_parameter = self.xml_ify(str(value))
                    open_tag = open_tag + " " + att + '="' + xml_parameter + '"'
            return open_user_object_tag + "\n" + open_tag + ">"
        open_tag = "<" + self.xml_class
        for att, value in self.attributes.items():
            if value is not None:
                xml_parameter = self.xml_ify(str(value))
                open_tag = open_tag + " " + att + '="' + xml_parameter + '"'
        return open_tag + ">"

    @property
    def xml_close_tag(self) -> str:
        """
        The closing tag contains the name of the object wrapped in angle brackets.

        Example:
        </class_name>

        Returns:
            str: The closing tag of the object with all the attributes.
        """
        if self._uses_user_object_wrapper:
            return "</{0}>\n</UserObject>".format(self.xml_class)
        return "</{0}>".format(self.xml_class)

    @property
    def xml(self) -> str:
        """
        All drawpyo exportable classes contain an xml property that returns the formatted string of their XML output.

        This default version of the function assumes no inner value so it just returns the opening tag closed with a '/>'. Subclasses that require more printing overload this function with their own implementation.

        Example:
        <class_name attribute_name=attribute_value/>

        Returns:
            str: A single XML tag containing the object name, style attributes, and a closer.
        """
        if self._uses_user_object_wrapper:
            return self.xml_open_tag[:-1] + " />\n</UserObject>"
        return self.xml_open_tag[:-1] + " />"

    def xml_ify(self, parameter_string: str) -> str:
        return self.translate_txt(parameter_string, xmlize)

    @staticmethod
    def translate_txt(string: str, replacement_dict: Dict[str, str]) -> str:
        new_str = ""
        for char in string:
            if char in replacement_dict:
                new_str = new_str + replacement_dict[char]
            else:
                new_str = new_str + char
        return new_str
