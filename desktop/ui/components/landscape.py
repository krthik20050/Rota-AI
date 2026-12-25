"""Edition A landscape headers and in-app shortcut guide."""

from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QScrollArea, QVBoxLayout, QWidget

from ui.components.hub import button, label
from ui.styles.main_window_qss import ASSETS


class Landscape(QWidget):
    def __init__(self, name, subtitle=""):
        super().__init__()
        index = {"Dictionary": 0, "Snippets": 1, "Insights": 1, "Settings": 2, "Help": 3}.get(name)
        self.art = QPixmap(ASSETS + ("/ridge.jpg" if index is None else "/seasons.jpg"))
        self.source = QRectF(self.art.rect())
        if index is not None:
            h = self.art.height() / 4
            self.source = QRectF(0, h * index + 2, self.art.width(), h - 4)
        self.setObjectName("Landscape")
        if name == "Home":
            return
        self.setFixedHeight({"Settings": 122, "Help": 146, "Dictionary": 166}.get(name, 184))
        body = QVBoxLayout(self)
        body.setContentsMargins(32, 12, 16, 12)
        body.setSpacing(3)
        body.addStretch()
        body.addWidget(label(name, "LandscapeTitle"))
        if subtitle:
            body.addWidget(label(subtitle, "LandscapeCaption"))
        body.addStretch()

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHints(
                QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform
            )
            clip = QPainterPath()
            box = QRectF(self.rect())
            clip.addRoundedRect(box, 14, 14)
            p.setClipPath(clip)
            source = QRectF(self.source)
            source.setHeight(
                min(source.height(), source.width() * box.height() / max(1, box.width()))
            )
            p.drawPixmap(box, self.art, source)
            shade = QLinearGradient(0, 0, self.width(), 0)
            for stop, alpha in [(0, 65), (0.33, 125), (0.58, 0)]:
                shade.setColorAt(stop, QColor(5, 12, 14, alpha))
            p.fillRect(box, shade)


class HelpPage(QScrollArea):
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("PageContent")
        self.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 16, 16, 20)
        layout.setSpacing(12)
        layout.addWidget(Landscape("Help"))
        layout.addWidget(label("Dictate in any app", "GuideTitle"))
        self.steps = [label("", "BannerBody") for _ in range(3)]
        for step in self.steps:
            layout.addWidget(step)
        layout.addSpacing(12)
        layout.addWidget(label("Quick answers", "SectionHeading"))
        for q, a in [
            ("How do I cancel a recording?", "Press Escape while recording."),
            (
                "Where can I find a missed paste?",
                "Open History, select the dictation and choose Copy text. Click the text field and press Ctrl+V.",
            ),
            (
                "How do I correct a name?",
                "Open Dictionary and choose Add word. Enter the correct spelling and press Enter.",
            ),
            (
                "Which shortcuts can I use?",
                "Ctrl+1 through Ctrl+5 open Home, History, Dictionary, Snippets and Settings. Ctrl+, also opens Settings. To exit, choose Quit Rota in the tray.",
            ),
        ]:
            toggle = button(q + "     ⌄")
            toggle.setObjectName("Question")
            toggle.setCheckable(True)
            answer = label(a)
            answer.hide()
            toggle.toggled.connect(answer.setVisible)
            layout.addWidget(toggle)
            layout.addWidget(answer)
        layout.addStretch()

    def showEvent(self, event):
        from ui.pages._settings_sections import _hotkey_display_name

        key = (self.config or {}).get("hotkey", "f9")
        hold = (self.config or {}).get("hotkey_mode", "toggle") == "hold"
        name = "the middle mouse button" if key == "mouse_middle" else _hotkey_display_name(key)
        verb = "Hold" if hold else "Click" if key == "mouse_middle" else "Press"
        self.steps[0].setText(" ①    Place your cursor in a text field")
        self.steps[1].setText(f" ②    {verb} {name} and speak")
        self.steps[2].setText(" ③    " + ("Release to paste" if hold else verb + " again to paste"))
        super().showEvent(event)
