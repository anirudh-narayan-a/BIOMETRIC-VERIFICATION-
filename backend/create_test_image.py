#!/usr/bin/env python3
import cv2
import numpy as np
from PIL import Image, ImageDraw

# Create a larger, more detailed face image for testing
img = Image.new('RGB', (600, 600), color='white')
draw = ImageDraw.Draw(img)

# Draw face outline (ellipse)
face_box = [(100, 50), (500, 550)]
draw.ellipse(face_box, outline='black', width=3)

# Draw left eye
left_eye_box = [(180, 180), (260, 240)]
draw.ellipse(left_eye_box, outline='black', width=2)
draw.ellipse([(200, 200), (240, 230)], fill='black')  # Pupil

# Draw right eye
right_eye_box = [(340, 180), (420, 240)]
draw.ellipse(right_eye_box, outline='black', width=2)
draw.ellipse([(360, 200), (400, 230)], fill='black')  # Pupil

# Draw nose
nose_points = [(300, 270), (280, 330), (300, 340), (320, 330)]
draw.polygon(nose_points, outline='black', width=2)

# Draw mouth
mouth_box = [(220, 380), (380, 420)]
draw.arc(mouth_box, 0, 180, fill='black', width=3)

# Add some shading lines for better face detection
draw.line([(300, 100), (300, 550)], fill='lightgray', width=2)  # Center line
draw.line([(100, 300), (500, 300)], fill='lightgray', width=2)  # Horizontal line

# Save the image
img.save('cropped_face.jpg')
print("Created better test image: cropped_face.jpg")
print("Image size: 600x600")
