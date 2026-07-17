import os
import re
import cv2
import json
import numpy as np
import pymysql
import easyocr

# Import the face scanner system from enroll.py
from enroll import BiometricEnrollmentSystem

# Try importing Tkinter for native file dialog fallback
try:
    import tkinter as tk
    from tkinter import filedialog
except ImportError:
    tk = None

# ====================================================
# GLOBAL INITIALIZATION (Optimization Requirement A)
# ====================================================
# Instantiating the reader globally so it loads only once during application startup
print("\n[OCR] Initializing EasyOCR global instance...")
reader = easyocr.Reader(['en'], gpu=False)
last_ocr_results = []

def select_image_file():
    """
    Asks the user to upload/select a scanned ID card image.
    Uses native Tkinter dialog if available, otherwise falls back to terminal path entry.
    """
    print("\n" + "="*50)
    print("=== STEP 2: UPLOAD SCANNED ID CARD ===")
    print("="*50)
    
    if tk is not None:
        try:
            print("[GUI] Opening native file explorer to select ID card...")
            root = tk.Tk()
            root.withdraw()
            root.update()
            root.lift()
            root.attributes("-topmost", True)
            
            file_path = filedialog.askopenfilename(
                title="Select Scanned ID Card Image",
                filetypes=[
                    ("Image Files", "*.jpg *.jpeg *.png *.bmp *.webp"),
                    ("All Files", "*.*")
                ]
            )
            root.destroy()
            if file_path:
                print(f"[GUI] Selected: {file_path}")
                return file_path
        except Exception as e:
            print(f"[Warning] Native file browser failed: {e}")
            print("Falling back to manual path entry.")

    print("\nPlease drag and drop the ID card image into the terminal or type its absolute path:")
    while True:
        path = input("> ").strip().strip("\"'")
        if os.path.exists(path):
            return path
        print(f"[Error] File not found at '{path}'. Please check the path and try again.")

def extract_text_from_id(image_path):
    """
    Extracts raw text from the ID card using the pre-initialized global EasyOCR instance.
    """
    global last_ocr_results
    print("\n[OCR] Reading text from ID card image using global instance...")
    results = reader.readtext(image_path)
    last_ocr_results = results
    extracted_text = " ".join([result[1] for result in results])
    return extracted_text

def _ocr_rows_from_results(ocr_results):
    """
    Converts EasyOCR word/line boxes into top-to-bottom rows for name extraction.
    """
    items = []
    for result in ocr_results or []:
        if len(result) < 2:
            continue
        box, text = result[0], str(result[1]).strip()
        if not text:
            continue
        xs = [point[0] for point in box]
        ys = [point[1] for point in box]
        items.append({
            "text": text,
            "x1": min(xs),
            "x2": max(xs),
            "y1": min(ys),
            "y2": max(ys),
            "cx": (min(xs) + max(xs)) / 2,
            "cy": (min(ys) + max(ys)) / 2,
            "height": max(ys) - min(ys)
        })

    if not items:
        return []

    avg_height = max(12, sum(item["height"] for item in items) / len(items))
    rows = []
    for item in sorted(items, key=lambda value: (value["cy"], value["x1"])):
        matched_row = None
        for row in rows:
            if abs(row["cy"] - item["cy"]) <= avg_height * 0.55:
                matched_row = row
                break
        if matched_row is None:
            matched_row = {"items": [], "cy": item["cy"]}
            rows.append(matched_row)
        matched_row["items"].append(item)
        matched_row["cy"] = sum(row_item["cy"] for row_item in matched_row["items"]) / len(matched_row["items"])

    normalized_rows = []
    for row in rows:
        row_items = sorted(row["items"], key=lambda value: value["x1"])
        normalized_rows.append({
            "text": " ".join(item["text"] for item in row_items),
            "items": row_items,
            "x1": min(item["x1"] for item in row_items),
            "x2": max(item["x2"] for item in row_items),
            "y1": min(item["y1"] for item in row_items),
            "y2": max(item["y2"] for item in row_items),
            "cy": sum(item["cy"] for item in row_items) / len(row_items)
        })
    return normalized_rows

def _clean_name_candidate(text):
    garbage_words = {
        "UIDAI", "INDIA", "GOVERNMENT", "GOVT", "AADHAAR", "DOB", "DATE", "BIRTH",
        "YEAR", "YOB", "MALE", "FEMALE", "FATHER", "MOTHER", "HUSBAND", "WIFE",
        "GUARDIAN", "FATHERS", "MOTHERS", "HUSBANDS", "NAME", "NAMES", "ADDRESS",
        "DL", "NO", "NUMBER", "PAN", "EPIC", "EPPIC", "EPICC", "EPCI", "CARD",
        "PHOTO", "IDENTITY", "ELECTION", "COMMISSION", "PASSPORT", "REPUBLIC",
        "SURNAME", "GIVEN", "NATIONALITY", "SEX", "PLACE", "ISSUE", "EXPIRY",
        "VALID", "VALIDITY", "SIGNATURE", "HOLDER", "TYPE", "COUNTRY"
    }
    cleaned_words = []
    for raw_word in str(text).split():
        if any(char.isdigit() for char in raw_word):
            continue
        word = re.sub(r'[^A-Za-z]', '', raw_word).upper()
        word = re.sub(r'^(R)?(EPIC|EPPIC|EPICC)|((R)?EPIC|EPPIC|EPICC|PIC)$', '', word)
        if not word or word in garbage_words:
            continue
        if len(word) >= 4 and len(set(word)) <= 2:
            continue
        if re.fullmatch(r'(.)\1{2,}', word):
            continue
        cleaned_words.append(word)

    return " ".join(cleaned_words).strip()

def _row_has_any(row, patterns):
    text = row["text"].upper()
    return any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns)

def _find_row_index(rows, patterns):
    for index, row in enumerate(rows):
        if _row_has_any(row, patterns):
            return index
    return None

def _find_name_label_index(rows, allow_embedded=False):
    guardian_pattern = r'\b(FATHER|MOTHER|HUSBAND|WIFE|GUARDIAN)\b'
    for index, row in enumerate(rows):
        if _row_has_any(row, [guardian_pattern]):
            continue
        if allow_embedded and _row_has_any(row, [r'\bNAME\b']):
            return index
        if _row_has_any(row, [r'^\s*NAME\s*[:：]?\s*$']):
            return index
    return None

def _extract_name_from_label_row(row):
    match = re.search(r'\bNAME\b\s*[:：]?\s*(.*)$', row["text"], re.IGNORECASE)
    if not match:
        return ""
    candidate = re.split(
        r'\b(FATHER|MOTHER|HUSBAND|WIFE|GUARDIAN|DOB|DATE|BIRTH|ADDRESS)\b',
        match.group(1),
        flags=re.IGNORECASE
    )[0]
    return _clean_name_candidate(candidate)

def _best_name_from_rows(rows):
    candidates = []
    for row in rows:
        if _row_has_any(row, [
            r'\b(NAME|DOB|DATE|BIRTH|FATHER|MOTHER|HUSBAND|ADDRESS|GENDER|SEX)\b',
            r'\b(UIDAI|INDIA|GOVERNMENT|EPIC|CARD|PHOTO|IDENTITY|ELECTION|COMMISSION)\b',
            r'[0-9]'
        ]):
            continue
        cleaned = _clean_name_candidate(row["text"])
        if cleaned:
            candidates.append((row, cleaned))

    if not candidates:
        return ""
    return max(candidates, key=lambda item: (len(item[1].split()), len(item[1])))[1]

def _extract_name_below_label(rows, label_patterns, stop_patterns):
    label_index = _find_row_index(rows, label_patterns)
    if label_index is None:
        return ""

    label_row = rows[label_index]
    same_row_name = _extract_name_from_label_row(label_row)
    if same_row_name:
        return same_row_name

    candidate_rows = []
    for row in rows[label_index + 1:]:
        if row["cy"] - label_row["cy"] > 180:
            break
        if _row_has_any(row, stop_patterns):
            break
        if row["x2"] < label_row["x1"] - 40:
            continue
        candidate_rows.append(row)

    return _best_name_from_rows(candidate_rows[:3])

def _extract_name_near_name_label(rows, allow_embedded=False):
    label_index = _find_name_label_index(rows, allow_embedded=allow_embedded)
    if label_index is None:
        return ""
    return _extract_name_below_label(rows[label_index:], [r'\bNAME\b'], [
        r'\b(FATHER|MOTHER|HUSBAND|WIFE|GUARDIAN|DOB|DATE|BIRTH|ADDRESS|SIGNATURE)\b'
    ])

def _extract_name_above_marker(rows, marker_patterns):
    marker_index = _find_row_index(rows, marker_patterns)
    if marker_index is None:
        return ""

    marker_row = rows[marker_index]
    candidate_rows = [
        row for row in rows[max(0, marker_index - 4):marker_index]
        if marker_row["cy"] - row["cy"] <= 140
    ]
    valid = []
    for row in candidate_rows:
        cleaned = _clean_name_candidate(row["text"])
        if cleaned and not _row_has_any(row, [r'\b(UIDAI|INDIA|GOVERNMENT|AADHAAR|CARD)\b', r'[0-9]']):
            valid.append((row["cy"], cleaned))

    if not valid:
        return ""
    return sorted(valid, key=lambda item: item[0])[-1][1]

def _extract_passport_name(rows):
    non_mrz_rows = [row for row in rows if "<" not in row["text"]]
    surname = _extract_name_below_label(non_mrz_rows, [r'\bSURNAME\b'], [
        r'\b(GIVEN|NAME|NATIONALITY|SEX|DATE|BIRTH|PLACE|PASSPORT)\b'
    ])
    given_name = _extract_name_below_label(non_mrz_rows, [r'\bGIVEN\s*NAMES?\b', r'\bGIVEN\b'], [
        r'\b(NATIONALITY|SEX|DATE|BIRTH|PLACE|PASSPORT)\b'
    ])
    combined = _clean_name_candidate(f"{given_name} {surname}".strip())
    if combined:
        return combined
    return _best_name_from_rows(non_mrz_rows[:8])

def _extract_name_from_ocr_layout(document_type):
    rows = _ocr_rows_from_results(last_ocr_results)
    if not rows:
        return ""

    if document_type == "PAN":
        return _extract_name_near_name_label(rows, allow_embedded=True)

    if document_type == "VOTER ID":
        return _extract_name_near_name_label(rows, allow_embedded=True)

    if document_type == "AADHAAR":
        return _extract_name_above_marker(rows, [
            r'\b(DOB|DATE\s*OF\s*BIRTH|YEAR\s*OF\s*BIRTH|YOB|BIRTH)\b'
        ])

    if document_type == "DRIVING LICENCE":
        name = _extract_name_below_label(rows, [r'\bNAME\b'], [
            r'\b(DATE|DOB|BIRTH|BLOOD|ADDRESS|VALID|ISSUE)\b'
        ])
        if name:
            return name
        return _extract_name_above_marker(rows, [r'\b(DOB|DATE\s*OF\s*BIRTH|BIRTH)\b'])

    if document_type == "PASSPORT":
        return _extract_passport_name(rows)

    return ""

def get_issuing_authority(document_type):
    authority_map = {
        "AADHAAR": "UIDAI (Unique Identification Authority of India)",
        "PAN": "Income Tax Department, Government of India",
        "DRIVING LICENCE": "Motor Vehicles Department (MVD)",
        "VOTER ID": "Election Commission of India (ECI)",
        "PASSPORT": "Passport Seva / Ministry of External Affairs",
        "RATION CARD": "State Civil Supplies Department"
    }
    return authority_map.get((document_type or "").upper(), "Unknown Authority")

def normalize_dob(dob_str):
    """
    Normalizes typical Indian ID card DOB strings (DD/MM/YYYY, DD-MM-YYYY, DD.MM.YYYY)
    smoothly to standard MySQL YYYY-MM-DD format.
    """
    if not dob_str:
        return None
    dob_str = dob_str.strip()
    
    # Split using forward slashes, hyphens, or dots
    parts = re.split(r'[./-]', dob_str)
    if len(parts) == 3:
        p1, p2, p3 = [p.strip() for p in parts]
        if len(p3) == 4 and len(p1) <= 2 and len(p2) <= 2:
            # Matches DD/MM/YYYY standard template
            return f"{p3}-{p2.zfill(2)}-{p1.zfill(2)}"
        elif len(p1) == 4 and len(p2) <= 2 and len(p3) <= 2:
            # Matches structured YYYY-MM-DD template
            return f"{p1}-{p2.zfill(2)}-{p3.zfill(2)}"
    return None

def extract_details(raw_text):
    """
    Applies strict look-ahead regex logic and multilingual mappings to extract 
    highly precise demographic data from Indian national ID systems.
    """
    details = {
        "document_type": None,
        "name": None,
        "dob": None,
        "gender": None,
        "document_number": None,
        "issuing_authority": None,
        "address": None
    }

    # 1. Driving Licence Parsing (Fixed Indentation & Cleaned O/0 OCR confusion)
    dl_match = re.search(
        r'DL\s*(?:No|NO)?\s*[:.]?\s*([A-Z0-9\s]{10,25})',
        raw_text,
        re.IGNORECASE
    )
    
    if dl_match:
        extracted_dl = dl_match.group(1)
        # Handle trailing fields that leak into the capture group
        extracted_dl = re.split(
            r'Issue|Validity|Name|Date',
            extracted_dl,
            flags=re.IGNORECASE
        )[0]
        # Drop spaces and non-alphanumeric noise to join characters seamlessly
        clean_dl = re.sub(r'[^A-Z0-9]', '', extracted_dl.upper())
        details["document_type"] = "DRIVING LICENCE"
        details["document_number"] = clean_dl

    # 2. PAN Card Parsing
    if not details["document_type"]:
        pan_match = re.search(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b', raw_text)
        if pan_match:
            details["document_type"] = "PAN"
            details["document_number"] = pan_match.group()

    # 3. Aadhaar Card Parsing (Structure Check Only)
    if not details["document_type"]:
        aadhaar_match = re.search(r'\b\d{4}\s\d{4}\s\d{4}\b', raw_text)
        if aadhaar_match:
            details["document_type"] = "AADHAAR"
            details["document_number"] = aadhaar_match.group()

    # 4. Passport Parsing
    if not details["document_type"]:
        passport_match = re.search(r'\b[A-PR-WYa-pr-wy][0-9]{7}\b', raw_text)
        if passport_match:
            details["document_type"] = "PASSPORT"
            details["document_number"] = passport_match.group()

    # 5. Voter ID Parsing
    if not details["document_type"]:
        voter_match = re.search(r'\b[A-Z]{3}[0-9]{7}\b', raw_text)
        if voter_match:
            details["document_type"] = "VOTER ID"
            details["document_number"] = voter_match.group()

    details["issuing_authority"] = get_issuing_authority(details["document_type"])

    # 6. Name Extraction (EasyOCR bounding-box layout strategy)
    name_labels = ["Name", "नाम", "പേര്", "പെயர்", "പേരു", "ಹೆಸರು", "নাম", "నాਮ", "نام"]
    garbage_words = {
        "UIDAI", "INDIA", "GOVERNMENT", "AADHAAR", "DOB", "MALE", "FEMALE", 
        "GOVT", "FATHER", "MOTHER", "FATHERS", "MOTHERS", "DT", "EPIC", 
        "EPPIC", "EPICC", "EPCI", "CARD", "PHOTO", "IDENTITY", "ELECTION", "COMMISSION"
    }
    
    extracted_name = _extract_name_from_ocr_layout(details["document_type"])

    # --- DOCUMENT-SPECIFIC EXTRACTION RULES ---
    if not extracted_name and not last_ocr_results and details["document_type"] == "PAN":
        # Extract text following 'Name' up until father's details or date of birth details
        pan_name_match = re.search(r'\bName\b\s*[:：]?\s*(.*)', raw_text, re.IGNORECASE)
        if pan_name_match:
            raw_segment = pan_name_match.group(1)
            # Stop immediately before any father or DOB indicators
            extracted_name = re.split(r'\b(Father|Father\'s|Fathers|Date\s*Of\s*Birth|DOB)\b', raw_segment, flags=re.IGNORECASE)[0].strip()

    elif not extracted_name and not last_ocr_results and details["document_type"] == "VOTER ID":
        # Extract text following 'NAME' up until family relationships are declared
        voter_name_match = re.search(r'\bNAME\b\s*[:：]?\s*(.*)', raw_text, re.IGNORECASE)
        if voter_name_match:
            raw_segment = voter_name_match.group(1)
            # Stop immediately before any parental/marital guardian indicators
            extracted_name = re.split(r'\b(MOTHER\'S\s*NAME|FATHER\'S\s*NAME|HUSBAND\'S\s*NAME)\b', raw_segment, flags=re.IGNORECASE)[0].strip()

    # --- FALLBACK TO GENERIC EXTRACTION ---
    if not extracted_name and not last_ocr_results:
        for label in name_labels:
            pattern = (
                rf'{label}\s*[:：]?\s*(.*?)\s*'
                r'(Date\s*Of\s*Birth|DOB|Birth|Gender|Blood\s*Group|Father|Mother|Address|$)'
            )
            match = re.search(pattern, raw_text, re.IGNORECASE)
            if match:
                extracted_name = match.group(1).strip()
                break

    # --- STRUCTURAL POST-EXTRACTION CLEANUP ---
    if extracted_name:
        final_words = []
        # Split extracted_name into words
        words = extracted_name.split()
        
        for word in words:
            # Remove all non-alphabetic characters
            word = re.sub(r'[^A-Za-z]', '', word)
            
            # Skip empty results
            if not word:
                continue
                
            # Remove OCR suffix artifacts
            word = re.sub(
                r'(EPIC|EPPIC|EPICC|PIC)$',
                '',
                word,
                flags=re.IGNORECASE
            )
            
            # Skip empty results after suffix reduction
            if not word:
                continue
                
            # Convert to uppercase
            word_upper = word.upper()
            
            # Remove words present in garbage_words
            if word_upper in garbage_words:
                continue
                
            # Remove extreme repeated-character noise
            if re.fullmatch(r'(.)\1{3,}', word_upper):
                continue
                
            final_words.append(word_upper)
            
        # Keep legitimate single-letter initials such as A, P, and K.
            
        # Build and store the cleaned string
        cleaned_name = " ".join(final_words).strip()
        if cleaned_name:
            details["name"] = cleaned_name

    # Aadhaar Fallback Name Extraction
    if details["document_type"] == "AADHAAR" and not details["name"] and not last_ocr_results:

        aadhaar_name_match = re.search(
            r'^(.*?)\s*(?:Date\s*Of\s*Birth|DOB|Birth)',
            raw_text,
            re.IGNORECASE
        )

        if aadhaar_name_match:

            raw_name_part = aadhaar_name_match.group(1).strip()

            print("\n=== AADHAAR NAME DEBUG ===")
            print("RAW NAME PART:", raw_name_part)

            words = re.findall(r'[A-Za-z]+', raw_name_part)

            garbage_blacklist = {
                "HTTT", "UIDAI", "GOVT", "GOVERNMENT", "INDIA", 
                "AADHAAR", "DOB", "MALE", "FEMALE", "YEAR", 
                "YEARS", "ADDRESS", "MOBILE", "NO"
            }

            filtered_words = []

            for word in words:
                word_upper = word.upper()

                # Remove blacklisted OCR garbage
                if word_upper in garbage_blacklist:
                    continue

                # Remove repeated-letter OCR noise (HTTT, IIII, XXXX, etc.)
                if len(set(word_upper)) <= 2 and len(word_upper) >= 4:
                    continue

                # Remove single-character junk except initials
                if len(word_upper) == 1:
                    if word_upper in ["A", "B", "C", "D", "E", "I"]:
                        filtered_words.append(word_upper)
                    continue

                filtered_words.append(word_upper)

            clean_fallback_name = " ".join(filtered_words).strip()

            print("FINAL CLEANED NAME:", clean_fallback_name)

            if clean_fallback_name:
                details["name"] = clean_fallback_name

    # 7. Date of Birth Extraction (Handles dots, hyphens, and slashes)
    dob_patterns = [
        r'Date\s*Of\s*Birth[:\s]*([0-9]{2}[./-][0-9]{2}[./-][0-9]{4})',
        r'DOB[:\s]*([0-9]{2}[./-][0-9]{2}[./-][0-9]{4})',
        r'Birth[:\s]*([0-9]{2}[./-][0-9]{2}[./-][0-9]{4})'
    ]
    for pattern in dob_patterns:
        dob_match = re.search(pattern, raw_text, re.IGNORECASE)
        if dob_match:
            details["dob"] = normalize_dob(dob_match.group(1))
            break

    # 8. Address Extraction 
    address_match = re.search(r'Present\s*Address[:\s]*(.*?)(?=(?:Permanent|Date|$))', raw_text, re.IGNORECASE)
    if address_match:
        details["address"] = address_match.group(1).strip()

    # 9. Multilingual Gender Translation Matrix
    gender_patterns = {
        "MALE": ["MALE", "Male", "पुरुष", "പുരുഷൻ", "ஆண்", "పురుషుడు", "పురుషు", "పురుష", "পুরুষ", "પુરುષ", "مرد"],
        "FEMALE": ["FEMALE", "Female", "महिला", "സ്ത്രീ", "പെண்", "స్త్రీ", "മହିಳೆ", "মহিলা", "સ્ત્રી", "عورت"]
    }
    for gender, words in gender_patterns.items():
        for word in words:
            if re.search(rf'\b{re.escape(word)}\b', raw_text, re.IGNORECASE):
                details["gender"] = gender
                break
        if details["gender"] is not None:
            break

    # 10. Debug Output Generation
    print("\nDEBUG OCR DETAILS:")
    print(details)

    return details

def save_registration_to_db(ratios, ocr_details):
    """
    Executes a transaction to insert synchronized records across the tables:
    person, facial_features, and identity_information.
    """
    db_host = os.environ.get("DB_HOST", "localhost")
    db_user = os.environ.get("DB_USER", "root")
    db_password = os.environ.get("DB_PASSWORD", "")
    db_name = os.environ.get("DB_NAME", "DBTest2")

    print(f"\n[Database] Connecting to '{db_name}' on '{db_host}'...")

    conn = None

    try:
        conn = pymysql.connect(
            host=db_host,
            user=db_user,
            password=db_password,
            database=db_name,
            autocommit=False
        )

        with conn.cursor() as cursor:

            # ---------------------------------------------------
            # 1. Create a new person record
            # ---------------------------------------------------
            cursor.execute(
                "INSERT INTO person (user_code) VALUES ('PENDING')"
            )

            person_id = cursor.lastrowid

            # Generate USER_001, USER_002, ...
            user_code = f"USER_{person_id:03d}"

            cursor.execute(
                "UPDATE person SET user_code = %s WHERE person_id = %s",
                (user_code, person_id)
            )

            # ---------------------------------------------------
            # 2. Store facial features
            # ---------------------------------------------------
            sql_face = """
                INSERT INTO facial_features (
                    person_id,
                    eye_ratio,
                    nose_ratio,
                    mouth_ratio,
                    jaw_ratio,
                    face_ratio
                )
                VALUES (%s, %s, %s, %s, %s, %s)
            """

            cursor.execute(
                sql_face,
                (
                    person_id,
                    ratios[0],
                    ratios[1],
                    ratios[2],
                    ratios[3],
                    ratios[4]
                )
            )

            # ---------------------------------------------------
            # 3. Store identity information
            # ---------------------------------------------------
            sql_ident = """
                INSERT INTO identity_information (
                    person_id,
                    document_type,
                    document_number,
                    issuing_authority,
                    full_name,
                    dob,
                    gender,
                    address
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """

            cursor.execute(
                sql_ident,
                (
                    person_id,
                    ocr_details.get("document_type"),
                    ocr_details.get("document_number"),
                    ocr_details.get("issuing_authority"),
                    ocr_details.get("name"),
                    ocr_details.get("dob"),
                    ocr_details.get("gender"),
                    ocr_details.get("address")
                )
            )

            # ---------------------------------------------------
            # 4. Commit transaction
            # ---------------------------------------------------
            conn.commit()

            print("\n" + "=" * 50)
            print("[Database] TRANSACTION COMMITTED SUCCESSFULLY!")
            print(f"[Database] Registered Person ID : {person_id}")
            print(f"[Database] Generated User Code : {user_code}")
            print("=" * 50)

            return person_id, user_code

    except Exception as e:

        print(f"\n[Database Error] Transaction failed: {e}")

        if conn:
            print("[Database] Rolling back transaction.")
            conn.rollback()

        return None

    finally:

        if conn:
            conn.close()

def main():
    print("="*50)
    print("=== INTEGRATED BIOMETRIC & IDENTITY REGISTRATION ===")
    print("="*50)
    
    # ----------------------------------------------------
    # STEP 1: Scan Face Angles via Webcam
    # ----------------------------------------------------
    print("\n=== STEP 1: WEBCAM FACIAL SCAN ===")
    system = BiometricEnrollmentSystem(temp_dir="temp_images")
    captured = system.capture_images()
    if not captured:
        print("[Abort] Biometric face capture failed or aborted.")
        return

    print("\nProcessing captured facial images...")
    angles = ["front", "left", "right"]
    angle_ratios = {}
    
    try:
        for angle in angles:
            frames_list = system.captured_angle_frames[angle]
            ratios_for_frames = []
            
            for idx, frame in enumerate(frames_list):
                try:
                    aligned_img = system.align_and_crop_face_frame(frame)
                    ratios = system.calculate_ratios_from_image(aligned_img)
                    ratios_for_frames.append(ratios)
                    
                    if len(ratios_for_frames) == 1:
                        aligned_path = os.path.join(system.temp_dir, f"aligned_{angle}.jpg")
                        cv2.imwrite(aligned_path, aligned_img)
                        print(f"[Process] Primary aligned '{angle}' face saved: {aligned_path}")
                except Exception as frame_err:
                    print(f"[Warning] Frame {idx+1} for '{angle}' angle failed: {frame_err}")

            if not ratios_for_frames:
                raise ValueError(f"All captured frames for '{angle}' angle failed processing.")

            averaged_angle_ratios = np.mean(ratios_for_frames, axis=0)
            angle_ratios[angle] = averaged_angle_ratios
            print(f"[Features] Extracted average ratios for '{angle}' using {len(ratios_for_frames)}/5 frames.")

        master_ratios = np.mean(list(angle_ratios.values()), axis=0).tolist()
        print(f"[Success] Master biometric ratios computed: {master_ratios}")
        
    except Exception as e:
        print(f"\n[Error during Face Processing]: {e}")
        print("[Abort] Registration aborted.")
        return

    # ----------------------------------------------------
    # STEP 2: Select & Upload Scanned ID Card
    # ----------------------------------------------------
    image_path = select_image_file()
    if not image_path:
        print("[Abort] No ID card selected. Registration aborted.")
        return

    # ----------------------------------------------------
    # STEP 3: Perform OCR Text Extraction and Details Parsing
    # ----------------------------------------------------
    try:
        raw_text = extract_text_from_id(image_path)
        print("\n=== RAW OCR TEXT EXTRACTED ===")
        print(raw_text)
        print("==============================")
        
        details = extract_details(raw_text)
        print("\n=== EXTRACTED DETAILS ===")
        print(json.dumps(details, indent=4, ensure_ascii=False))
        print("=========================")
        
        if not details.get("document_number") and not details.get("name"):
            print("[Warning] Could not extract document number or name from ID card. Please ensure the card image is clear.")
            confirm = input("Do you still want to proceed with registration? (y/n): ").strip().lower()
            if confirm != 'y':
                print("[Abort] Registration aborted by user.")
                return
                
    except Exception as e:
        print(f"\n[OCR Error] Failed to extract text/details: {e}")
        print("[Abort] Registration aborted.")
        return

    # ----------------------------------------------------
    # STEP 4: Write Synchronized Database Entries
    # ----------------------------------------------------
    db_result = save_registration_to_db(master_ratios, details)
    if db_result:
        person_id, user_code = db_result
        print(f"\n[Success] Registration fully completed for user code: {user_code}!")
        
        # Save local JSON copy of enrollment details
        registration_summary = {
            "person_id": person_id,
            "user_code": user_code,
            "biometric_ratios": master_ratios,
            "identity_information": details
        }
        summary_path = "biometric_data/registration_summary.json"
        with open(summary_path, "w") as f:
            json.dump(registration_summary, f, indent=4)
        print(f"[Info] Copy of registration data saved to '{summary_path}'")
    else:
        print("\n[Error] Database write failed. Registration aborted.")

if __name__ == "__main__":
    main()
