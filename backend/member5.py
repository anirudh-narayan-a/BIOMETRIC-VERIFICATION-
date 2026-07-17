import numpy as np
from scipy.spatial.distance import euclidean
from sklearn.metrics.pairwise import cosine_similarity
import json
import logging
import gradio as gr
import mysql.connector
from member3 import get_verification_ratios

# Configure logging for production debugging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# --- CONFIGURATION ---
DB_CONFIG = {
    'host': 'localhost',
    'user': 'root',
    'password': '',  # Adjust password value to match your local XAMPP setup
    'database': 'DBTest2',
}

VERIFICATION_THRESHOLD = 0.70
EUCLIDEAN_WEIGHT = 0.70
COSINE_WEIGHT = 0.30
FEATURES = ['eye_ratio', 'nose_ratio', 'mouth_ratio', 'jaw_ratio', 'face_ratio']


# --- FEATURE VECTOR CONVERSION ---
def ratios_to_vector(ratios_data: dict, features: list) -> np.ndarray or None:
    """Converts a dictionary of facial ratios into a NumPy feature vector."""
    try:
        vector = np.array([float(ratios_data.get(feature, 0.0)) for feature in features])
        if np.isnan(vector).any():
            logging.error("NaN values detected in feature vector conversion.")
            return None
        return vector
    except Exception as e:
        logging.error(f"Error converting ratios to vector: {e}")
        return None


# --- SIMILARITY MATHEMATICS ---
def calculate_euclidean_distance(vector1: np.ndarray, vector2: np.ndarray) -> float:
    """Calculates the Euclidean distance between two feature vectors."""
    return float(euclidean(vector1, vector2))

def normalize_euclidean_distance(distance: float) -> float:
    """Normalizes Euclidean distance to a similarity score between 0 and 1."""
    return 1.0 / (1.0 + distance)

def calculate_cosine_similarity(vector1: np.ndarray, vector2: np.ndarray) -> float:
    """Calculates the Cosine Similarity between two feature vectors."""
    vector1_reshaped = vector1.reshape(1, -1)
    vector2_reshaped = vector2.reshape(1, -1)
    return float(cosine_similarity(vector1_reshaped, vector2_reshaped)[0][0])

def calculate_final_score(euclidean_sim: float, cosine_sim: float, euclidean_weight: float, cosine_weight: float) -> float:
    """Calculates the final weighted verification score."""
    return (euclidean_weight * euclidean_sim) + (cosine_weight * cosine_sim)


# --- LIVE DATABASE OPERATIONS ---
def get_db_connection(db_config: dict):
    """Establishes and returns a database connection."""
    try:
        connection = mysql.connector.connect(**db_config)
        return connection
    except mysql.connector.Error as e:
        logging.error(f"Database connection failure: {e}")
        return None

def fetch_all_facial_features(db_config: dict, features: list) -> list or None:
    """Retrieves all registered facial features from the live facial_features table."""
    connection = get_db_connection(db_config)
    if connection is None:
        return None

    try:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute("SHOW COLUMNS FROM facial_features")
            feature_columns = {row["Field"] for row in cursor.fetchall()}
            person_column = "person_id" if "person_id" in feature_columns else "feature_id"
            sql = f"""
                SELECT
                    ff.feature_id,
                    ff.{person_column} AS person_id,
                    p.user_code,
                    {', '.join(f'ff.{feature}' for feature in features)}
                FROM facial_features ff
                LEFT JOIN person p ON p.person_id = ff.{person_column}
            """
            cursor.execute(sql)
            results = cursor.fetchall()
            return results
    except mysql.connector.Error as e:
        logging.error(f"Error fetching facial features: {e}")
        return None
    finally:
        connection.close()

def get_identity_details(db_config: dict, person_id: int) -> dict or None:
    """Fetches full demographic records matching a verified person relationship."""
    connection = get_db_connection(db_config)
    if connection is None:
        return None

    try:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute("SHOW COLUMNS FROM identity_information")
            identity_columns = {row["Field"] for row in cursor.fetchall()}
            lookup_column = "person_id" if "person_id" in identity_columns else "identity_id"
            query = """
                SELECT identity_id, full_name, document_type, issuing_authority, document_number, dob, gender, address 
                FROM identity_information 
                WHERE {lookup_column} = %s
            """.format(lookup_column=lookup_column)
            cursor.execute(query, (person_id,))
            result = cursor.fetchone()
            
            if result:
                for key, val in result.items():
                    if val is not None and not isinstance(val, (int, float, str)):
                        result[key] = str(val)
            return result
    except mysql.connector.Error as e:
        logging.error(f"Error fetching identity details for person_id {person_id}: {e}")
        return None
    finally:
        connection.close()


# --- MATCHING COMPUTATION ENGINE ---
def calculate_match_score(registered_vector: np.ndarray, verification_vector: np.ndarray, euclidean_weight: float, cosine_weight: float) -> dict:
    """Computes all required similarity metrics for a candidate match pair."""
    try:
        euclidean_dist = calculate_euclidean_distance(registered_vector, verification_vector)
        euclidean_sim = normalize_euclidean_distance(euclidean_dist)
        cosine_sim = calculate_cosine_similarity(registered_vector, verification_vector)
        final_score = calculate_final_score(euclidean_sim, cosine_sim, euclidean_weight, cosine_weight)

        return {
            "_euclidean_distance_raw": euclidean_dist,
            "_cosine_similarity_raw": cosine_sim,
            "euclidean_distance": round(euclidean_dist, 6),
            "euclidean_similarity": round(euclidean_sim, 6),
            "cosine_similarity": round(cosine_sim, 6),
            "final_score": round(final_score, 6)
        }
    except Exception as e:
        logging.error(f"Error calculating match score: {e}")
        return {}


def log_candidate_ranking(candidates: list):
    """Prints every scored candidate in descending final-score order."""
    print("================ Candidate Ranking ================")
    if not candidates:
        print("No valid candidates were scored.")
        return

    for rank, candidate in enumerate(candidates, start=1):
        print(f"Rank {rank}")
        print(f"Person ID: {candidate.get('person_id')}")
        print(f"User Code: {candidate.get('user_code')}")
        print(f"Euclidean Distance: {candidate.get('euclidean_distance')}")
        print(f"Euclidean Similarity: {candidate.get('euclidean_similarity')}")
        print(f"Cosine Similarity: {candidate.get('cosine_similarity')}")
        print(f"Final Score: {candidate.get('final_score')}")
        print()


def log_best_match(best_candidate: dict, verification_status: str):
    """Prints the selected highest-scoring candidate."""
    print("================ BEST MATCH ================")
    print(f"Person ID: {best_candidate.get('person_id')}")
    print(f"User Code: {best_candidate.get('user_code')}")
    print(f"Euclidean Distance: {best_candidate.get('euclidean_distance')}")
    print(f"Euclidean Similarity: {best_candidate.get('euclidean_similarity')}")
    print(f"Cosine Similarity: {best_candidate.get('cosine_similarity')}")
    print(f"Final Score: {best_candidate.get('final_score')}")
    print(f"Verification Status : {verification_status}")


# --- CENTRAL VERIFICATION WORKFLOW ---
def verify_person(verification_data: dict, db_config: dict, features: list, euclidean_weight: float, cosine_weight: float, threshold: float = 0.85) -> dict:
    """Executes full face ratio verification by querying and matching against all database records."""
    
    if not verification_data or "error" in verification_data:
        err_msg = verification_data.get("error", "").lower() if verification_data else ""
        if "no face detected" in err_msg or "face not detected" in err_msg:
            return {"verification_status": "FACE NOT DETECTED"}
        return {
            "verification_status": "ERROR",
            "message": verification_data.get("error", "Unknown upstream error received.") if verification_data else "Empty feature response received."
        }

    if not verification_data.get("face_detected", True):
        return {"verification_status": "FACE NOT DETECTED"}

    verification_vector = ratios_to_vector(verification_data, features)
    if verification_vector is None:
        return {
            "verification_status": "ERROR",
            "message": "Invalid or incomplete input features provided."
        }

    registered_features = fetch_all_facial_features(db_config, features)
    if registered_features is None:
        return {
            "verification_status": "ERROR",
            "message": "Database connection error or configuration failure."
        }
    if len(registered_features) == 0:
        return {"verification_status": "NO REGISTERED DATA"}

    candidates = []

    for record in registered_features:
        feature_id = record.get("feature_id")
        person_id = record.get("person_id") or feature_id
        registered_vector = ratios_to_vector(record, features)

        if registered_vector is None:
            continue

        scores = calculate_match_score(registered_vector, verification_vector, euclidean_weight, cosine_weight)
        
        if not scores:
            continue

        user_code = record.get("user_code")
        if not user_code and person_id:
            user_code = f"USER_{int(person_id):03d}"

        candidates.append({
            "feature_id": feature_id,
            "person_id": person_id,
            "user_code": user_code,
            **scores
        })

    sorted_candidates = sorted(
        candidates,
        key=lambda candidate: candidate["final_score"],
        reverse=True
    )
    log_candidate_ranking(sorted_candidates)

    if not sorted_candidates:
        return {"verification_status": "NOT VERIFIED"}

    best_candidate = sorted_candidates[0]
    best_match_id = best_candidate.get("feature_id")
    best_person_id = best_candidate.get("person_id")
    verification_status = "VERIFIED"
    log_best_match(best_candidate, verification_status)

    identity_details = get_identity_details(db_config, best_person_id)
    
    return {
        "matched_feature_id": best_match_id,
        "matched_person_id": best_person_id,
        "identity_details": identity_details,
        "euclidean_distance": best_candidate.get("euclidean_distance"),
        "euclidean_similarity": best_candidate.get("euclidean_similarity"),
        "cosine_similarity": best_candidate.get("cosine_similarity"),
        "final_score": best_candidate.get("final_score"),
        "verification_status": verification_status
    }


# --- INTEGRATED GRADIO RUNTIME PIPELINE ---
def process_verification_pipeline(image_path):
    """
    Accepts a filepath directly from the Gradio Image component, invokes Member 3's 
    extraction method, and routes the generated arrays into Member 5's scoring systems.
    """
    if not image_path:
        return json.dumps({"verification_status": "ERROR", "message": "No file uploaded to workflow workspace."}, indent=4)
    
    try:
        logging.info(f"Received image artifact from pipeline. Invoking Member 3 feature extraction on: {image_path}")
        
        # Step 1: Call Member 3 function to generate ratios from file paths.
        extraction_result = get_verification_ratios(image_path)
        
        print("===== MEMBER 3 OUTPUT =====")
        print(extraction_result)
        
        if isinstance(extraction_result, tuple):
            extracted_ratios = extraction_result[0]
        else:
            extracted_ratios = extraction_result

        logging.info(f"Extracted Ratios from Image: {extracted_ratios}")

        if isinstance(extracted_ratios, dict) and "error" not in extracted_ratios:
            extracted_ratios["face_detected"] = True

        # Step 2: Run verification scoring workflow cleanly
        pipeline_output = verify_person(
            verification_data=extracted_ratios,
            db_config=DB_CONFIG,
            features=FEATURES,
            euclidean_weight=EUCLIDEAN_WEIGHT,
            cosine_weight=COSINE_WEIGHT,
            threshold=VERIFICATION_THRESHOLD
        )
        
        print("===== MEMBER 5 OUTPUT =====")
        print(pipeline_output)
        
        return json.dumps(pipeline_output, indent=4)

    except Exception as e:
        logging.error(f"Unexpected critical error encountered inside application execution thread: {e}")
        return json.dumps({"verification_status": "ERROR", "message": f"Runtime Fault: {str(e)}"}, indent=4)


# --- GRADIO INTERFACE SETUP ---
with gr.Blocks(title="Biometric Identity Verification Workspace") as demo:
    gr.Markdown("# 🛡️ Biometric Identity Verification Module")
    gr.Markdown("### Integrated Feature Verification Pipeline (Member 3 Face Extraction + Member 5 Scoring)")
    gr.Markdown("""
Upload the ID Card that needs verification.

The system will:

1. Detect and crop the face from the ID card
2. Extract facial ratios using MediaPipe
3. Compare against registered facial features
4. Return VERIFIED or NOT VERIFIED
""")
    
    with gr.Row():
        with gr.Column(scale=1):
            input_image = gr.Image(type="filepath", label="Upload ID Card Image")
            verify_btn = gr.Button("Execute Identity Verification Check", variant="primary")
        
        with gr.Column(scale=1):
            output_json = gr.Textbox(
                label="System Processing Verification Response (JSON Format)", 
                lines=15,
                interactive=False
            )
            
    verify_btn.click(
        fn=process_verification_pipeline,
        inputs=input_image,
        outputs=output_json
    )

if __name__ == "__main__":
    logging.info("Launching Integrated Gradio UI Server environment on port 7860...")
    demo.launch(server_name="127.0.0.1", server_port=7860, share=False)
