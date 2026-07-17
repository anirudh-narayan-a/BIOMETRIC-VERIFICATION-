#!/usr/bin/env python3
from member3 import extract_verification_features
import json

# Test with the cropped face image
print("\nTesting facial feature extraction...")
output, img, data = extract_verification_features('cropped_face.jpg')

print('\nTest Result:')
print(f'Face Detected: {output["face_detected"]}')
print(f'\nRatios:')
print(f'  eye_ratio: {output["eye_ratio"]}')
print(f'  nose_ratio: {output["nose_ratio"]}')
print(f'  mouth_ratio: {output["mouth_ratio"]}')
print(f'  jaw_ratio: {output["jaw_ratio"]}')
print(f'  face_ratio: {output["face_ratio"]}')

print('\nJSON Output:')
print(json.dumps(output, indent=2))

# Check if ratios are non-zero
if all(v != 0.0 for k, v in output.items() if k != 'face_detected'):
    print("\n✓ SUCCESS: All ratios are non-zero!")
else:
    print("\n✗ FAILURE: Some ratios are still zero")
