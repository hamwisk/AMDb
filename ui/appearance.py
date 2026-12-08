from PyQt5.QtGui import QColor, QPalette
from PyQt5.QtWidgets import QApplication

ACCENTS = {"Blue": "#1853a0", "Purple": "#673b91", "Green": "#226447"}


def read_appearance(config):
    app = QApplication.instance()
    default_size = max(8, min(18, app.font().pointSize() or 10))

    def size(key, default, low, high):
        try:
            return max(low, min(high, int(config.get_config_option("Display", key, default))))
        except (ValueError, TypeError):
            return default

    theme = config.get_config_option("Display", "theme", "System")
    accent = config.get_config_option("Display", "tab_accent", "Blue")
    return (theme if theme in ("System", "Light", "Dark") else "System",
            size("text_size", default_size, 8, 18), size("title_size", 20, 12, 32),
            accent if accent in ACCENTS else "Blue")


def apply_appearance(config):
    app = QApplication.instance()
    if not hasattr(app, "_desktop_palette"):
        app._desktop_palette = QPalette(app.palette())
        app._desktop_style = app.style().objectName()
    theme, text_size, title_size, accent = read_appearance(config)
    style = app._desktop_style if theme == "System" else "Fusion"
    # Restore the native style before applying the new palette and stylesheet.
    app.setStyleSheet("")
    if app.style().objectName().lower() != style.lower():
        app.setStyle(style)
    palette = QPalette(app._desktop_palette)
    if theme != "System":
        dark = theme == "Dark"
        palette = app.style().standardPalette()
        for role, light, night in (
                (QPalette.Window, "#f5f5f5", "#292c30"), (QPalette.Base, "#ffffff", "#202327"),
                (QPalette.Button, "#ededed", "#35393e"), (QPalette.AlternateBase, "#eeeeee", "#31353a"),
                (QPalette.ToolTipBase, "#fffbea", "#35393e")):
            palette.setColor(role, QColor(night if dark else light))
        for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText, QPalette.ToolTipText):
            palette.setColor(role, QColor("#f0f1f2" if dark else "#202020"))
            palette.setColor(QPalette.Disabled, role, QColor("#a2a6ab" if dark else "#686868"))
        palette.setColor(QPalette.Highlight, QColor("#255b95"))
        palette.setColor(QPalette.HighlightedText, QColor("white"))
        palette.setColor(QPalette.Link, QColor("#83bcff" if dark else "#174e92"))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QWidget {{ font-size: {text_size}pt; }}
        QLabel#movie_title {{ font-size: {title_size}pt; font-weight: bold; }}
        QSplitter::handle:horizontal {{ background: palette(mid); }}
        QTabWidget#display_tabs QTabBar::tab {{
            padding: 3px 6px; border-bottom: 3px solid transparent;
        }}
        QTabWidget#display_tabs QTabBar::tab:selected {{
            background: {ACCENTS[accent]}; color: white; font-weight: bold;
            border-bottom: 3px solid white;
        }}
    """)
