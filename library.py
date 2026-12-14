from pathlib import Path
from functools import partial
from hashlib import sha256

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListView, QMenu, QMessageBox, QStyledItemDelegate, QPushButton, QScrollArea, QSizeGrip, QStyle, QStyleOptionViewItem, QStyleOptionToolButton, QStylePainter, QToolButton, QVBoxLayout, QWidget,
)

import uttu
import character_assets
import voice


class ResourceGroupDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        option = QStyleOptionViewItem(option)
        option.state &= ~QStyle.StateFlag.State_HasFocus
        super().paint(painter, option, index)
        if option.state & QStyle.StateFlag.State_Selected:
            rect = option.rect.adjusted(3, 5, 0, -5)
            rect.setWidth(2)
            painter.fillRect(rect, QColor("#df6931"))


class Completion(QObject):
    finished = Signal(object, object, object)

    def __init__(self):
        super().__init__()
        self.finished.connect(self.deliver, Qt.ConnectionType.QueuedConnection)

    def deliver(self, callback, result, error):
        callback(result, error)


class Job(QRunnable):
    def __init__(self, operation, callback, completion):
        super().__init__()
        self.operation = operation
        self.callback = callback
        self.completion = completion

    def run(self):
        try:
            result = self.operation()
        except Exception as error:
            result, failure = None, str(error)
        else:
            failure = None
        try:
            self.completion.finished.emit(self.callback, result, failure)
        except RuntimeError:
            # Qt may have torn down the signal object while the app is closing.
            pass


completion = None


def submit(operation, callback):
    global completion
    if completion is None:
        completion = Completion()
    QThreadPool.globalInstance().start(Job(operation, callback, completion))


class PanelTitleBar(QWidget):
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window().windowHandle()
            if window and window.startSystemMove():
                event.accept()
                return
        super().mousePressEvent(event)


class PanelDialog(QDialog):
    def __init__(self, desk, title, *, resizable=False):
        super().__init__(desk.menu)
        self.setObjectName("uttuPopup")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle(title)
        self.setWindowIcon(desk.windowIcon())
        self.setStyleSheet(desk.panel_style)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)
        bar = PanelTitleBar()
        bar.setObjectName("panelTitleBar")
        bar.setFixedHeight(44)
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(0, 0, 0, 0)
        heading = QLabel(title)
        heading.setObjectName("panelTitle")
        heading.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        bar_layout.addWidget(heading, 1)
        close = QPushButton("×")
        close.setObjectName("panelClose")
        close.setFixedSize(44, 42)
        close.setToolTip("关闭")
        close.setAccessibleName("关闭")
        close.clicked.connect(self.reject)
        bar_layout.addWidget(close)
        outer.addWidget(bar)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(14, 13, 14, 13)
        self.body.setSpacing(10)
        outer.addLayout(self.body, 1)
        if resizable:
            grip = QSizeGrip(self)
            grip.setFixedSize(14, 14)
            outer.addWidget(grip, 0, Qt.AlignmentFlag.AlignRight)


class ResourceCard(QToolButton):
    def __init__(self, key):
        super().__init__()
        self.key = key
        self.overlay_text = ""

    def set_overlay(self, text):
        if self.overlay_text != text:
            self.overlay_text = text
            self.setAccessibleDescription(text)
            self.update()

    def paintEvent(self, event):
        if not self.overlay_text:
            super().paintEvent(event)
            return

        option = QStyleOptionToolButton()
        self.initStyleOption(option)
        ratio = self.devicePixelRatioF()
        thumbnail = option.icon.pixmap(option.iconSize, ratio)
        if thumbnail.isNull():
            thumbnail = QPixmap(option.iconSize * ratio)
            thumbnail.setDevicePixelRatio(ratio)
            thumbnail.fill(Qt.GlobalColor.transparent)
        size = thumbnail.deviceIndependentSize()
        rect = QRectF(0, 0, size.width(), size.height())

        # Draw into the icon itself so Qt places the overlay exactly where
        # it normally paints the unmodified thumbnail.
        with QPainter(thumbnail) as overlay:
            overlay.fillRect(rect, QColor(12, 10, 9, 190))
            overlay.setFont(self.font())
            overlay.setPen(QColor("#fff2df"))
            overlay.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.overlay_text)

        option.icon = QIcon(thumbnail)
        painter = QStylePainter(self)
        painter.drawComplexControl(QStyle.ComplexControl.CC_ToolButton, option)
        painter.end()


class ResourceLibrary(PanelDialog):
    bundle_progress = Signal(str)
    wallpaper_progress = Signal(str)
    PAGE_SIZE = 12

    def __init__(self, desk, people=False):
        super().__init__(desk, "人物档案" if people else "背景剪贴簿", resizable=True)
        self.desk = desk
        self.people = people
        self.page = 0
        self.generation = 0
        self.busy = False
        self.downloading_key = None
        self.card_overlay = ""
        self.bundle_progress.connect(self.show_bundle_progress, Qt.ConnectionType.QueuedConnection)
        self.wallpaper_progress.connect(self.show_wallpaper_progress, Qt.ConnectionType.QueuedConnection)
        self.resize(780, 590)
        layout = self.body
        controls = QHBoxLayout()
        self.group = QComboBox()
        group_view = QListView(self.group)
        group_view.setStyleSheet(
            "QListView { background: #242220; outline: 0; "
            "selection-background-color: #342820; selection-color: #efd6b8; }"
            "QListView::item { padding: 4px 7px; border: 0; outline: 0; }"
        )
        group_view.setItemDelegate(ResourceGroupDelegate(group_view))
        self.group.setView(group_view)
        self.group.addItem("本地资源", None)
        self.group.currentIndexChanged.connect(self.change_group)
        controls.addWidget(self.group)
        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索人物" if people else "搜索壁纸")
        self.search.textChanged.connect(self.change_group)
        controls.addWidget(self.search, 1)
        self.online = QPushButton("浏览 UTTU")
        self.online.clicked.connect(self.load_catalog)
        controls.addWidget(self.online)
        if not people:
            self.pack = QPushButton("下载整组")
            self.pack.clicked.connect(self.download_pack)
            self.pack.setEnabled(False)
            controls.addWidget(self.pack)
            add = QPushButton("导入图片")
            add.clicked.connect(self.import_local)
            controls.addWidget(add)
        else:
            self.visibility = QPushButton()
            self.visibility.clicked.connect(self.toggle_character_visibility)
            self.update_visibility_button()
            controls.addWidget(self.visibility)
        layout.addLayout(controls)
        self.status = QLabel()
        self.status.setObjectName("panelStatus")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        panel = QWidget()
        self.grid = QGridLayout(panel)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(panel)
        layout.addWidget(scroll, 1)
        footer = QHBoxLayout()
        self.previous = QPushButton("上一页")
        self.previous.clicked.connect(lambda: self.move_page(-1))
        self.next = QPushButton("下一页")
        self.next.clicked.connect(lambda: self.move_page(1))
        self.count = QLabel()
        self.count.setObjectName("panelCount")
        footer.addWidget(self.previous)
        footer.addWidget(self.count, 1)
        footer.addWidget(self.next)
        layout.addLayout(footer)
        self.catalog = None
        self.render()

    def run_task(self, operation, finish, message, *, card_key=None, overlay="下载中…", finish_when_hidden=False):
        if self.busy:
            return
        self.busy = True
        self.set_downloading_card(card_key, overlay)
        self.status.setText(message)
        self.online.setEnabled(False)
        if not self.people:
            self.pack.setEnabled(False)

        def complete(result, error):
            self.busy = False
            self.set_downloading_card(None)
            if not self.isVisible() and not finish_when_hidden:
                return
            self.online.setEnabled(True)
            if not self.people:
                self.pack.setEnabled(bool(self.group.currentData()))
            if error:
                self.status.setText("操作失败 · " + error)
            else:
                self.status.clear()
                finish(result)

        submit(operation, complete)

    def set_downloading_card(self, key, overlay="下载中…"):
        self.downloading_key = key
        self.card_overlay = overlay if key is not None else ""
        for index in range(self.grid.count()):
            card = self.grid.itemAt(index).widget()
            card.set_overlay(self.card_overlay if card.key == key else "")

    def show_wallpaper_progress(self, key):
        if self.busy:
            self.set_downloading_card(key)

    def load_catalog(self):
        def loaded(data):
            self.catalog = data
            if self.group.count() == 1:
                if self.people:
                    self.group.addItem("UTTU 人物", "people")
                else:
                    for version in data:
                        self.group.addItem(version.replace("_", "."), version)
            if self.group.currentIndex() == 1:
                self.change_group()
            else:
                self.group.setCurrentIndex(1)

        self.run_task(uttu.characters if self.people else uttu.backgrounds,
                      loaded, "正在读取 UTTU 目录…")

    def change_group(self, *_):
        self.page = 0
        self.render()

    def move_page(self, offset):
        self.page += offset
        self.render()

    def render(self):
        self.generation += 1
        while self.grid.count():
            self.grid.takeAt(0).widget().deleteLater()

        group = self.group.currentData()
        if group and self.people:
            items = self.catalog
        elif group:
            items = self.catalog[group]
        elif self.people:
            items = []
            for slug, record in self.desk.state.get("characters", {}).items():
                title = record.get("title") or slug
                if title.casefold() == slug.casefold():
                    title = {"sentinel": "玛丽安娜", "marsha": "玛尔莎"}.get(slug, title)
                items.append((title, slug, record.get("thumb") or ""))
        else:
            paths = [self.desk.default_wallpaper, *map(Path, self.desk.state.get("library", []))]
            paths += sorted((self.desk.backgrounds).rglob("*.webp"))
            items = [("箱子内" if p == self.desk.default_wallpaper else p.stem, p, "")
                     for p in dict.fromkeys(paths) if p.is_file()]

        query = self.search.text().strip().casefold()
        items = [item for item in items if query in f"{item[0]} {item[1]}".casefold()]
        pages = max(1, (len(items) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.page = min(self.page, pages - 1)
        start = self.page * self.PAGE_SIZE
        for index, item in enumerate(items[start:start + self.PAGE_SIZE]):
            title, key, thumb = item
            card = ResourceCard(key)
            card.set_overlay(self.card_overlay if key == self.downloading_key else "")
            card.setObjectName("resourceCard")
            card.setText(title)
            card.setToolTip(f"{title} · 下载并使用" if group else title)
            card.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            card.setIconSize(QSize(84, 84) if self.people else QSize(208, 116))
            card.setMinimumSize(142 if self.people else 212, 115 if self.people else 146)
            card.clicked.connect(partial(self.activate, item, group))
            if self.people and not group:
                card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
                card.customContextMenuRequested.connect(partial(self.character_menu, card, title, key))
            cols = 4 if self.people else 3
            self.grid.addWidget(card, index // cols, index % cols)
            if isinstance(key, Path):
                card.setIcon(QIcon(str(key)))
            elif self.people and not group:
                record = self.desk.state["characters"][key]
                stem = record.get("default")
                portrait = self.desk.character_assets / "l2d" / "l2d-thumbs" / f"{stem}.webp"
                if portrait.is_file():
                    card.setIcon(QIcon(str(portrait)))
                elif thumb or stem:
                    self.thumbnail(card, thumb or f"{uttu.ART}/headicon_small/{stem}.webp")
            elif thumb:
                self.thumbnail(card, thumb)
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled(self.page + 1 < pages)
        self.count.setText(f"{len(items)} 项 · {self.page + 1} / {pages}")
        if not self.people:
            self.pack.setEnabled(bool(group) and not self.busy)

    def verify_character(self, title, slug):
        """Re-check the character against the website and fill in anything missing,
        including variants, motions, expressions and voices added upstream."""
        record = self.desk.state.get("characters", {}).get(slug) or {}
        before_stems = set(record.get("resource_stems", ())) | {
            stem for _, stem in record.get("variants", ())
        }
        before_voices = (record.get("bundle") or {}).get("voices", 0)
        thumb = record.get("thumb", "")
        current = self.desk.current_stem() if self.desk.state.get("character") == slug else None

        def verify():
            return character_assets.install_character(
                slug, self.desk.character_assets,
                self.desk.character_assets, self.bundle_progress.emit
            )

        def verified(result):
            result.setdefault("title", record.get("title") or title)
            result.setdefault("thumb", record.get("thumb") or thumb)
            result["voice_language"] = record.get("voice_language", "en")
            self.desk.state.setdefault("characters", {})[slug] = result
            if current and self.desk.state.get("character") == slug:
                self.desk.save_scene()
            self.render()
            after_stems = set(result.get("resource_stems", ())) | {
                stem for _, stem in result.get("variants", ())
            }
            new_stems = after_stems - before_stems
            pack = result.get("bundle") or {}
            new_voices = max(0, pack.get("voices", 0) - before_voices)
            notes = []
            notes.append(f"新增造型 {len(new_stems)}" if new_stems else "造型无变化")
            notes.append(f"新增语音 {new_voices}" if new_voices else "语音无变化")
            if pack.get("failed"):
                notes.append("仍需补齐：" + "、".join(pack["failed"]))
            if pack.get("unavailable") or pack.get("missing_files"):
                count = len(pack.get("unavailable", ())) + pack.get("missing_files", 0)
                notes.append(f"来源站缺少 {count} 项")
            complete = not new_stems and not new_voices and not pack.get("failed") and not (
                pack.get("unavailable") or pack.get("missing_files")
            )
            if complete:
                notes.insert(0, "已是最新")
            self.status.setText(f"「{title}」" + " · ".join(notes))

        self.run_task(verify, verified, f"正在对照网页检查「{title}」…", card_key=slug)

    def character_menu(self, card, title, slug, position):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu::item { padding: 4px 32px 4px 20px; }
            QMenu::right-arrow { right: 9px; }
        """)
        verify = menu.addAction("检查完整性")
        verify.setEnabled(not self.busy)
        languages = menu.addMenu("切换语音语言")
        languages.setEnabled(not self.busy)
        selected = self.desk.state.get("characters", {}).get(slug, {}).get("voice_language", "en")
        actions = {}
        for code, label in voice.VOICE_LANGUAGES.items():
            action = languages.addAction(label)
            action.setCheckable(True)
            action.setChecked(code == selected)
            actions[action] = code
        # Hide the delete item when this is the last remaining character in the list.
        characters = self.desk.state.get("characters", {})
        count = len(characters)
        remove = None
        if count > 1 and slug != "marsha":
            menu.addSeparator()
            remove = menu.addAction("删除角色")
            remove.setEnabled(not self.busy)
        chosen = menu.exec(card.mapToGlobal(position))
        if chosen in actions:
            self.select_voice_language(slug, actions[chosen])
            return
        if chosen == verify:
            self.verify_character(title, slug)
            return
        if not remove or chosen != remove:
            return
        if QMessageBox.question(
            self, "删除角色", f"删除「{title}」及其已下载的语音、模型和动作？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        ) != QMessageBox.StandardButton.Yes:
            return
        if QThreadPool.globalInstance().activeThreadCount():
            self.status.setText("资源正在处理，请稍后再试。")
            return
        desk = self.desk
        records = desk.state["characters"]
        record = records[slug]

        def owned_stems(entry):
            return set(entry.get("resource_stems", ())) | {stem for _, stem in entry["variants"]}

        stems = owned_stems(record)
        shared = {model[1] for model in desk.builtin_models.values()}
        for other, entry in records.items():
            if other != slug:
                shared.update(owned_stems(entry))

        def remove_files():
            character_assets.remove_character_assets(slug, stems - shared, desk.character_assets)
            if record.get("thumb"):
                thumbnail = desk.store / "previews" / f'{sha256(record["thumb"].encode()).hexdigest()}.webp'
                try:
                    thumbnail.unlink(missing_ok=True)
                except OSError:
                    pass

        def removed(_result):
            del records[slug]
            desk.warmed_stems.difference_update(stems - shared)
            if desk.state.get("character") == slug:
                desk.use_character(next(iter(records), None), show=not desk.state.get("character_hidden"))
            else:
                desk.save_scene()
            self.update_visibility_button()
            self.render()
            self.status.setText(f"已删除「{title}」")

        self.run_task(remove_files, removed, "正在删除角色…", card_key=slug,
                      overlay="删除中…", finish_when_hidden=True)

    def select_voice_language(self, slug, language):
        assets = self.desk.character_assets
        label = voice.VOICE_LANGUAGES[language]

        def download():
            clips = voice.voice_pack(slug, assets, assets, language=language)
            if not clips:
                raise ValueError(f"未能取得{label}语音，已保留当前语言")
            return len(clips)

        def applied(count):
            self.desk.state["characters"][slug]["voice_language"] = language
            self.desk.save_scene()
            self.status.setText(f"已切换为{label}语音 · {count} 条")

        self.run_task(download, applied, f"正在准备{label}语音…", card_key=slug)

    def thumbnail(self, card, url):
        generation = self.generation
        key = sha256(url.encode()).hexdigest()
        path = self.desk.store / "previews" / f"{key}.webp"
        if path.is_file():
            card.setIcon(QIcon(str(path)))
            return

        def show(target, error):
            if not error and self.isVisible() and generation == self.generation:
                card.setIcon(QIcon(str(target)))

        submit(partial(uttu.download, url, path), show)

    def activate(self, item, group, _checked=False):
        title, key, thumb = item
        if self.people:
            if self.busy:
                return
            record = self.desk.state.get("characters", {}).get(key)
            if record and character_assets.variant_present(
                record.get("default"), self.desk.character_assets
            ):
                self.desk.use_character(key)
                self.accept()
                return

            self.install_person(title, key, thumb)
        elif group:
            self.run_task(partial(uttu.wallpaper, item, group, self.desk.backgrounds),
                          self.desk.apply_wallpaper, "正在下载原图…", card_key=key)
        else:
            self.desk.apply_wallpaper(key)

    def show_bundle_progress(self, message):
        if self.busy and self.isVisible():
            self.status.setText(message)

    def install_person(self, title, slug, thumb):
        selected = self.desk.current_stem() if self.desk.state.get("character", "marsha") == slug else None

        def install():
            return character_assets.install_character(
                slug, self.desk.character_assets,
                self.desk.character_assets, self.bundle_progress.emit
            )

        def installed(record):
            previous = self.desk.state.get("characters", {}).get(slug, {})
            record.update(title=title, thumb=thumb, voice_language=previous.get("voice_language", "en"))
            self.desk.state.setdefault("characters", {})[slug] = record
            if selected and slug != "marsha":
                self.desk.save_scene()
            else:
                self.desk.use_character(slug)
            self.render()
            pack = record["bundle"]
            notes = [f"已保存 {len(record['variants'])} 套造型及 {pack['voices']} 条英文语音"]
            if pack["failed"]:
                notes.append("需补齐：" + "、".join(pack["failed"]))
            if not pack["voice_complete"]:
                notes.append("英文语音未下完")
            if pack["unavailable"] or pack["missing_files"]:
                count = len(pack["unavailable"]) + pack["missing_files"]
                notes.append(f"来源站缺少 {count} 项")
            if not pack["complete"]:
                notes.append("可在本地资源中右键「检查完整性」补齐")
            self.status.setText(" · ".join(notes))
            if pack["complete"] and not pack["unavailable"] and not pack["missing_files"]:
                self.accept()

        self.run_task(install, installed, "正在下载造型、动作、表情和英文语音…", card_key=slug)

    def download_pack(self):
        group = self.group.currentData()
        entries = self.catalog[group]

        def download_group():
            failures = 0
            for entry in entries:
                self.wallpaper_progress.emit(entry[1])
                try:
                    uttu.wallpaper(entry, group, self.desk.backgrounds)
                except OSError:
                    failures += 1
            return failures

        def finished(failures):
            self.status.setText(f"已保存 {len(entries) - failures} 张，失败 {failures} 张")

        self.run_task(download_group, finished, f"正在下载 {len(entries)} 张壁纸…")

    def import_local(self):
        picker = QFileDialog(self, "导入壁纸", "", "图片 (*.png *.jpg *.jpeg *.webp)")
        picker.setOption(QFileDialog.Option.DontUseNativeDialog)
        picker.setFileMode(QFileDialog.FileMode.ExistingFile)
        picker.setWindowIcon(self.windowIcon())
        picker.setStyleSheet(self.desk.panel_style)
        if picker.exec():
            selected = picker.selectedFiles()[0]
            entries = self.desk.state.setdefault("library", [])
            if selected not in entries:
                entries.append(selected)
            self.desk.apply_wallpaper(Path(selected))
            self.group.setCurrentIndex(0)
            self.change_group()

    def update_visibility_button(self):
        state = self.desk.state
        shown = bool(self.desk.current_stem()) and not state.get("character_hidden")
        self.visibility.setText("隐藏人物" if shown else "显示人物")
        self.visibility.setEnabled(shown or bool(state.get("characters")))

    def toggle_character_visibility(self):
        if self.busy:
            return
        state = self.desk.state
        if self.desk.current_stem():
            state["character_hidden"] = not state.get("character_hidden", False)
            self.desk.save_scene()
        else:
            self.desk.use_character(next(iter(state.get("characters", {})), None))
        self.update_visibility_button()
