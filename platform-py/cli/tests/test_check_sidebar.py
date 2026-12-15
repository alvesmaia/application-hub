"""`hub check`: the app sidebar keeps the contract's markup (CONTRATO-APP §30), so the collapsed rail stays icons
only. A title of the app's own or a label loose in an item would stick out of it, cut, with a sideways scroll."""

from hub_cli.sidebar_check import sidebar_problems

SDK = (
    '<div class="workspace demo-workspace" id="workspace"><aside class="app-sidebar" aria-label="Nav">'
    '<div class="sidebar-app"><div class="sidebar-app-row"><span class="app-icon"><svg></svg></span>'
    '<span><strong title="Demo">Demo</strong><small>Tag<br>line</small></span></div></div>'
    '<details class="sidebar-group has-icon" open><summary class="sidebar-caption" title="Admin"><svg></svg>'
    '<span>Admin</span><span class="nav-chevron"><svg></svg></span></summary>'
    '<nav class="sidebar-nav" aria-label="Admin"><a class="nav-item" href="/apps/demo/a"><svg></svg><span>A</span></a>'
    '<details class="nav-tree"><summary class="nav-item"><svg></svg><span>B</span></summary>'
    '<div class="nav-children"><a class="nav-item nav-child" href="/apps/demo/c"><span>C</span></a></div></details>'
    "</nav></details>"
    '<div class="sidebar-bottom"><div class="hub-user-note">Conectado como <strong>ana</strong></div>'
    '<button class="app-nav-toggle"><svg></svg><span>Recolher</span></button>'
    '<a class="back-link" href="/applications"><svg></svg><span>Voltar</span></a></div></aside>'
    '<section class="workspace-content"><h1>Title</h1>text</section></div>'
)


def test_sdk_sidebar_passes() -> None:
    assert sidebar_problems(SDK) == []


def test_a_title_of_its_own_is_refused() -> None:
    html = SDK.replace("<details", '<div class="menu-title">Relatórios</div><details', 1)
    assert sidebar_problems(html) == ["título fora de .sidebar-caption: 'Relatórios'"]


def test_a_label_loose_in_an_item_is_refused() -> None:
    html = SDK.replace("<span>A</span></a>", "Consolidado</a>")
    assert sidebar_problems(html) == ["rótulo do item fora de <span>: 'Consolidado'"]


def test_an_adapted_apps_original_sidebar_is_its_own() -> None:
    # CONTRATO-APP §29: an adapted app keeps its original sidebar markup (the shell's rail hides its text)
    html = SDK.replace("<details", '<div data-hub-original><p>Menu</p><a href="#">Loose</a></div><details', 1)
    assert sidebar_problems(html) == []


def test_no_sidebar_no_problem() -> None:
    assert sidebar_problems('<div class="workspace"><section>x</section></div>') == []
