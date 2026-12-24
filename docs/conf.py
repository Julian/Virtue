import importlib.metadata
import re

project = "Virtue"
author = "Julian Berman"
copyright = f"2014, {author}"

release = importlib.metadata.version("virtue")
version = release.partition("-")[0]

language = "en"
default_role = "any"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.autosectionlabel",
    "sphinx.ext.coverage",
    "sphinx.ext.doctest",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
    "sphinx.ext.viewcode",
    "sphinx_copybutton",
    "sphinxcontrib.spelling",
    "sphinxext.opengraph",
]

pygments_style = "lovelace"
pygments_dark_style = "one-dark"

html_theme = "furo"

nitpick_ignore = [
    ("py:class", "R"),
]

_TYPE_ALIASES = {
    "HashTrieMap": "rpds.HashTrieMap",
    "Queue": "rpds.Queue",
    "unittest.case.TestCase": "unittest.TestCase",
}


def _resolve_type_aliases(app, env, node, contnode):
    if node.get("refdomain") == "py":
        target = _TYPE_ALIASES.get(node.get("reftarget"))
        if target is not None:
            node["reftarget"] = target


def setup(app):
    app.connect("missing-reference", _resolve_type_aliases, priority=400)


def entire_domain(host):
    return r"http.?://" + re.escape(host) + r"($|/.*)"


linkcheck_ignore = [
    entire_domain("img.shields.io"),
    "https://github.com/Julian/Virtue/actions",
    "https://github.com/Julian/Virtue/workflows/CI/badge.svg",
]

# = Extensions =

# -- autodoc --

autodoc_default_options = {
    "members": True,
    "member-order": "bysource",
}

# -- autosectionlabel --

autosectionlabel_prefix_document = True

# -- intersphinx --

intersphinx_mapping = dict(
    python=("https://docs.python.org/3", None),
    rpds=("https://rpds.readthedocs.io/en/stable/", None),
)

# -- sphinxcontrib-spelling --

spelling_word_list_filename = "spelling-wordlist.txt"
spelling_show_suggestions = True
