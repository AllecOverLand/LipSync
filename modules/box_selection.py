import cv2
import numpy as np
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, 
    QSizePolicy, QMessageBox
)
from PyQt6.QtCore import Qt, pyqtSignal, QRect
from PyQt6.QtGui import QPixmap, QImage, QPainter, QPen, QColor, QMouseEvent

class BoxSelectionDialog(QDialog):
    """Dialog for selecting a face region box in a video frame."""
    selection_completed = pyqtSignal(list)  # Emits [y1, y2, x1, x2]
    
    def __init__(self, video_path, parent=None):
        """
        Initialize the box selection dialog.
        
        Args:
            video_path: Path to the video file
            parent: Parent widget
        """
        super().__init__(parent)
        self.video_path = video_path
        self.setWindowTitle("Select Face Region")
        self.resize(800, 600)
        
        # Capture first frame from video
        self.cap = cv2.VideoCapture(video_path)
        if not self.cap.isOpened():
            raise ValueError(f"Could not open video: {video_path}")
        
        ret, self.frame = self.cap.read()
        if not ret:
            self.cap.release()
            raise ValueError(f"Could not read video frame from: {video_path}")
        
        # Close the video capture
        self.cap.release()
        
        # Convert from BGR to RGB
        self.frame_rgb = cv2.cvtColor(self.frame, cv2.COLOR_BGR2RGB)
        
        # Box selection coordinates
        self.start_point = None
        self.end_point = None
        self.drawing = False
        self.box_selected = False
        
        # Initialize UI
        self.init_ui()
        
    def init_ui(self):
        """Initialize the user interface."""
        layout = QVBoxLayout(self)
        
        # Image display
        self.image_label = QLabel()
        self.image_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Convert frame to QPixmap
        self.update_display()
        
        # Mouse events for the label
        self.image_label.setMouseTracking(True)
        self.image_label.mousePressEvent = self.mouse_press
        self.image_label.mouseMoveEvent = self.mouse_move
        self.image_label.mouseReleaseEvent = self.mouse_release
        
        layout.addWidget(self.image_label)
        
        # Instructions
        instruction_label = QLabel("Click and drag to select the face region for lip syncing")
        layout.addWidget(instruction_label)
        
        # Buttons
        button_layout = QHBoxLayout()
        
        self.confirm_btn = QPushButton("Confirm Selection")
        self.confirm_btn.setEnabled(False)
        self.confirm_btn.clicked.connect(self.confirm_selection)
        
        self.reset_btn = QPushButton("Reset Selection")
        self.reset_btn.setEnabled(False)
        self.reset_btn.clicked.connect(self.reset_selection)
        
        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        
        button_layout.addWidget(self.confirm_btn)
        button_layout.addWidget(self.reset_btn)
        button_layout.addWidget(self.cancel_btn)
        
        layout.addLayout(button_layout)
        
    def update_display(self):
        """Update the display with current frame and selection box."""
        display_image = self.frame_rgb.copy()
        
        # Draw the selection box if it exists
        if self.start_point and (self.drawing or self.box_selected):
            if self.drawing:
                end_point = self.temp_end_point
            else:
                end_point = self.end_point
                
            # Draw rectangle on the image
            cv2.rectangle(
                display_image,
                (self.start_point[0], self.start_point[1]),
                (end_point[0], end_point[1]),
                (0, 255, 0),  # Green color
                2  # Line thickness
            )
        
        # Convert to QPixmap
        h, w, c = display_image.shape
        q_img = QImage(display_image.data, w, h, w * c, QImage.Format.Format_RGB888)
        pixmap = QPixmap.fromImage(q_img)
        
        # Scale to fit the label while maintaining aspect ratio
        scaled_pixmap = pixmap.scaled(
            self.image_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation
        )
        
        self.image_label.setPixmap(scaled_pixmap)
        
    def mouse_press(self, event: QMouseEvent):
        """Handle mouse press events for box selection."""
        if not self.box_selected:
            self.drawing = True
            # Map click position to original image coordinates
            img_pos = self.map_to_image_coords(event.position().x(), event.position().y())
            if img_pos:
                self.start_point = img_pos
                self.temp_end_point = img_pos  # Initialize end point
                self.update_display()
    
    def mouse_move(self, event: QMouseEvent):
        """Handle mouse move events during box selection."""
        if self.drawing:
            # Map move position to original image coordinates
            img_pos = self.map_to_image_coords(event.position().x(), event.position().y())
            if img_pos:
                self.temp_end_point = img_pos
                self.update_display()
    
    def mouse_release(self, event: QMouseEvent):
        """Handle mouse release events to complete box selection."""
        if self.drawing:
            self.drawing = False
            # Map release position to original image coordinates
            img_pos = self.map_to_image_coords(event.position().x(), event.position().y())
            if img_pos:
                self.end_point = img_pos
                self.box_selected = True
                self.confirm_btn.setEnabled(True)
                self.reset_btn.setEnabled(True)
                self.update_display()
    
    def map_to_image_coords(self, x, y):
        """Map UI coordinates to original image coordinates."""
        if not self.image_label.pixmap():
            return None
        
        # Get label and pixmap sizes
        label_size = self.image_label.size()
        pixmap_size = self.image_label.pixmap().size()
        
        # Calculate scaling and offset for centered image
        scale_x = pixmap_size.width() / self.frame_rgb.shape[1]
        scale_y = pixmap_size.height() / self.frame_rgb.shape[0]
        scale = min(scale_x, scale_y)
        
        # Calculate margins
        margin_x = max(0, (label_size.width() - pixmap_size.width()) / 2)
        margin_y = max(0, (label_size.height() - pixmap_size.height()) / 2)
        
        # Adjust for margin and scale
        img_x = int((x - margin_x) / scale)
        img_y = int((y - margin_y) / scale)
        
        # Bound check
        img_x = max(0, min(img_x, self.frame_rgb.shape[1] - 1))
        img_y = max(0, min(img_y, self.frame_rgb.shape[0] - 1))
        
        return (img_x, img_y)
    
    def reset_selection(self):
        """Reset the box selection."""
        self.start_point = None
        self.end_point = None
        self.box_selected = False
        self.confirm_btn.setEnabled(False)
        self.reset_btn.setEnabled(False)
        self.update_display()
    
    def confirm_selection(self):
        """Confirm the current box selection."""
        if self.start_point and self.end_point:
            x1, y1 = self.start_point
            x2, y2 = self.end_point
            
            # Ensure coordinates are properly ordered (top-left to bottom-right)
            x1, x2 = min(x1, x2), max(x1, x2)
            y1, y2 = min(y1, y2), max(y1, y2)
            
            # Calculate dimensions
            width = x2 - x1
            height = y2 - y1
            
            # Validate selection
            if width < 50 or height < 50:
                QMessageBox.warning(self, "Selection Too Small", 
                                  f"Selected region is too small ({width}x{height}). \n\n"
                                  "Please select a larger region that contains the entire face.")
                return
            
            if width > self.frame_rgb.shape[1] * 0.9 or height > self.frame_rgb.shape[0] * 0.9:
                QMessageBox.warning(self, "Selection Too Large", 
                                  f"Selected region is too large ({width}x{height}). \n\n"
                                  "Please select a smaller region that focuses on the face.")
                return
            
            # Display selection information
            print(f"Box selected: x1={x1}, y1={y1}, x2={x2}, y2={y2}, dimensions: {width}x{height}")
            
            # Debug preview the face extraction
            face_crop = self.frame_rgb[y1:y2, x1:x2].copy()
            if face_crop.size > 0:
                h, w = face_crop.shape[:2]
                aspect = w / h
                preview_size = 256
                
                # Show the extracted face in a message box for verification
                if w > h:
                    preview_w = preview_size
                    preview_h = int(preview_size / aspect)
                else:
                    preview_h = preview_size
                    preview_w = int(preview_size * aspect)
                
                # Create a QImage and QPixmap from the cropped face
                face_preview = cv2.resize(face_crop, (preview_w, preview_h))
                q_img = QImage(face_preview.data, preview_w, preview_h, preview_w * 3, QImage.Format.Format_RGB888)
                pixmap = QPixmap.fromImage(q_img)
                
                # Show the preview in a message box
                preview_label = QLabel()
                preview_label.setPixmap(pixmap)
                preview_dialog = QDialog(self)
                preview_dialog.setWindowTitle("Face Preview - Is this correct?")
                layout = QVBoxLayout(preview_dialog)
                layout.addWidget(QLabel(f"Face region: {width}x{height} pixels"))
                layout.addWidget(preview_label)
                
                button_layout = QHBoxLayout()
                ok_button = QPushButton("Yes, use this selection")
                cancel_button = QPushButton("No, let me try again")
                button_layout.addWidget(cancel_button)
                button_layout.addWidget(ok_button)
                layout.addLayout(button_layout)
                
                ok_button.clicked.connect(preview_dialog.accept)
                cancel_button.clicked.connect(preview_dialog.reject)
                
                if preview_dialog.exec() == QDialog.DialogCode.Accepted:
                    # Wav2Lip expects y1, y2, x1, x2 format
                    self.selection_completed.emit([y1, y2, x1, x2])
                    self.accept()
                else:
                    return
            else:
                QMessageBox.warning(self, "Invalid Selection", "The selected region resulted in an empty face crop.")
                return
            # Note: This line is unreachable due to the returns above
        else:
            QMessageBox.warning(self, "Warning", "No valid selection box.")
