from PyQt5.QtWidgets import (QApplication, QMainWindow, QTextEdit, QWidget, QHBoxLayout, 
QVBoxLayout, QPushButton, QFrame, QLabel, QSizePolicy, QProgressBar,
QLineEdit, QFormLayout, QStackedWidget, QScrollArea, QComboBox)
from PyQt5.QtGui import (QIcon, QPainter, QMovie, QColor, QTextCharFormat, QFont, QPixmap, 
QTextBlockFormat, QTextOption)
from PyQt5.QtCore import QObject, Qt, QSize, QTimer, QPropertyAnimation, pyqtSignal, QRect, QEasingCurve
from PyQt5.QtChart import QChart, QChartView, QLineSeries, QValueAxis, QPieSeries
from dotenv import dotenv_values
from html import escape
import random
import psutil
import sys
import os
import asyncio
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
import Frontend.GUI.GUI_main as GUI_main

# CPU Chart Component
class CPUChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.initUI()
        
    def initUI(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Title
        title = QLabel("CPU Usage")
        title.setStyleSheet("color: cyan; font-size: 22px; font-weight: bold;")
        title.setAlignment(Qt.AlignCenter)
        
        # Chart
        self.series = QLineSeries()
        self.chart = QChart()
        self.chart.addSeries(self.series)
        self.chart.setTitle("")
        self.chart.legend().hide()
        self.chart.setBackgroundBrush(QColor("#001428"))
        self.chart.setAnimationOptions(QChart.SeriesAnimations)
        
        # X axis is time (last 60 seconds)
        self.axisX = QValueAxis()
        self.axisX.setRange(0, 60)
        self.axisX.setLabelFormat("%d s")
        self.axisX.setLabelsColor(QColor("cyan"))
        self.chart.addAxis(self.axisX, Qt.AlignBottom)
        self.series.attachAxis(self.axisX)
        
        # Y axis is percentage
        self.axisY = QValueAxis()
        self.axisY.setRange(0, 100)
        self.axisY.setLabelFormat("%d%%")
        self.axisY.setLabelsColor(QColor("cyan"))
        self.chart.addAxis(self.axisY, Qt.AlignLeft)
        self.series.attachAxis(self.axisY)
        
        # Series appearance
        pen = self.series.pen()
        pen.setColor(QColor("#00AAFF"))
        pen.setWidth(2)
        self.series.setPen(pen)
        
        # Chart view
        self.chartView = QChartView(self.chart)
        self.chartView.setRenderHint(QPainter.Antialiasing)
        self.chartView.setStyleSheet("background-color: #001428; border: none;")
        
        # Add to layout
        layout.addWidget(title)
        layout.addWidget(self.chartView)
        
        # Initialize data
        self.data = [0] * 60
        self.updateSeries()
        
        # Timer to update CPU usage
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.updateCPU)
        self.timer.start(1000)  # Update every second
        
    def updateCPU(self):
        # Use the function from GUI_main.py
        cpu_percent = GUI_main.GetCPUUsage()
        self.data.pop(0)
        self.data.append(cpu_percent)
        self.updateSeries()
        
    def updateSeries(self):
        self.series.clear()
        for i, value in enumerate(self.data):
            self.series.append(i, value)

# GPU Chart Component (similar to CPU chart)
class GPUChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.initUI()
        
    def initUI(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Title
        title = QLabel("GPU Usage")
        title.setStyleSheet("color: cyan; font-size: 22px; font-weight: bold;")
        title.setAlignment(Qt.AlignCenter)
        
        # Chart
        self.series = QLineSeries()
        self.chart = QChart()
        self.chart.addSeries(self.series)
        self.chart.setTitle("")
        self.chart.legend().hide()
        self.chart.setBackgroundBrush(QColor("#001428"))
        
        # X axis is time (last 60 seconds)
        self.axisX = QValueAxis()
        self.axisX.setRange(0, 60)
        self.axisX.setLabelFormat("%d s")
        self.axisX.setLabelsColor(QColor("cyan"))
        self.chart.addAxis(self.axisX, Qt.AlignBottom)
        self.series.attachAxis(self.axisX)
        
        # Y axis is percentage
        self.axisY = QValueAxis()
        self.axisY.setRange(0, 100)
        self.axisY.setLabelFormat("%d%%")
        self.axisY.setLabelsColor(QColor("cyan"))
        self.chart.addAxis(self.axisY, Qt.AlignLeft)
        self.series.attachAxis(self.axisY)
        
        # Series appearance
        pen = self.series.pen()
        pen.setColor(QColor("#22FF88"))
        pen.setWidth(2)
        self.series.setPen(pen)
        
        # Chart view
        self.chartView = QChartView(self.chart)
        self.chartView.setRenderHint(QPainter.Antialiasing)
        self.chartView.setStyleSheet("background-color: #001428; border: none;")
        
        # Add to layout
        layout.addWidget(title)
        layout.addWidget(self.chartView)
        
        # Initialize data (simulated for demo)
        self.data = [0] * 60
        self.updateSeries()
        
        # Timer to update GPU usage (simulated)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.updateGPU)
        self.timer.start(1000)  # Update every second
        
    def updateGPU(self):
        # Simulated GPU data (replace with actual GPU monitoring if available)
        gpu_percent = random.randint(30, 80)
        self.data.pop(0)
        self.data.append(gpu_percent)
        self.updateSeries()
        
    def updateSeries(self):
        self.series.clear()
        for i, value in enumerate(self.data):
            self.series.append(i, value)

# RAM Pie Chart Component
class RAMPieChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.initUI()
        
    def initUI(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Title
        title = QLabel("RAM Usage")
        title.setStyleSheet("color: cyan; font-size: 22px; font-weight: bold;")
        title.setAlignment(Qt.AlignCenter)
        
        # Pie Chart
        self.series = QPieSeries()
        self.used_slice = self.series.append("Used", 50)
        self.free_slice = self.series.append("Free", 50)
        
        # Style slices
        self.used_slice.setBrush(QColor("#FF5500"))
        self.free_slice.setBrush(QColor("#00CCFF"))
        
        self.chart = QChart()
        self.chart.addSeries(self.series)
        self.chart.setTitle("")
        self.chart.legend().setVisible(True)
        self.chart.legend().setAlignment(Qt.AlignBottom)
        self.chart.legend().setLabelColor(QColor("cyan"))
        self.chart.setBackgroundBrush(QColor("#001428"))
        self.chart.setAnimationOptions(QChart.SeriesAnimations)
        
        # Chart view
        self.chartView = QChartView(self.chart)
        self.chartView.setRenderHint(QPainter.Antialiasing)
        self.chartView.setStyleSheet("background-color: #001428; border: none;")
        
        # Add to layout
        layout.addWidget(title)
        layout.addWidget(self.chartView)
        
        # Timer to update RAM usage
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.updateRAM)
        self.timer.start(1000)  # Update every second
        self.updateRAM()  # Initial update
        
    def updateRAM(self):
        # Use GetRAMUsage from GUI_main.py
        memory = GUI_main.GetRAMUsage()
        used_percent = memory["percent"]
        free_percent = 100 - used_percent
        
        self.used_slice.setValue(used_percent)
        self.free_slice.setValue(free_percent)
        
        # Update labels with percentage values - increased font size
        self.used_slice.setLabel(f"Used: {used_percent:.1f}%")
        self.free_slice.setLabel(f"Free: {free_percent:.1f}%")
        
        # Set larger font for the labels
        self.used_slice.setLabelFont(QFont("Segoe UI", 12, QFont.Bold))
        self.free_slice.setLabelFont(QFont("Segoe UI", 12, QFont.Bold))

# Network Data Component
class NetworkMonitor(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.initUI()
        
    def initUI(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Title
        title = QLabel("Network Activity")
        title.setStyleSheet("color: cyan; font-size: 18px; font-weight: bold;")
        title.setAlignment(Qt.AlignCenter)
        
        # Network data labels
        self.upload_label = QLabel("Upload: 0 KB/s")
        self.upload_label.setStyleSheet("color: #22FF88; font-size: 18px;")
        self.download_label = QLabel("Download: 0 KB/s")
        self.download_label.setStyleSheet("color: #22AAFF; font-size: 18px;")
        
        # Progress bars
        self.upload_bar = QProgressBar()
        self.upload_bar.setRange(0, 100)
        self.upload_bar.setValue(0)
        self.upload_bar.setStyleSheet("""
            QProgressBar {
                background-color: #001428;
                border: 1px solid #003366;
                border-radius: 5px;
                text-align: center;
                color: white;
            }
            QProgressBar::chunk {
                background-color: #22FF88;
                border-radius: 5px;
            }
        """)
        
        self.download_bar = QProgressBar()
        self.download_bar.setRange(0, 100)
        self.download_bar.setValue(0)
        self.download_bar.setStyleSheet("""
            QProgressBar {
                background-color: #001428;
                border: 1px solid #003366;
                border-radius: 5px;
                text-align: center;
                color: white;
            }
            QProgressBar::chunk {
                background-color: #22AAFF;
                border-radius: 5px;
            }
        """)
        
        # Add to layout
        layout.addWidget(title)
        layout.addWidget(self.upload_label)
        layout.addWidget(self.upload_bar)
        layout.addSpacing(10)
        layout.addWidget(self.download_label)
        layout.addWidget(self.download_bar)
        layout.addStretch()
        
        # Initial network stats from GUI_main.py
        network_stats = GUI_main.GetNetworkUsage()
        self.last_upload = network_stats.bytes_sent
        self.last_download = network_stats.bytes_recv
        
        # Timer to update network stats
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.updateNetwork)
        self.timer.start(1000)  # Update every second
        
    def updateNetwork(self):
        # Get the latest network stats from GUI_main.py
        current = GUI_main.GetNetworkUsage()
        
        # Calculate speeds
        upload_speed = (current.bytes_sent - self.last_upload) / 1024  # KB/s
        download_speed = (current.bytes_recv - self.last_download) / 1024  # KB/s
        
        # Update labels
        self.upload_label.setText(f"Upload: {upload_speed:.1f} KB/s")
        self.download_label.setText(f"Download: {download_speed:.1f} KB/s")
        
        # Update progress bars (scale to max 10 MB/s for visualization)
        max_speed = 10240  # 10 MB/s
        upload_percent = min(int((upload_speed / max_speed) * 100), 100)
        download_percent = min(int((download_speed / max_speed) * 100), 100)
        
        self.upload_bar.setValue(upload_percent)
        self.download_bar.setValue(download_percent)
        
        # Store current values for next calculation
        self.last_upload = current.bytes_sent
        self.last_download = current.bytes_recv

# Clock Component
class DigitalClock(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.initUI()
        
    def initUI(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        self.time_label = QLabel()
        self.time_label.setStyleSheet("color: cyan; font-size: 32px; font-weight: bold;")
        self.time_label.setAlignment(Qt.AlignCenter)
        
        self.date_label = QLabel()
        self.date_label.setStyleSheet("color: #22AAFF; font-size: 18px;")
        self.date_label.setAlignment(Qt.AlignCenter)
        
        layout.addWidget(self.time_label)
        layout.addWidget(self.date_label)
        
        # Timer to update the clock
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.updateTime)
        self.timer.start(1000)
        self.updateTime()
        
    def updateTime(self):
        from datetime import datetime
        current = datetime.now()
        self.time_label.setText(current.strftime("%H:%M:%S"))
        self.date_label.setText(current.strftime("%A, %d %B %Y"))

# Settings Panel class - Fix save_settings method
class SettingsPanel(QWidget):
    settingsUpdated = pyqtSignal()  # Signal to notify when settings are updated
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.initUI()
        
    def initUI(self):
        # Load current settings from .env file
        self.env_vars = dotenv_values(".env")
        
        # Main layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        
        # Title
        title_label = QLabel("Settings")
        title_label.setStyleSheet("color: white; font-size: 24px; font-weight: bold; margin-bottom: 20px;")
        title_label.setAlignment(Qt.AlignCenter)
        main_layout.addWidget(title_label)

        # Create a scroll area for settings to ensure they all fit
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.NoFrame)
        scroll_area.setStyleSheet("""
            QScrollArea {
                background-color: transparent;
                border: none;
            }
            QScrollBar:vertical {
                border: none;
                background: #121212;
                width: 10px;
                margin: 0px 0px 0px 0px;
            }
            QScrollBar::handle:vertical {
                background: #555555;
                min-height: 20px;
                border-radius: 5px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical {
                border: none;
                background: none;
                color: none;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        
        # Widget to hold all settings
        settings_container = QWidget()
        settings_layout = QVBoxLayout(settings_container)
        settings_layout.setSpacing(25)
        
        # Form layout for settings
        form_layout = QFormLayout()
        form_layout.setVerticalSpacing(20)
        form_layout.setHorizontalSpacing(20)
        
        # Assistant Name Setting
        self.assistant_name_input = QLineEdit(self.env_vars.get("Assistantname", ""))
        self.assistant_name_input.setStyleSheet("""
            QLineEdit {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 5px;
                padding: 8px;
                font-size: 18px;
            }
            QLineEdit:focus {
                border: 1px solid #777;
            }
        """)
        
        # User Name Setting
        self.user_name_input = QLineEdit(self.env_vars.get("Username", ""))
        self.user_name_input.setStyleSheet("""
            QLineEdit {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 5px;
                padding: 8px;
                font-size: 18px;
            }
            QLineEdit:focus {
                border: 1px solid #777;
            }
        """)
        
        # GroqAPIKey Setting
        self.groq_api_key_input = QLineEdit(self.env_vars.get("GroqAPIKey", ""))
        self.groq_api_key_input.setStyleSheet("""
            QLineEdit {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 5px;
                padding: 8px;
                font-size: 18px;
            }
            QLineEdit:focus {
                border: 1px solid #777;
            }
        """)
        
        # Model Selection Dropdown
        self.model_selection = QComboBox()
        self.model_selection.addItems(["gemma2-9b-it", "llama3-70b-8192", "llama-guard-3-8b"])
        
        # Set current model from .env if it exists
        current_model = self.env_vars.get("ModelName", "gemma2-9b-it")
        index = self.model_selection.findText(current_model)
        if index >= 0:
            self.model_selection.setCurrentIndex(index)
        
        self.model_selection.setStyleSheet("""
            QComboBox {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 5px;
                padding: 8px;
                font-size: 18px;
                min-width: 200px;
            }
            QComboBox:focus {
                border: 1px solid #777;
            }
            QComboBox::drop-down {
                border: none;
                width: 30px;
            }
            QComboBox::down-arrow {
                image: none;
                width: 16px;
                height: 16px;
            }
            QComboBox QAbstractItemView {
                background-color: #444;
                color: white;
                selection-background-color: #555;
                selection-color: white;
                border: 1px solid #777;
            }
        """)
        
        # Theme Selection Dropdown
        self.theme_selection = QComboBox()
        self.theme_selection.addItems(["Dark Blue", "Dark Purple", "Dark Green", "Dark Orange"])
        
        # Set current theme from .env if it exists
        current_theme = self.env_vars.get("Theme", "Dark Blue")
        index = self.theme_selection.findText(current_theme)
        if index >= 0:
            self.theme_selection.setCurrentIndex(index)
        
        self.theme_selection.setStyleSheet("""
            QComboBox {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 5px;
                padding: 8px;
                font-size: 18px;
                min-width: 200px;
            }
            QComboBox:focus {
                border: 1px solid #777;
            }
            QComboBox::drop-down {
                border: none;
                width: 30px;
            }
            QComboBox::down-arrow {
                image: none;
                width: 16px;
                height: 16px;
            }
            QComboBox QAbstractItemView {
                background-color: #444;
                color: white;
                selection-background-color: #555;
                selection-color: white;
                border: 1px solid #777;
            }
        """)
        
        # Font Size Selection
        self.font_size_selection = QComboBox()
        self.font_size_selection.addItems(["Small", "Medium", "Large", "Extra Large"])
        
        # Set current font size from .env if it exists
        current_font_size = self.env_vars.get("FontSize", "Medium")
        index = self.font_size_selection.findText(current_font_size)
        if index >= 0:
            self.font_size_selection.setCurrentIndex(index)
        
        self.font_size_selection.setStyleSheet("""
            QComboBox {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 5px;
                padding: 8px;
                font-size: 18px;
                min-width: 200px;
            }
            QComboBox:focus {
                border: 1px solid #777;
            }
            QComboBox::drop-down {
                border: none;
                width: 30px;
            }
            QComboBox::down-arrow {
                image: none;
                width: 16px;
                height: 16px;
            }
            QComboBox QAbstractItemView {
                background-color: #444;
                color: white;
                selection-background-color: #555;
                selection-color: white;
                border: 1px solid #777;
            }
        """)
        
        # Sound notifications toggle
        self.sound_notifications = QPushButton("Sound Notifications")
        self.sound_notifications.setCheckable(True)
        self.sound_notifications.setChecked(self.env_vars.get("SoundNotifications", "On") == "On")
        self.sound_notifications.setStyleSheet("""
            QPushButton {
                background-color: #333;
                color: white;
                border: 1px solid #555;
                border-radius: 5px;
                padding: 8px;
                font-size: 18px;
                text-align: left;
            }
            QPushButton:checked {
                background-color: #0b57d0;
                border: 1px solid #0b57d0;
            }
            QPushButton:hover {
                background-color: #444;
            }
        """)
        
        # Add all fields to form layout
        form_layout.addRow("Assistant Name:", self.assistant_name_input)
        form_layout.addRow("Username:", self.user_name_input)
        form_layout.addRow("GroqAPIKey:", self.groq_api_key_input)
        form_layout.addRow("Model:", self.model_selection)
        form_layout.addRow("Theme:", self.theme_selection)
        form_layout.addRow("Font Size:", self.font_size_selection)
        form_layout.addRow("", self.sound_notifications)
        
        # Style form labels
        for i in range(form_layout.rowCount()):
            label_item = form_layout.itemAt(i, QFormLayout.LabelRole)
            if label_item:
                label = label_item.widget()
                if isinstance(label, QLabel):
                    label.setStyleSheet("color: white; font-size: 18px;")
        
        # Add form layout to settings layout
        settings_layout.addLayout(form_layout)
        
        # About Section
        about_label = QLabel("About")
        about_label.setStyleSheet("color: white; font-size: 22px; font-weight: bold; margin-top: 20px;")
        settings_layout.addWidget(about_label)
        
        app_info = QLabel("NULL AI Assistant v1.0\nDeveloped by Saurabh Surendrakumar Maurya")
        app_info.setStyleSheet("color: #AAA; font-size: 16px;")
        settings_layout.addWidget(app_info)
        
        # Save button
        self.save_button = QPushButton("Save Settings")
        self.save_button.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px 20px;
                font-size: 18px;
                font-weight: bold;
                margin-top: 20px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
            QPushButton:pressed {
                background-color: #3e8e41;
            }
        """)
        self.save_button.setCursor(Qt.PointingHandCursor)
        self.save_button.clicked.connect(self.save_settings)
        
        # Add settings container to scroll area
        scroll_area.setWidget(settings_container)
        
        # Add scroll area and save button to main layout
        main_layout.addWidget(scroll_area, 1)
        main_layout.addWidget(self.save_button, alignment=Qt.AlignCenter)
        
        # Close button with icon
        self.close_button = QPushButton()
        self.close_button.setFixedSize(30, 30)
        self.close_button.setStyleSheet("""
            QPushButton {
                background-color: #FF5555;
                color: white;
                border: none;
                border-radius: 15px;
            }
            QPushButton:hover {
                background-color: #FF3333;
            }
        """)
        # Set the close icon
        close_icon = QPixmap(GUI_main.GraphicsDirectoryPath('Close.png'))
        close_icon = close_icon.scaled(15, 15, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.close_button.setIcon(QIcon(close_icon))
        self.close_button.setIconSize(QSize(15, 15))
        
        # Position close button absolutely at top-right
        self.close_button.setParent(self)
        self.close_button.move(10, 10)
        
        # Set fixed width for the panel
        self.setFixedWidth(400)
        self.setStyleSheet("background-color: #202030; border-left: 1px solid #444;")
        
    def save_settings(self):
        # Collect settings data
        settings_data = {
            "assistant_name": self.assistant_name_input.text(),
            "username": self.user_name_input.text(),
            "groq_api_key": self.groq_api_key_input.text(),
            "model_name": self.model_selection.currentText(),
            "theme": self.theme_selection.currentText(),
            "font_size": self.font_size_selection.currentText(),
            "sound_notifications": self.sound_notifications.isChecked()
        }
        
        # Use SaveSettings from GUI_main.py
        success = GUI_main.SaveSettings(settings_data)
        
        # Show success message
        if success:
            if hasattr(self, 'status_label'):
                self.status_label.setVisible(False)
                
            self.status_label = QLabel("Settings updated successfully!")
            self.status_label.setStyleSheet("color: #4CAF50; font-size: 18px; margin-top: 10px;")
            self.status_label.setAlignment(Qt.AlignCenter)
            self.layout().addWidget(self.status_label)
            
            # Notify that settings were updated
            self.settingsUpdated.emit()
            
            # Hide status after 3 seconds
            QTimer.singleShot(3000, lambda: self.status_label.setVisible(False))

# Modify ChatSection to match FullConversationScreen style
class ChatSection(QWidget):
    conversationClicked = pyqtSignal()  # New signal when conversation title is clicked
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.initUI()
        
        # Initialize chat state
        self.last_content = ""
        self.message_count = 0
        
        # Load initial messages
        self.initialLoadMessages()
        
        # Set up timer to check for new messages automatically
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self.loadMessage)
        self.update_timer.start(500)  # Check every 500ms for new messages
    
    def initUI(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        
        # Initialize message count to ensure we can track properly
        self.message_count = 0
        self.last_content = ""
        
        # Title container with icon
        title_container = QHBoxLayout()
        title_container.setSpacing(5)
        title_container.setAlignment(Qt.AlignCenter)
        
        # Title (now clickable)
        self.title = QPushButton("Conversation")
        self.title.setStyleSheet("""
            QPushButton {
                color: cyan;
                font-size: 22px;
                font-weight: bold;
                background: transparent;
                border: none;
                text-align: center;
            }
            QPushButton:hover {
                color: #22AAFF;
                text-decoration: underline;
            }
        """)
        self.title.setCursor(Qt.PointingHandCursor)
        self.title.clicked.connect(lambda: self.conversationClicked.emit())
        
        # Add chats icon
        chats_icon_label = QLabel()
        chats_icon = QPixmap(GUI_main.GraphicsDirectoryPath('Chats.png'))
        chats_icon = chats_icon.scaled(28, 28, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        chats_icon_label.setPixmap(chats_icon)
        
        # Add to title container
        title_container.addWidget(self.title)
        title_container.addWidget(chats_icon_label)
        
        # Chat content container
        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_scroll.setFrameShape(QFrame.NoFrame)
        self.chat_scroll.setStyleSheet("""
            QScrollArea {
                background-color: #121212;
                border: 1px solid #333333;
                border-radius: 10px;
            }
            QScrollBar:vertical {
                border: none;
                background: #121212;
                width: 10px;
                margin: 0px 0px 0px 0px;
            }
            QScrollBar::handle:vertical {
                background: #555555;
                min-height: 20px;
                border-radius: 5px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical {
                border: none;
                background: none;
                color: none;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        
        # Enable mouse tracking for double-click detection
        self.chat_scroll.viewport().installEventFilter(self)
        
        # Create content widget for chat bubbles
        self.chat_content = QWidget()
        self.chat_content_layout = QVBoxLayout(self.chat_content)
        self.chat_content_layout.setContentsMargins(15, 15, 15, 15)
        self.chat_content_layout.setSpacing(16)
        self.chat_content_layout.addStretch()
        
        self.chat_scroll.setWidget(self.chat_content)
        
        # Status label
        self.status_label = QLabel("Available...")
        self.status_label.setStyleSheet("color: #22AAFF; font-size: 18px;")
        self.status_label.setAlignment(Qt.AlignCenter)
        
        # Microphone button
        self.mic_button = QPushButton()
        self.mic_button.setFixedSize(50, 50)
        self.mic_button.setCursor(Qt.PointingHandCursor)
        self.mic_button.setStyleSheet("""
            QPushButton {
                background-color: #001428;
                border: 2px solid #22AAFF;
                border-radius: 25px;
            }
            QPushButton:hover {
                background-color: #002a56;
            }
        """)
        
        # Load mic icon
        self.toggled = True
        # Set the icon to the mic on icon with size 42X42
        self.mic_button.setIcon(QIcon(GUI_main.GraphicsDirectoryPath('Mic_on.png')))
        self.mic_button.setIconSize(QSize(42, 42))
        self.mic_button.clicked.connect(self.toggle_icon)
        
        # Add a send button next to the mic button
        self.send_button = QPushButton()
        self.send_button.setFixedSize(45, 45)
        self.send_button.setCursor(Qt.PointingHandCursor)
        self.send_button.setStyleSheet("""
            QPushButton {
                background-color: #212121;
                border: 1px solid #444;
                border-radius: 22px;
            }
            QPushButton:hover {
                background-color: #2a2a2a;
            }
        """)
        
        # Add to layout
        layout.addLayout(title_container)
        layout.addWidget(self.chat_scroll, 1)
        layout.addWidget(self.status_label)
        layout.addWidget(self.mic_button, alignment=Qt.AlignHCenter)
        
        # Timer to check for messages and status
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.loadMessage)
        self.timer.timeout.connect(self.updateStatus)
        self.timer.start(100)
        
        # Initial load of messages
        self.initialLoadMessages()
    
    def initialLoadMessages(self):
        """Load all messages the first time the chat appears"""
        try:
            # Use LoadMessages from GUI_main.py
            messages = GUI_main.LoadMessages()
            
            if messages:
                # Clear any existing content
                self.clearChatContent()
                
                # Add all messages
                for sender, msg in messages:
                    if msg and msg.strip():  # Only add non-empty messages
                        self.addMessageBubble(msg, sender, False)
                
                # Store conversation state
                # We need to read the file content to maintain backward compatibility
                with open(GUI_main.TempDirectoryPath('Responses.data'), "r", encoding="utf-8") as file:
                    self.last_content = file.read()
                    
                self.message_count = len(messages)
                
                # Scroll to bottom after initial load
                QTimer.singleShot(100, lambda: self.chat_scroll.verticalScrollBar().setValue(
                    self.chat_scroll.verticalScrollBar().maximum()))
                    
        except Exception as e:
            print(f"Error loading initial messages in ChatSection: {e}")

    def eventFilter(self, obj, event):
        # Check if the event is a mouse double-click on the chat scroll area
        if obj == self.chat_scroll.viewport() and event.type() == event.MouseButtonDblClick:
            self.conversationClicked.emit()
            return True
        return super().eventFilter(obj, event)
        
    def toggle_icon(self):
        self.toggled = not self.toggled
        if self.toggled:
            # Load the mic on icon with size 42X42
            self.mic_button.setIcon(QIcon(GUI_main.GraphicsDirectoryPath('Mic_on.png')))
            self.mic_button.setIconSize(QSize(42, 42))
            GUI_main.MicButtonInitialed()
            self.status_label.setText("Listening...")
            self.status_label.setVisible(True)
            GUI_main.SetAssistantStatus("Status: Listening...")
        else:
            # Load the mic off icon with size 42X42
            self.mic_button.setIcon(QIcon(GUI_main.GraphicsDirectoryPath('Mic_off.png')))
            self.mic_button.setIconSize(QSize(42, 42))
            GUI_main.MicButtonClosed()
            self.status_label.setText("Microphone off")
            self.status_label.setVisible(True)
            GUI_main.SetAssistantStatus("Status: Microphone off")
        
        # Hide status after 2 seconds
        QTimer.singleShot(2000, lambda: self.status_label.setVisible(False))
    
    def loadMessage(self):
        try:
            with open(GUI_main.TempDirectoryPath('Responses.data'), "r", encoding="utf-8") as file:
                content = file.read()
                
                # Only process if content is not empty
                if content and content.strip():
                    # Check if the content has changed
                    if content != self.last_content:
                        # Use LoadMessages from GUI_main.py to get new messages
                        new_messages = GUI_main.LoadMessages()
                        
                        # Add only messages that were not already rendered.
                        for sender, msg in new_messages[self.message_count:]:
                            if msg and msg.strip():  # Only add non-empty messages
                                self.addMessageBubble(msg, sender, False)
                        
                        # Store current conversation state
                        self.last_content = content
                        self.message_count = len(new_messages)
                        
                        # Scroll to bottom after loading new messages
                        QTimer.singleShot(50, self.scrollToBottom)
                    
        except FileNotFoundError:
            pass
        except Exception as e:
            print(f"Error loading messages in ChatSection: {e}")
    
    def clearChatContent(self):
        # Remove all widgets except the stretch at the end
        while self.chat_content_layout.count() > 1:
            item = self.chat_content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            
    def updateStatus(self):
        try:
            status = GUI_main.GetAssistantStatus()
            if status and status.startswith("Status:"):
                status_text = status.replace("Status:", "").strip()
                if status_text == "Available...":
                    self.status_label.setText(status_text)
                else:
                    self.status_label.setText(status_text)
        except Exception:
            pass
    def addMessageBubble(self, message, sender, auto_scroll=True):
        # Create a message bubble widget
        bubble = QWidget()
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(0, 0, 0, 0)
        
        # Get names from .env
        username = dotenv_values(".env").get("Username", "User")
        assistantname = GUI_main.RefreshAssistantName()
        
        if sender == "Assistant":
            # Assistant message styling for full conversation view
            message_label = QLabel()
            message_label.setTextFormat(Qt.RichText)
            message_label.setWordWrap(True)
            message_label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            message_label.setCursor(Qt.IBeamCursor)
            
            # Convert newlines to HTML breaks and add style for text wrapping
            html_message = escape(message).replace('\n', '<br>')
            html_with_style = f"""<div style='white-space: pre-wrap; word-wrap: break-word; width: 770px;'><span style='color: #00FFFF; font-weight: bold;'>{assistantname}</span><br>{html_message}</div>"""
            message_label.setText(html_with_style)
            
            # Style with CSS for full conversation view
            message_label.setStyleSheet("""
                QLabel {
                    background-color: #0b57d0;
                    color: white;
                    border-radius: 20px;
                    padding: 12px 16px;
                    font-size: 18px;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    line-height: 1.4;
                }
            """)
            
            # Fixed width for assistant messages in full conversation view
            message_label.setFixedWidth(340)
            
            bubble_layout.addWidget(message_label, 0, Qt.AlignLeft)
            
            # Fixed height for assistant messages in the mini chat
            # Minimum height is 100px and maximum height is 150px.
            message_label.setMinimumHeight(100)
            message_label.setMaximumHeight(150)
            
        else:
            # User message styling for full conversation view
            message_label = QLabel()
            message_label.setTextFormat(Qt.RichText)
            message_label.setWordWrap(True)
            message_label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            message_label.setCursor(Qt.IBeamCursor)
            
            # Convert newlines to HTML breaks and add style for text wrapping
            html_message = escape(message).replace('\n', '<br>')
            html_with_style = f"""<div style='white-space: pre-wrap; word-wrap: break-word; min-width: 170px; max-width: 370px;'><span style='color: #00FFFF; font-weight: bold;'>{username}</span><br>{html_message}</div>"""
            message_label.setText(html_with_style)
            
            # Style with CSS for full conversation view
            message_label.setStyleSheet("""
                QLabel {
                    background-color: #303030;
                    color: white;
                    border-radius: 20px;
                    padding: 12px 16px;
                    font-size: 18px;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    line-height: 1.4;
                }
            """)
            
            # Fixed width for user messages in the mini chat
            message_label.setFixedWidth(280)
            
            bubble_layout.addWidget(message_label, 0, Qt.AlignRight)
            # Fixed height for user messages in the mini chat
            # Minimum height is 70px and maximum height is 300px to prevent text hiding
            message_label.setMinimumHeight(100)
            message_label.setMaximumHeight(300)
            
        # Add bubble to chat content, before the stretch
        self.chat_content_layout.insertWidget(self.chat_content_layout.count() - 1, bubble)
        
        # Scroll to bottom only if auto_scroll is True
        if auto_scroll:
            QTimer.singleShot(50, self.scrollToBottom)
    
    def scrollToBottom(self):
        """Scroll to the bottom of the chat area with a slight delay for smooth animation"""
        try:
            vsb = self.chat_scroll.verticalScrollBar()
            # Use animation for smoother scrolling
            self.scroll_animation = QPropertyAnimation(vsb, b"value")
            self.scroll_animation.setDuration(200)  # 200ms animation
            self.scroll_animation.setStartValue(vsb.value())
            self.scroll_animation.setEndValue(vsb.maximum())
            self.scroll_animation.setEasingCurve(QEasingCurve.OutCubic)
            self.scroll_animation.start()
        except Exception as e:
            # Fallback to direct scrolling if animation fails
            print(f"Scroll animation error: {e}")
            vsb = self.chat_scroll.verticalScrollBar()
            vsb.setValue(vsb.maximum())

    def addMessage(self, message, color):
        cursor = self.chat_text_edit.textCursor()
        format = QTextCharFormat()
        formatm = QTextBlockFormat()
        formatm.setTopMargin(10)
        formatm.setLeftMargin(10)
        format.setForeground(QColor(color))
        cursor.setCharFormat(format)
        cursor.setBlockFormat(formatm)
        cursor.insertText(message + "\n")
        self.chat_text_edit.setTextCursor(cursor)

# New FullConversationScreen Class
class FullConversationScreen(QWidget):
    backSignal = pyqtSignal()  # Signal to go back to main screen
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.initUI()
        
        # Initialize message count to ensure we can track properly
        self.message_count = 0
        self.last_content = ""
        
        # Initial load of messages
        self.initialLoadMessages()
        
        # Set up timer to check for new messages automatically
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self.loadMessage)
        self.update_timer.start(500)  # Check every 500ms for new messages
        
    def initUI(self):
        # Main layout
        self.main_layout = QHBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)
        
        # Chat container
        self.chat_container = QWidget()
        self.chat_layout = QVBoxLayout(self.chat_container)
        # Set the contents margins to 0 on all sides
        self.chat_layout.setContentsMargins(0, 0, 0, 0)
        
        # Header with back button and title
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(15, 15, 15, 15)
        
        self.back_button = QPushButton("Back")
        self.back_button.setStyleSheet("""
            QPushButton {
                background-color: #004080;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 8px 15px;
                font-size: 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #005AA0;
            }
        """)
        self.back_button.setCursor(Qt.PointingHandCursor)
        self.back_button.clicked.connect(lambda: self.backSignal.emit())
        
        # Set back button icon
        back_icon = QPixmap(GUI_main.GraphicsDirectoryPath('go_back.png'))
        back_icon = back_icon.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.back_button.setIcon(QIcon(back_icon))
        self.back_button.setIconSize(QSize(40, 40))
        
        # Set the title label to the back button
        self.title_label = QLabel(f"{GUI_main.RefreshAssistantName()} Conversation")
        self.title_label.setStyleSheet("color: cyan; font-size: 24px; font-weight: bold;")
        self.title_label.setAlignment(Qt.AlignCenter)
        
        # Set the settings button to the right of the title label
        self.settings_button = QPushButton()
        self.settings_button.setFixedSize(40, 40)
        self.settings_button.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: white;
                border: none;
                border-radius: 20px;
            }
            QPushButton:hover {
                background-color: #ABABAB;
            }
        """)
        # Set the settings icon
        settings_icon = QPixmap(GUI_main.GraphicsDirectoryPath('Setting.png'))
        settings_icon = settings_icon.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.settings_button.setIcon(QIcon(settings_icon))
        self.settings_button.setIconSize(QSize(40, 40))
        
        # Set the cursor to a pointing hand
        self.settings_button.setCursor(Qt.PointingHandCursor)
        # Connect the settings button to the toggle settings panel method
        self.settings_button.clicked.connect(self.toggleSettingsPanel)
        # Add the back button, title label, and settings button to the header layout
        header_layout.addWidget(self.back_button)
        header_layout.addWidget(self.title_label, 1)  # Stretch title
        header_layout.addWidget(self.settings_button)
        
        # Create header container with border bottom
        header_container = QWidget()
        header_container.setLayout(header_layout)
        header_container.setStyleSheet("""
            background-color: #000814;
            border-bottom: 1px solid #333;
        """)
        
        # Chat area with scroll
        self.chat_scroll_area = QScrollArea()
        self.chat_scroll_area.setWidgetResizable(True)
        self.chat_scroll_area.setFrameShape(QFrame.NoFrame)
        self.chat_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.chat_scroll_area.setStyleSheet("""
            QScrollArea {
                background-color: #121212;
                border: none;
            }
            QScrollBar:vertical {
                border: none;
                background: #121212;
                width: 10px;
                margin: 0px 0px 0px 0px;
            }
            QScrollBar::handle:vertical {
                background: #555555;
                min-height: 20px;
                border-radius: 5px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
            QScrollBar::up-arrow:vertical, QScrollBar::down-arrow:vertical {
                border: none;
                background: none;
                color: none;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """)
        
        # Chat content widget with more horizontal space
        self.chat_content = QWidget()
        self.chat_content_layout = QVBoxLayout(self.chat_content)
        # Set the contents margins to 80px on the left and right
        self.chat_content_layout.setContentsMargins(150, 20, 150, 20)
        # Set the spacing to 24px
        self.chat_content_layout.setSpacing(24)
        # Add a stretch to push all messages to the top
        self.chat_content_layout.addStretch()
        # Set the chat content to the scroll area
        self.chat_scroll_area.setWidget(self.chat_content)
        
        # Scroll to bottom button
        self.scroll_bottom_button = QPushButton()
        self.scroll_bottom_button.setFixedSize(60, 60)
        self.scroll_bottom_button.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: white;
                border: none;
                border-radius: 25px;
                font-size: 20px;
                font-weight: bold;
            }
        """)
        # Load scroll icon
        scroll_icon = QPixmap(GUI_main.GraphicsDirectoryPath('go_down.png'))
        scroll_icon = scroll_icon.scaled(60, 60, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.scroll_bottom_button.setIcon(QIcon(scroll_icon))
        # Set the icon size with a 10px margin
        self.scroll_bottom_button.setIconSize(QSize(60, 60))
        # Set the cursor to a pointing hand
        self.scroll_bottom_button.setCursor(Qt.PointingHandCursor)
        self.scroll_bottom_button.clicked.connect(self.scrollToBottom)
        
        # Position the scroll button at the bottom center
        self.scroll_bottom_button.setParent(self.chat_scroll_area)
        
        # Will be properly positioned in resizeEvent
        self.scroll_bottom_button.hide()  # Hide initially
        
        # Status area with "Thinking..." or other status messages
        self.status_area = QLabel("")
        self.status_area.setAlignment(Qt.AlignCenter)
        self.status_area.setStyleSheet("""
            color: #22AAFF;
            font-size: 16px;
                padding: 10px;
            background-color: #121212;
        """)
        self.status_area.setVisible(False)  # Only show when needed
        
        # Input area
        input_container = QWidget()
        input_layout = QHBoxLayout(input_container)
        input_layout.setContentsMargins(15, 15, 15, 15)
        
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Type your message here...")
        self.input_field.setStyleSheet("""
            QLineEdit {
                background-color: #212121;
                color: white;
                border: 1px solid #444;
                border-radius: 20px;
                padding: 12px 15px;
                font-size: 17px;
            }
            QLineEdit:focus {
                border: 1px solid #555;
            }
        """)
        
        self.mic_button = QPushButton()
        self.mic_button.setFixedSize(45, 45)
        self.mic_button.setCursor(Qt.PointingHandCursor)
        self.mic_button.setStyleSheet("""
            QPushButton {
                background-color: #212121;
                border: 1px solid #444;
                border-radius: 22px;
            }
            QPushButton:hover {
                background-color: #2a2a2a;
            }
        """)
        
        # Load mic icon
        self.toggled = True
        self.mic_button.setIcon(QIcon(GUI_main.GraphicsDirectoryPath('Mic_on.png')))
        self.mic_button.clicked.connect(self.toggle_icon)
        
        # Add a send button next to the mic button
        self.send_button = QPushButton()
        self.send_button.setFixedSize(45, 45)
        self.send_button.setCursor(Qt.PointingHandCursor)
        self.send_button.setStyleSheet("""
            QPushButton {
                background-color: #212121;
                border: 1px solid #444;
                border-radius: 22px;
            }
            QPushButton:hover {
                background-color: #2a2a2a;
            }
        """)
        
        # Load send icon
        send_icon = QPixmap(GUI_main.GraphicsDirectoryPath('Send.png'))
        self.send_button.setIcon(QIcon(send_icon))
        self.send_button.setIconSize(QSize(25, 25))
        self.send_button.clicked.connect(self.sendMessage)
        
        # Connect the returnPressed signal to sendMessage
        self.input_field.returnPressed.connect(self.sendMessage)
        
        input_layout.addWidget(self.input_field, 1)
        input_layout.addWidget(self.mic_button)
        input_layout.addWidget(self.send_button)
        
        # Input container with top border
        input_container.setStyleSheet("""
            background-color: #121212;
            border-top: 1px solid #333;
        """)
        
        # Main layout assembly
        self.chat_layout.addWidget(header_container, 0)
        self.chat_layout.addWidget(self.chat_scroll_area, 1)
        self.chat_layout.addWidget(self.status_area, 0)
        self.chat_layout.addWidget(input_container, 0)
        
        # Create settings panel (hidden initially)
        self.settings_panel = SettingsPanel(self)
        self.settings_panel.hide()
        self.settings_panel.close_button.clicked.connect(self.hideSettingsPanel)
        self.settings_panel.settingsUpdated.connect(self.updateAfterSettingsChange)
        
        # Add main components to layout
        self.main_layout.addWidget(self.chat_container, 1)
        
        # Set the background color
        self.setStyleSheet("background-color: #121212;")
        
        # Timer to check for messages and status
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.loadMessage)
        self.timer.timeout.connect(self.updateStatus)
        self.timer.timeout.connect(self.updateScrollButtonVisibility)
        self.timer.start(100)
        
        # Position the settings panel on resize
        self.settings_panel.setParent(self)
    
    def updateScrollButtonVisibility(self):
        """Show scroll button when not at bottom, hide when at bottom"""
        vsb = self.chat_scroll_area.verticalScrollBar()
        if vsb.value() < vsb.maximum() - 20:  # Not at bottom
            if not self.scroll_bottom_button.isVisible():
                self.scroll_bottom_button.show()
        else:
            if self.scroll_bottom_button.isVisible():
                self.scroll_bottom_button.hide()
    
    def updateAfterSettingsChange(self):
        """Update UI elements after settings have changed"""
        # Update the conversation title with new assistant name
        self.title_label.setText(f"{GUI_main.RefreshAssistantName()} Conversation")
        
        # Signal to parent to update other UI elements if needed
        if self.parent() and hasattr(self.parent(), 'updateUIAfterSettingsChange'):
            self.parent().updateUIAfterSettingsChange()
    
    # Load the icon
    def load_icon(self, path):
        pixmap = QPixmap(path)
        new_pixmap = pixmap.scaled(25, 25, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.mic_button.setIcon(QIcon(new_pixmap))
        self.mic_button.setIconSize(QSize(25, 25))

    # Toggle the icon
    def toggle_icon(self):
        self.toggled = not self.toggled
        if self.toggled:
            # Load the mic on icon with size 42X42
            self.mic_button.setIcon(QIcon(GUI_main.GraphicsDirectoryPath('Mic_on.png')))
            self.mic_button.setIconSize(QSize(42, 42))
            GUI_main.MicButtonInitialed()
            self.status_area.setText("Listening...")
            self.status_area.setVisible(True)
            GUI_main.SetAssistantStatus("Status: Listening...")
        else:
            # Load the mic off icon with size 42X42
            self.mic_button.setIcon(QIcon(GUI_main.GraphicsDirectoryPath('Mic_off.png')))
            self.mic_button.setIconSize(QSize(42, 42))
            GUI_main.MicButtonClosed()
            self.status_area.setText("Microphone off")
            self.status_area.setVisible(True)
            GUI_main.SetAssistantStatus("Status: Microphone off")
        
        # Hide status after 2 seconds
        QTimer.singleShot(2000, lambda: self.status_area.setVisible(False))
    
    def toggleSettingsPanel(self):
        if self.settings_panel.isVisible():
            self.hideSettingsPanel()
        else:
            self.showSettingsPanel()
    
    def showSettingsPanel(self):
        # Ensure the panel is a child of this widget
        if self.settings_panel.parent() != self:
            self.settings_panel.setParent(self)
            
        # Position settings panel on the right side
        panel_width = self.settings_panel.width()
        self.settings_panel.setGeometry(self.width() - panel_width, 0, panel_width, self.height())
        self.settings_panel.show()
        self.settings_panel.raise_()  # Bring to front
        
        # Animation to slide in
        self.animation = QPropertyAnimation(self.settings_panel, b"geometry")
        self.animation.setDuration(300)
        self.animation.setStartValue(QRect(self.width(), 0, panel_width, self.height()))
        self.animation.setEndValue(QRect(self.width() - panel_width, 0, panel_width, self.height()))
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        self.animation.start()
    
    def hideSettingsPanel(self):
        if not self.settings_panel.isVisible():
            return
            
        # Animation to slide out
        panel_width = self.settings_panel.width()
        self.animation = QPropertyAnimation(self.settings_panel, b"geometry")
        self.animation.setDuration(300)
        self.animation.setStartValue(QRect(self.width() - panel_width, 0, panel_width, self.height()))
        self.animation.setEndValue(QRect(self.width(), 0, panel_width, self.height()))
        self.animation.setEasingCurve(QEasingCurve.OutCubic)
        
        # Hide panel after animation
        self.animation.finished.connect(self.settings_panel.hide)
        self.animation.start()
    
    def loadMessage(self):
        try:
            with open(GUI_main.TempDirectoryPath('Responses.data'), "r", encoding="utf-8") as file:
                content = file.read()
                
                # Only process if content is not empty
                if content and content.strip():
                    # Check if the content has changed
                    if content != self.last_content:
                        # Use LoadMessages from GUI_main.py to get new messages
                        new_messages = GUI_main.LoadMessages()
                        
                        # Add only messages that were not already rendered.
                        for sender, msg in new_messages[self.message_count:]:
                            if msg and msg.strip():  # Only add non-empty messages
                                self.addMessageBubble(msg, sender, False)
                        
                        # Store current conversation state
                        self.last_content = content
                        self.message_count = len(new_messages)
                        
                        # Scroll to bottom after loading new messages
                        QTimer.singleShot(50, self.scrollToBottom)
                    
        except FileNotFoundError:
            pass
        except Exception as e:
            print(f"Error loading messages in FullConversationScreen: {e}")
    
    def scrollToBottom(self):
        """Scroll to the bottom of the chat area with a slight delay for smooth animation"""
        try:
            vsb = self.chat_scroll_area.verticalScrollBar()
            # Use animation for smoother scrolling
            self.scroll_animation = QPropertyAnimation(vsb, b"value")
            self.scroll_animation.setDuration(200)  # 200ms animation
            self.scroll_animation.setStartValue(vsb.value())
            self.scroll_animation.setEndValue(vsb.maximum())
            self.scroll_animation.setEasingCurve(QEasingCurve.OutCubic)
            self.scroll_animation.start()
        except Exception as e:
            # Fallback to direct scrolling if animation fails
            print(f"Scroll animation error: {e}")
            vsb = self.chat_scroll_area.verticalScrollBar()
            vsb.setValue(vsb.maximum())
    
    def resizeEvent(self, event):
        # Keep settings panel aligned to right edge when window is resized
        if self.settings_panel.isVisible():
            panel_width = self.settings_panel.width()
            self.settings_panel.setGeometry(self.width() - panel_width, 0, panel_width, self.height())
        
        # We no longer need to resize message bubbles as they have fixed widths
        
        # Reposition scroll bottom button to center bottom with 20px margin
        self.scroll_bottom_button.move(
            (self.chat_scroll_area.width() - self.scroll_bottom_button.width()) // 2,
            self.chat_scroll_area.height() - self.scroll_bottom_button.height() - 20
        )
        
        super().resizeEvent(event)

    def initialLoadMessages(self):
        """Load all messages the first time the chat appears"""
        try:
            # Use LoadMessages from GUI_main.py
            messages = GUI_main.LoadMessages()
            
            if messages:
                # Clear any existing content
                self.clearChatContent()
                
                # Add all messages
                for sender, msg in messages:
                    if msg and msg.strip():  # Only add non-empty messages
                        self.addMessageBubble(msg, sender, False)
                
                # Store conversation state
                # We need to read the file content to maintain backward compatibility
                with open(GUI_main.TempDirectoryPath('Responses.data'), "r", encoding="utf-8") as file:
                    self.last_content = file.read()
                    
                self.message_count = len(messages)
                
                # Scroll to bottom after initial load
                QTimer.singleShot(100, lambda: self.chat_scroll_area.verticalScrollBar().setValue(
                    self.chat_scroll_area.verticalScrollBar().maximum()))
                    
        except Exception as e:
            print(f"Error loading initial messages in FullConversationScreen: {e}")

    def clearChatContent(self):
        # Remove all widgets except the stretch at the end
        while self.chat_content_layout.count() > 1:
            item = self.chat_content_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            
    def updateStatus(self):
        try:
            status = GUI_main.GetAssistantStatus()
            if status and status.startswith("Status:"):
                status_text = status.replace("Status:", "").strip()
                if status_text == "Thinking...":
                    self.status_area.setText(status_text)
                    self.status_area.setVisible(True)
                elif status_text == "Available...":
                    self.status_area.setVisible(False)
                else:
                    self.status_area.setText(status_text)
                    self.status_area.setVisible(True)
        except:
            pass
    def addMessageBubble(self, message, sender, auto_scroll=True):
        # Create a message bubble widget
        bubble = QWidget()
        bubble_layout = QVBoxLayout(bubble)
        bubble_layout.setContentsMargins(0, 0, 0, 0)
        
        # Get names from .env
        username = dotenv_values(".env").get("Username", "User")
        assistantname = GUI_main.RefreshAssistantName()
        
        if sender == "Assistant":
            # Assistant message styling for full conversation view
            message_label = QLabel()
            message_label.setTextFormat(Qt.RichText)
            message_label.setWordWrap(True)
            message_label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            message_label.setCursor(Qt.IBeamCursor)
            
            # Convert newlines to HTML breaks and add style for text wrapping
            html_message = escape(message).replace('\n', '<br>')
            html_with_style = f"""<div style='white-space: pre-wrap; word-wrap: break-word; width: 770px;'><span style='color: #00FFFF; font-weight: bold;'>{assistantname}</span><br>{html_message}</div>"""
            message_label.setText(html_with_style)
            
            # Style with CSS for full conversation view
            message_label.setStyleSheet("""
                QLabel {
                    background-color: #0b57d0;
                    color: white;
                    border-radius: 20px;
                    padding: 12px 16px;
                    font-size: 18px;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    line-height: 1.4;
                }
            """)
            
            # Fixed width for assistant messages in full conversation view
            message_label.setFixedWidth(810)
            
            bubble_layout.addWidget(message_label, 0, Qt.AlignLeft)
            
            # Minimum height is 100px and maximum height is 150px.
            message_label.setMinimumHeight(100)
            # Keep startup fast by avoiding expensive rich-text size calculations.
            message_label.setMaximumHeight(420)
            
        else:
            # User message styling for full conversation view
            message_label = QLabel()
            message_label.setTextFormat(Qt.RichText)
            message_label.setWordWrap(True)
            message_label.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
            message_label.setCursor(Qt.IBeamCursor)
            
            # Convert newlines to HTML breaks and add style for text wrapping
            html_message = escape(message).replace('\n', '<br>')
            html_with_style = f"""<div style='white-space: pre-wrap; word-wrap: break-word; min-width: 170px; max-width: 370px;'><span style='color: #00FFFF; font-weight: bold;'>{username}</span><br>{html_message}</div>"""
            message_label.setText(html_with_style)
            
            # Style with CSS for full conversation view
            message_label.setStyleSheet("""
                QLabel {
                    background-color: #303030;
                    color: white;
                    border-radius: 20px;
                    padding: 12px 16px;
                    font-size: 18px;
                    font-family: 'Segoe UI', Arial, sans-serif;
                    line-height: 1.4;
                }
            """)
            
            # Fixed width for user messages in full conversation view.
            message_label.setFixedWidth(610)
            # User message alignment to right.
            bubble_layout.addWidget(message_label, 0, Qt.AlignRight)
            # Minimum height is 100px and maximum height is 150px.
            message_label.setMinimumHeight(100)
            # Keep startup fast by avoiding expensive rich-text size calculations.
            message_label.setMaximumHeight(360)
            
        # Add bubble to chat content, before the stretch
        self.chat_content_layout.insertWidget(self.chat_content_layout.count() - 1, bubble)
        
        # Scroll to bottom only if auto_scroll is True
        if auto_scroll:
            QTimer.singleShot(50, self.scrollToBottom)

    def sendMessage(self):
        """Send the input text to the main query handler and display the response"""
        query = self.input_field.text().strip()
        if query:
            # Clear the input field
            self.input_field.clear()
            # Display the user's message in the chat
            self.addMessageBubble(query, "User")
            # Send the query to the main query handler
            from Main_1 import optimized_decision
            response = asyncio.run(optimized_decision(query))
            # Display the assistant's response in the chat
            self.addMessageBubble(response, "Assistant")

# CustomTopBar class
class CustomTopBar(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.initUI()

    def initUI(self): 
        self.setFixedHeight(50)
        layout = QHBoxLayout(self)
        
        # App icon at left corner
        app_icon_label = QLabel()
        icon_path = GUI_main.AppIcon()
        pixmap = QPixmap(icon_path)
        app_icon_label.setPixmap(pixmap.scaled(28, 28, Qt.KeepAspectRatio))
        
        # Get assistant name from env
        env_vars = dotenv_values(".env")
        Assistantname = env_vars.get("Assistantname", "Assistant")
        
        title_label = QLabel(f" {str(Assistantname).capitalize()} AI ")
        title_label.setStyleSheet("color: black; font-size: 18px; background-color:white")
        
        # Window control buttons
        minimize_button = QPushButton()
        minimize_icon = QIcon(GUI_main.GraphicsDirectoryPath('Minimize2.png'))
        minimize_button.setIcon(minimize_icon)
        minimize_button.setStyleSheet("""
            QPushButton {
                background-color: white;
            }
            QPushButton:hover {
                background-color: gray;
            }
        """)        
        minimize_button.clicked.connect(self.minimizeWindow)
        
        self.maximize_button = QPushButton()
        self.maximize_icon = QIcon(GUI_main.GraphicsDirectoryPath('Maximize.png'))
        self.restore_icon = QIcon(GUI_main.GraphicsDirectoryPath('Minimize.png'))
        self.maximize_button.setIcon(self.maximize_icon)
        self.maximize_button.setFlat(True)
        self.maximize_button.setStyleSheet("""
            QPushButton {
                background-color: white;
            }
            QPushButton:hover {
                background-color: gray;
            }
        """)        
        self.maximize_button.clicked.connect(self.maximizeWindow)
        
        close_button = QPushButton()
        close_icon = QIcon(GUI_main.GraphicsDirectoryPath('Close.png'))
        close_button.setIcon(close_icon)
        close_button.setStyleSheet("""
            QPushButton {
                background-color: white;
            }
            QPushButton:hover {
                background-color: gray;
            }
        """)        
        close_button.clicked.connect(self.closeWindow)
        
        line_frame = QFrame()
        line_frame.setFixedHeight(1)
        line_frame.setFrameShape(QFrame.HLine)
        line_frame.setFrameShadow(QFrame.Sunken)
        line_frame.setStyleSheet("border-color: black;")
        
        # Add widgets to layout
        layout.addWidget(app_icon_label)
        layout.addWidget(title_label)
        layout.addStretch(1)
        layout.addWidget(minimize_button)
        layout.addWidget(self.maximize_button)
        layout.addWidget(close_button)
        
        self.draggable = True
        self.offset = None

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.white)
        super().paintEvent(event)

    def minimizeWindow(self):
        self.parent().showMinimized()

    def maximizeWindow(self):
        if self.parent().isMaximized():
            self.parent().showNormal()
            self.maximize_button.setIcon(self.maximize_icon)
        else:
            self.parent().showMaximized()
            self.maximize_button.setIcon(self.restore_icon)

    def closeWindow(self):
        self.parent().close()

    def mousePressEvent(self, event):
        if self.draggable:
            self.offset = event.pos()

    def mouseMoveEvent(self, event):
        if self.draggable and self.offset:
            new_pos = event.globalPos() - self.offset
            self.parent().move(new_pos)

# Updated MainWindow class
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Null AI")
        self.setWindowIcon(QIcon(GUI_main.AppIcon()))  # Use AppIcon from GUI_main.py
        self.setWindowFlags(Qt.FramelessWindowHint)  # Make window borderless
        self.initUI()  # Call initUI to set up the interface
        
    def initUI(self):
        # Window properties
        self.setWindowTitle(f"{GUI_main.RefreshAssistantName()} AI Assistant")
        self.setStyleSheet("background-color: #000814;")
        
        # Create custom title bar
        custom_topbar = CustomTopBar(self)
        self.setMenuWidget(custom_topbar)
        
        # Create stacked widget for multiple screens
        self.stacked_widget = QStackedWidget()
        
        # Create main screen widget
        self.main_screen = QWidget()
        main_layout = QHBoxLayout(self.main_screen)
        
        # Left column - system metrics
        left_column = QVBoxLayout()
        left_column.setContentsMargins(10, 10, 10, 10)
        
        # Add clock at top
        clock = DigitalClock()
        left_column.addWidget(clock)
        
        # Add CPU chart
        cpu_chart = CPUChart()
        left_column.addWidget(cpu_chart)
        
        # Add GPU chart
        gpu_chart = GPUChart()
        left_column.addWidget(gpu_chart)
        
        # Add network monitor
        network = NetworkMonitor()
        left_column.addWidget(network)
        
        # Center - animated GIF
        center_column = QVBoxLayout()
        center_column.setAlignment(Qt.AlignCenter)
        # GIF label
        gif_label = QLabel()
        gif_label.setAlignment(Qt.AlignCenter)
        movie = QMovie(GUI_main.GraphicsDirectoryPath('Jarvis.gif'))
        
        # Function to resize GIF based on window size
        def resizeGif():
            window_size = min(self.width(), self.height())
            new_size = max(min(window_size, 800), 100) # Clamp between 100 and 800
            movie.setScaledSize(QSize(new_size, new_size))
            
        # Initial size
        resizeGif()
        gif_label.setMovie(movie)
        movie.start()
        
        # Connect resize event
        self.resizeEvent = lambda e: resizeGif()
        
        center_column.addWidget(gif_label, alignment=Qt.AlignCenter)
        center_column.addStretch()
        
        # Right column - RAM and chat
        right_column = QVBoxLayout()
        right_column.setContentsMargins(10, 10, 10, 10)
        
        # Add RAM pie chart
        ram_chart = RAMPieChart()
        right_column.addWidget(ram_chart)
        
        # Add chat section
        self.chat = ChatSection()
        self.chat.conversationClicked.connect(self.showConversationScreen)
        right_column.addWidget(self.chat, 1)  
        
        # Add columns to main layout
        main_layout.addLayout(left_column, 1)
        main_layout.addLayout(center_column, 1)
        main_layout.addLayout(right_column, 1)
        
        # Create full conversation screen
        self.conversation_screen = FullConversationScreen()
        self.conversation_screen.backSignal.connect(self.showMainScreen)
        
        # Add screens to stacked widget
        self.stacked_widget.addWidget(self.main_screen)
        self.stacked_widget.addWidget(self.conversation_screen)
        
        # Set central widget
        self.setCentralWidget(self.stacked_widget)
        
        # Set window size
        self.resize(1640, 1000)
        self.setMinimumSize(420, 200)
    
    def showConversationScreen(self):
        self.stacked_widget.setCurrentWidget(self.conversation_screen)
    
    def showMainScreen(self):
        self.stacked_widget.setCurrentWidget(self.main_screen)
    
    def updateUIAfterSettingsChange(self):
        """Update UI elements after settings have been changed"""
        # Update window title
        self.setWindowTitle(f"{GUI_main.RefreshAssistantName()} AI Assistant")
        
        # Refresh any other UI elements that display the assistant name
        if hasattr(self, 'chat') and self.chat:
            # Force reload messages to show updated assistant name
            self.chat.last_message = None  # Reset last message to force reload
        
    def closeEvent(self, event):
        # Clean up when window is closed
        pass

# Main function
def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
