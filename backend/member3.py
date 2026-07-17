import cv2
import mediapipe as mp
import numpy as np

mp_face_mesh = mp.solutions.face_mesh
mp_face_detection = mp.solutions.face_detection

def preprocess_image_for_detection(image):
    """
    Enhances small card photos by upscaling, equalizing illumination, 
    and sharpening to improve detection rates.
    """
    # 1. Upscale by 2x to make small ID photos recognizable
    upscaled = cv2.resize(image, (0, 0), fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
    
    # 2. Apply Histogram Equalization on the Y channel (Clahe) to handle tricky lighting
    ycrcb = cv2.cvtColor(upscaled, cv2.COLOR_BGR2YCrCb)
    y, cr, cb = cv2.split(ycrcb)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    y_eq = clahe.apply(y)
    equalized = cv2.merge((y_eq, cr, cb))
    enhanced = cv2.cvtColor(equalized, cv2.COLOR_YCrCb2BGR)
    
    # 3. Apply slight sharpening kernel
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    sharpened = cv2.filter2D(enhanced, -1, kernel)
    
    return sharpened

def extract_face_from_idcard(image_path):
    image = cv2.imread(image_path)
    if image is None:
        print(f"[Error] Image not found at path: {image_path}")
        return None

    h, w, _ = image.shape
    print(f"\n[Debug] Original ID Card Dimensions: Width={w}px, Height={h}px")

    # Preprocess image to uncover tiny or low-contrast facial regions
    processed_img = preprocess_image_for_detection(image)
    ph, pw, _ = processed_img.shape
    print(f"[Debug] Enhanced Image Dimensions: Width={pw}px, Height={ph}px")

    face_crop = None
    padding = 25

    # ----------------------------------------------------
    # STAGE 1: OpenCV Haar Cascade Detection
    # ----------------------------------------------------
    print("[Detection] Attempting Stage 1: OpenCV Haar Cascade...")
    gray = cv2.cvtColor(processed_img, cv2.COLOR_BGR2GRAY)
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    
    # Tuned parameters optimized for smaller, lower resolution profiles
    haar_faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(30, 30))

    if len(haar_faces) > 0:
        # Sort by largest area to get the prominent ID photo region
        haar_faces = sorted(haar_faces, key=lambda f: f[2] * f[3], reverse=True)
        hx, hy, hw, hh = haar_faces[0]
        print(f"[Debug] Haar Cascade Match found at coordinates: X={hx}, Y={hy}, W={hw}, H={hh}")
        
        # Save a copy with bounding boxes for diagnostic purposes
        debug_img = processed_img.copy()
        cv2.rectangle(debug_img, (hx, hy), (hx + hw, hy + hh), (0, 255, 0), 2)
        cv2.imwrite("debug_haar_detection.jpg", debug_img)

        # Apply spatial padding safely relative to boundaries
        x1 = max(0, hx - padding)
        y1 = max(0, hy - padding)
        x2 = min(pw, hx + hw + padding)
        y2 = min(ph, hy + hh + padding)
        
        face_crop = processed_img[y1:y2, x1:x2]
    else:
        print("[Detection] Haar Cascade missed. Transitioning to Stage 2 Fallback...")
        
        # ----------------------------------------------------
        # STAGE 2: MediaPipe Face Detection Fallback
        # ----------------------------------------------------
        rgb_processed = cv2.cvtColor(processed_img, cv2.COLOR_BGR2RGB)
        with mp_face_detection.FaceDetection(model_selection=1, min_detection_confidence=0.4) as detector:
            results = detector.process(rgb_processed)

            if results.detections:
                detection = results.detections[0]
                bbox = detection.location_data.relative_bounding_box
                
                mx = int(bbox.xmin * pw)
                my = int(bbox.ymin * ph)
                mbw = int(bbox.width * pw)
                mbh = int(bbox.height * ph)
                print(f"[Debug] MediaPipe Fallback Match at coordinates: X={mx}, Y={my}, W={mbw}, H={mbh}")
                
                debug_img = processed_img.copy()
                cv2.rectangle(debug_img, (mx, my), (mx + mbw, my + mbh), (255, 0, 0), 2)
                cv2.imwrite("debug_mediapipe_detection.jpg", debug_img)

                x1 = max(0, mx - padding)
                y1 = max(0, my - padding)
                x2 = min(pw, mx + mbw + padding)
                y2 = min(ph, my + mbh + padding)
                
                face_crop = processed_img[y1:y2, x1:x2]

    if face_crop is not None and face_crop.size > 0:
        cv2.imwrite("extracted_face.jpg", face_crop)
        print("[Success] Targeted face extracted and saved as 'extracted_face.jpg'")
        return face_crop
        
    print("[Error] Face structural components could not be localized by any algorithm pipeline stage.")
    return None

def get_verification_ratios(image_path):
    try:
        face_image = extract_face_from_idcard(image_path)
        if face_image is None:
            return {"error": "No face detected"}

        rgb = cv2.cvtColor(face_image, cv2.COLOR_BGR2RGB)
        h, w, _ = face_image.shape

        with mp_face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            refine_landmarks=True
        ) as face_mesh:

            results = face_mesh.process(rgb)

            if not results.multi_face_landmarks:
                print("[Warning] Face detected but high-definition landmarks could not be generated.")
                return {"error": "No face detected"}

            lm = results.multi_face_landmarks[0].landmark

            def P(i):
                return np.array([
                    lm[i].x * w,
                    lm[i].y * h
                ])

            def dist(i, j):
                return np.linalg.norm(P(i) - P(j))

            # Eye Ratio Calculation
            left_eye_w = dist(33, 133)
            left_eye_h = dist(159, 145)

            right_eye_w = dist(263, 362)
            right_eye_h = dist(386, 374)

            eye_width = (left_eye_w + right_eye_w) / 2.0
            eye_height = (left_eye_h + right_eye_h) / 2.0
            eye_ratio = eye_height / eye_width if eye_width > 0 else 0

            # Nose Ratio Calculation
            nose_width = dist(102, 331)
            nose_length = dist(168, 1)
            nose_ratio = nose_width / nose_length if nose_length > 0 else 0

            # Mouth Ratio Calculation
            mouth_width = dist(61, 291)
            mouth_height = dist(0, 17)
            mouth_ratio = mouth_height / mouth_width if mouth_width > 0 else 0

            # Jaw Ratio Calculation
            jaw_width = dist(172, 397)
            face_width = dist(234, 454)
            jaw_ratio = jaw_width / face_width if face_width > 0 else 0

            # Face Aspect Ratio Calculation
            face_height = dist(10, 152)
            face_ratio = face_width / face_height if face_height > 0 else 0

            return {
                "eye_ratio": round(float(eye_ratio), 6),
                "nose_ratio": round(float(nose_ratio), 6),
                "mouth_ratio": round(float(mouth_ratio), 6),
                "jaw_ratio": round(float(jaw_ratio), 6),
                "face_ratio": round(float(face_ratio), 6)
            }
            
    except Exception as e:
        print(f"[Fatal Pipeline Error] Verification crash prevented: {e}")
        return {"error": "No face detected"}