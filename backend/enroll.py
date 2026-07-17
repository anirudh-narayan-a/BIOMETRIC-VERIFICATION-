import os
import mediapipe as mp
import cv2
import numpy as np
import json

class BiometricEnrollmentSystem:
    """
    A multi-angle facial biometric enrollment system using proportional facial ratios.
    Captures front, left, and right facial angles from the camera,
    applies temporal multi-frame averaging to increase accuracy,
    aligns them, calculates 5 core proportional facial ratios,
    and saves the composite averaged ratios to a JSON file.
    """
    def __init__(self, temp_dir="temp_images", output_dir="biometric_data"):
        self.temp_dir = temp_dir
        self.output_dir = output_dir
        
        # Ensure temporary and output directories exist
        os.makedirs(self.temp_dir, exist_ok=True)
        os.makedirs(self.output_dir, exist_ok=True)
        
        # Initialize MediaPipe Face Detection
        self.mp_face_detection = mp.solutions.face_detection
        self.face_detection = self.mp_face_detection.FaceDetection(
            model_selection=0, 
            min_detection_confidence=0.6
        )
        
        # Initialize MediaPipe Face Mesh
        self.mp_face_mesh = mp.solutions.face_mesh
        self.face_mesh = self.mp_face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.6
        )
        
        # Dictionary to store list of raw frames for each angle
        self.captured_angle_frames = {"front": None, "left": None, "right": None}
        
        print(f"[Init] System initialized. Temp images will be stored in '{self.temp_dir}'.")

    def capture_images(self):
        """
        Opens the local webcam and runs a GUI loop to capture front, left, and right angles.
        Applies multi-frame collection on triggers for temporal smoothing.
        """
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("[Error] Could not open webcam. Ensure camera is connected and not in use.")
            return False

        # Set higher resolution for better landmark precision
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        
        status_msg = ""
        status_msg_timer = 0
        status_msg_color = (0, 255, 0)

        print("\n=== Webcam Live Capture (Temporal Proportions) ===")
        print("Important: Keep your expression NEUTRAL (mouth closed, eyes normally open, no smiling).")
        print("Point your face towards the camera and use the following keys:")
        print("  Press 'f' to capture FRONT face")
        print("  Press 'l' to capture LEFT face (profile tilted left)")
        print("  Press 'r' to capture RIGHT face (profile tilted right)")
        print("  Press 'q' to quit/finish once all 3 are OK")
        print("==================================================\n")

        while True:
            ret, frame = cap.read()
            if not ret:
                print("[Error] Failed to read frame from camera.")
                break

            # Mirror the frame for intuitive user interaction
            display_frame = cv2.flip(frame, 1)
            h, w, _ = display_frame.shape

            # Draw visual guidance overlay
            box_width, box_height = 360, 420
            start_x = (w - box_width) // 2
            start_y = (h - box_height) // 2
            end_x = start_x + box_width
            end_y = start_y + box_height
            
            # Subtle futuristic corner drawing
            corner_len = 30
            # Top-Left corner
            cv2.line(display_frame, (start_x, start_y), (start_x + corner_len, start_y), (0, 255, 255), 2)
            cv2.line(display_frame, (start_x, start_y), (start_x, start_y + corner_len), (0, 255, 255), 2)
            # Top-Right corner
            cv2.line(display_frame, (end_x, start_y), (end_x - corner_len, start_y), (0, 255, 255), 2)
            cv2.line(display_frame, (end_x, start_y), (end_x, start_y + corner_len), (0, 255, 255), 2)
            # Bottom-Left corner
            cv2.line(display_frame, (start_x, end_y), (start_x + corner_len, end_y), (0, 255, 255), 2)
            cv2.line(display_frame, (start_x, end_y), (start_x, end_y - corner_len), (0, 255, 255), 2)
            # Bottom-Right corner
            cv2.line(display_frame, (end_x, end_y), (end_x - corner_len, end_y), (0, 255, 255), 2)
            cv2.line(display_frame, (end_x, end_y), (end_x, end_y - corner_len), (0, 255, 255), 2)

            # Draw semi-transparent background box
            overlay = display_frame.copy()
            cv2.rectangle(overlay, (start_x, start_y), (end_x, end_y), (0, 255, 255), 1)
            cv2.addWeighted(overlay, 0.1, display_frame, 0.9, 0, display_frame)

            # Draw Capture Status HUD
            cv2.putText(display_frame, "BIOMETRIC ENROLLMENT (ACCURATE)", (20, 40), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(display_frame, "Maintain neutral expression (No Smile, closed mouth)", (20, 70), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1, cv2.LINE_AA)
            
            f_color = (0, 255, 0) if self.captured_angle_frames["front"] is not None else (0, 0, 255)
            l_color = (0, 255, 0) if self.captured_angle_frames["left"] is not None else (0, 0, 255)
            r_color = (0, 255, 0) if self.captured_angle_frames["right"] is not None else (0, 0, 255)

            cv2.putText(display_frame, f"Front ('f'): {'[OK]' if self.captured_angle_frames['front'] is not None else '[PENDING]'}", 
                        (20, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.6, f_color, 2, cv2.LINE_AA)
            cv2.putText(display_frame, f"Left  ('l'): {'[OK]' if self.captured_angle_frames['left'] is not None else '[PENDING]'}", 
                        (20, 140), cv2.FONT_HERSHEY_SIMPLEX, 0.6, l_color, 2, cv2.LINE_AA)
            cv2.putText(display_frame, f"Right ('r'): {'[OK]' if self.captured_angle_frames['right'] is not None else '[PENDING]'}", 
                        (20, 170), cv2.FONT_HERSHEY_SIMPLEX, 0.6, r_color, 2, cv2.LINE_AA)

            all_captured = all(v is not None for v in self.captured_angle_frames.values())
            if all_captured:
                cv2.putText(display_frame, "ALL CAPTURED! Press 'q' to process.", 
                            (start_x - 30, end_y + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2, cv2.LINE_AA)
            else:
                cv2.putText(display_frame, "Position face in box & capture angles", 
                            (start_x - 10, end_y + 40), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1, cv2.LINE_AA)

            if status_msg_timer > 0:
                cv2.putText(display_frame, status_msg, (20, h - 30), 
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, status_msg_color, 2, cv2.LINE_AA)
                status_msg_timer -= 1

            cv2.imshow("Biometric Enrollment Camera", display_frame)

            key = cv2.waitKey(1) & 0xFF

            if key in [ord('f'), ord('l'), ord('r')]:
                angle_name = "front" if key == ord('f') else ("left" if key == ord('l') else "right")
                
                # Capture 5 frames in quick succession for temporal noise reduction
                temp_frames = []
                temp_frames.append(frame.copy())
                for _ in range(4):
                    ret_temp, frame_temp = cap.read()
                    if ret_temp:
                        temp_frames.append(frame_temp.copy())
                    cv2.waitKey(25) # 25ms delay between frames

                # Verify face detection on the primary frame
                rgb_test = cv2.cvtColor(temp_frames[0], cv2.COLOR_BGR2RGB)
                detection_results = self.face_detection.process(rgb_test)

                if detection_results.detections:
                    self.captured_angle_frames[angle_name] = temp_frames
                    raw_path = os.path.join(self.temp_dir, f"raw_{angle_name}.jpg")
                    cv2.imwrite(raw_path, temp_frames[0])
                    
                    status_msg = f"Captured {angle_name.upper()} angle successfully (5 frames)!"
                    status_msg_color = (0, 255, 0)
                    status_msg_timer = 45 
                    print(f"[Capture] Saved 5 frames for raw_{angle_name}.jpg to {self.temp_dir}")
                else:
                    status_msg = "CAPTURE FAILED: No face detected. Try again!"
                    status_msg_color = (0, 0, 255)
                    status_msg_timer = 45
                    print(f"[Capture Error] Face detection failed on key press '{chr(key)}'. Not saving.")

            elif key == ord('q'):
                break

        cap.release()
        cv2.destroyAllWindows()

        all_captured = all(v is not None for v in self.captured_angle_frames.values())
        if not all_captured:
            missing = [k for k, v in self.captured_angle_frames.items() if v is None]
            print(f"[Warning] Capture aborted. Missing angles: {missing}")
            return False

        print("[Success] All three angles successfully captured.")
        return True

    def align_and_crop_face_frame(self, image):
        """
        Aligns, crops, and resizes a face from a raw image matrix directly.
        """
        h, w, _ = image.shape
        rgb_img = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

        mesh_results = self.face_mesh.process(rgb_img)
        if not mesh_results.multi_face_landmarks:
            raise ValueError("No face detected in frame during alignment.")

        landmarks = mesh_results.multi_face_landmarks[0].landmark

        left_eye_indices = [33, 133, 159, 145, 153, 154]
        right_eye_indices = [263, 362, 386, 374, 380, 381]

        left_pts = np.array([[landmarks[idx].x * w, landmarks[idx].y * h] for idx in left_eye_indices])
        right_pts = np.array([[landmarks[idx].x * w, landmarks[idx].y * h] for idx in right_eye_indices])

        left_eye_center = np.mean(left_pts, axis=0)
        right_eye_center = np.mean(right_pts, axis=0)

        if left_eye_center[0] < right_eye_center[0]:
            eye_left_screen = left_eye_center
            eye_right_screen = right_eye_center
        else:
            eye_left_screen = right_eye_center
            eye_right_screen = left_eye_center

        dx = eye_right_screen[0] - eye_left_screen[0]
        dy = eye_right_screen[1] - eye_left_screen[1]
        
        angle_rad = np.arctan2(dy, dx)
        angle_deg = np.degrees(angle_rad)

        eye_midpoint = (int((eye_left_screen[0] + eye_right_screen[0]) / 2),
                        int((eye_left_screen[1] + eye_right_screen[1]) / 2))

        rotation_angle = -angle_deg
        M = cv2.getRotationMatrix2D(eye_midpoint, rotation_angle, 1.0)
        rotated_image = cv2.warpAffine(image, M, (w, h), flags=cv2.INTER_CUBIC)

        rotated_rgb = cv2.cvtColor(rotated_image, cv2.COLOR_BGR2RGB)
        detection_results = self.face_detection.process(rotated_rgb)

        if not detection_results.detections:
            raise ValueError("No face detected in aligned frame during cropping.")

        detection = detection_results.detections[0]
        bbox = detection.location_data.relative_bounding_box
        
        xmin = int(bbox.xmin * w)
        ymin = int(bbox.ymin * h)
        box_w = int(bbox.width * w)
        box_h = int(bbox.height * h)

        margin_x = int(box_w * 0.22)
        margin_y = int(box_h * 0.22)

        crop_xmin = max(0, xmin - margin_x)
        crop_ymin = max(0, ymin - margin_y)
        crop_xmax = min(w, xmin + box_w + margin_x)
        crop_ymax = min(h, ymin + box_h + margin_y)

        cropped_face = rotated_image[crop_ymin:crop_ymax, crop_xmin:crop_xmax]
        aligned_face_224 = cv2.resize(cropped_face, (224, 224), interpolation=cv2.INTER_AREA)

        return aligned_face_224

    def calculate_ratios_from_image(self, img):
        """
        Calculates 5 proportional facial ratios (Eye, Nose, Mouth, Jaw, and Face ratios)
        from an aligned face image using MediaPipe Face Mesh.
        """
        h, w, _ = img.shape
        rgb_img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        
        results = self.face_mesh.process(rgb_img)
        if not results.multi_face_landmarks:
            raise ValueError("Face mesh detection failed on aligned image.")
            
        landmarks = results.multi_face_landmarks[0].landmark
        pts = np.array([[lm.x * w, lm.y * h] for lm in landmarks])

        def dist(idx1, idx2):
            return np.linalg.norm(pts[idx1] - pts[idx2])

        # 1. Eye Ratio: average eye height / average eye width
        left_eye_w = dist(33, 133)
        left_eye_h = dist(159, 145)
        right_eye_w = dist(263, 362)
        right_eye_h = dist(386, 374)
        
        eye_width = (left_eye_w + right_eye_w) / 2.0
        eye_height = (left_eye_h + right_eye_h) / 2.0
        eye_ratio = eye_height / eye_width if eye_width > 0 else 0

        # 2. Nose Ratio: nose width / nose length
        nose_width = dist(102, 331)
        nose_length = dist(168, 1)
        nose_ratio = nose_width / nose_length if nose_length > 0 else 0

        # 3. Mouth Ratio: mouth height / mouth width
        mouth_width = dist(61, 291)
        mouth_height = dist(0, 17)
        mouth_ratio = mouth_height / mouth_width if mouth_width > 0 else 0

        # 4. Jaw Ratio: jaw width / face width
        jaw_width = dist(172, 397)
        face_width = dist(234, 454)
        jaw_ratio = jaw_width / face_width if face_width > 0 else 0

        # 5. Face Ratio: face width / face height
        face_height = dist(10, 152)
        face_ratio = face_width / face_height if face_height > 0 else 0

        return [eye_ratio, nose_ratio, mouth_ratio, jaw_ratio, face_ratio]

    def run_enrollment(self):
        """
        Legacy wrapper for backward compatibility.
        """
        enroll(temp_dir=self.temp_dir, output_path=os.path.join(self.output_dir, "facial_ratios.json"))

def save_to_database(ratios):
    """
    Saves the calculated biometric ratios to the MySQL/MariaDB database.
    """
    db_host = os.environ.get("DB_HOST", "localhost")
    db_user = os.environ.get("DB_USER", "root")
    db_password = os.environ.get("DB_PASSWORD", "")
    db_name = os.environ.get("DB_NAME", "DBTest2")

    print(f"\n[Database] Connecting to '{db_name}' on '{db_host}'...")
    try:
        import pymysql
        conn = pymysql.connect(
            host=db_host,
            user=db_user,
            password=db_password,
            database=db_name,
            autocommit=True
        )
        with conn.cursor() as cursor:
            sql = """
                INSERT INTO facial_features (eye_ratio, nose_ratio, mouth_ratio, jaw_ratio, face_ratio)
                VALUES (%s, %s, %s, %s, %s)
            """
            cursor.execute(sql, tuple(ratios))
            feature_id = cursor.lastrowid
            print(f"[Database] Successfully saved facial features to database! Inserted row ID: {feature_id}")
        conn.close()
        return True
    except ImportError:
        print("[Database Warning] 'pymysql' is not installed. Database save skipped.")
        print("Please run: pip install pymysql")
        return False
    except Exception as e:
        print(f"[Database Error] Failed to save to database: {e}")
        return False

def enroll(temp_dir="temp_images", output_path="biometric_data/facial_ratios.json"):
    """
    Executes the full biometric enrollment pipeline as a standalone function.
    Calculates facial ratios using temporal multi-frame averaging and saves them to a JSON file.
    Does not require a user name.
    """
    system = BiometricEnrollmentSystem(temp_dir=temp_dir)
    captured = system.capture_images()
    if not captured:
        print("[Abort] Biometric enrollment aborted due to incomplete captures.")
        return None

    print("\nProcessing captured images (Aligning & Extracting Ratios)...")
    angles = ["front", "left", "right"]
    angle_ratios = {}
    
    try:
        for angle in angles:
            frames_list = system.captured_angle_frames[angle]
            ratios_for_frames = []
            
            # Process each of the 5 captured frames for this angle
            for idx, frame in enumerate(frames_list):
                try:
                    # Align and crop the frame
                    aligned_img = system.align_and_crop_face_frame(frame)
                    
                    # Compute the ratios for this frame
                    ratios = system.calculate_ratios_from_image(aligned_img)
                    ratios_for_frames.append(ratios)
                    
                    # Save the first successful frame to disk for visualization
                    if len(ratios_for_frames) == 1:
                        aligned_path = os.path.join(system.temp_dir, f"aligned_{angle}.jpg")
                        cv2.imwrite(aligned_path, aligned_img)
                        print(f"[Process] Aligned and cropped primary '{angle}' face saved to: {aligned_path}")
                except Exception as frame_err:
                    print(f"[Warning] Frame {idx+1} for '{angle}' angle failed: {frame_err}")

            if not ratios_for_frames:
                raise ValueError(f"All captured frames for '{angle}' angle failed processing.")

            # Average the successful ratios for this angle (temporal noise reduction)
            averaged_angle_ratios = np.mean(ratios_for_frames, axis=0)
            angle_ratios[angle] = averaged_angle_ratios
            print(f"[Features] Extracted robust average ratios for '{angle}' angle using {len(ratios_for_frames)}/{len(frames_list)} frames.")
            
    except Exception as e:
        print(f"\n[Error during Alignment/Ratio Calculation]: {e}")
        print("[Abort] Enrollment aborted.")
        return None

    print("\nCalculating master facial ratios...")
    # Average across the 3 angles (front, left, right)
    master_ratios = np.mean(list(angle_ratios.values()), axis=0)
    master_ratios_list = master_ratios.tolist()
    
    if output_path:
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            
        data = {
            "facial_ratios": master_ratios_list
        }
        
        try:
            with open(output_path, "w") as f:
                json.dump(data, f, indent=4)
            print(f"\n[Success] Biometric enrollment completed successfully!")
            print(f"[Success] Data written to '{output_path}'.")
            print(f"Ratios saved: {len(master_ratios_list)} proportions (Eye, Nose, Mouth, Jaw, Face)")
        except Exception as e:
            print(f"\n[Error saving JSON file]: {e}")
            print("[Abort] Enrollment aborted.")
            return None

    # Save to database
    save_to_database(master_ratios_list)

    return master_ratios_list

if __name__ == "__main__":
    enroll()
