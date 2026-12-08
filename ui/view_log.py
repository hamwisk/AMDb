# ui/view_log.py
import re

from PyQt5 import QtGui
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QDialog, QApplication, QTableWidgetItem
from config.paths import asset_path
from ui.ui_view_log import Ui_LogViewer


class ViewLog(QDialog):
    def __init__(self, log_path, parent=None):
        super().__init__(parent)
        self.ui = Ui_LogViewer()
        self.ui.setupUi(self)

        icon = QtGui.QIcon()
        icon.addPixmap(QtGui.QPixmap(asset_path("amdb.ico")))
        self.setWindowIcon(icon)

        self.load_logs(log_path)
        self.adjust_dialog_size()  # Adjust the size based on the content
        self.center()  # Center the dialog on the screen

    def center(self):
        # Center the window on the screen
        frameGm = self.frameGeometry()
        screen = QApplication.desktop().screenNumber(QApplication.desktop().cursor().pos())
        centerPoint = QApplication.desktop().screenGeometry(screen).center()
        frameGm.moveCenter(centerPoint)
        self.move(frameGm.topLeft())

    def load_logs(self, log_path):
        try:
            with open(log_path, encoding="utf-8", errors="replace") as file:
                lines = file.read().splitlines()
        except OSError as error:
            lines = [f"Log file unavailable: {error.strerror or error}"]

        self.ui.logs_table.setRowCount(len(lines))
        dark = self.palette().base().color().lightness() < 128
        for row_num, line in enumerate(lines):
            match = re.match(r"^(\d{4}-\d{2}-\d{2} [\d:,]+) \[([^]]+)\]: (.*)$", line)
            date, log_type, log_message = match.groups() if match else ("", "", line)

            # Set the text color based on the log type
            if log_type == 'INFO':
                color = QColor("#81cc96" if dark else "#246b36")
            elif log_type == 'WARNING':
                color = QColor("#f4c572" if dark else "#865100")
            elif log_type == 'ERROR':
                color = QColor("#ff9898" if dark else "#a82020")
            else:
                color = self.palette().text().color()

            date_item = QTableWidgetItem(date)
            log_type_item = QTableWidgetItem(log_type)
            log_message_item = QTableWidgetItem(log_message)

            # Set the text color for each item
            log_type_item.setForeground(color)
            log_message_item.setForeground(color)

            self.ui.logs_table.setItem(row_num, 0, date_item)
            self.ui.logs_table.setItem(row_num, 1, log_type_item)
            self.ui.logs_table.setItem(row_num, 2, log_message_item)

    def adjust_dialog_size(self):
        # Resize the dialog to fit the table's content
        self.ui.logs_table.resizeColumnsToContents()
        table_width = sum([self.ui.logs_table.columnWidth(i) for i in range(self.ui.logs_table.columnCount())]) + 26
        table_height = self.ui.logs_table.verticalHeader().defaultSectionSize() * self.ui.logs_table.rowCount() + self.ui.logs_table.horizontalHeader().height()

        self.resize(table_width + 40, min(table_height + 80, 800))  # Add some padding and set a max height
