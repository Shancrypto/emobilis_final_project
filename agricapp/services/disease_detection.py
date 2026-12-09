


"""
AI crop-disease detection.

This is intentionally a placeholder classifier so the API contract works
end-to-end today. Swap `classify_leaf_image` for a real model (e.g. a
Keras/PyTorch CNN, or a scikit-learn pipeline over hand-crafted features)
without touching the view or serializer — they only depend on this
function's return shape.

Suggested real implementation path (matches the brief's "AI & Data Science:
Python, Pandas, NumPy, Scikit-learn"):
  1. Train an image classifier (e.g. transfer-learning on MobileNet, or a
     scikit-learn SVM over colour-histogram/texture features) on a labelled
     leaf-disease dataset such as PlantVillage.
  2. Save the trained model artifact (e.g. `model.pkl` / `model.h5`) and
     load it once at process start, not per-request.
  3. Replace the body of `classify_leaf_image` with real inference.
"""

from dataclasses import dataclass
from typing import BinaryIO

LABEL_RECOMMENDATIONS = {
    "Leaf Blight": "Remove and destroy affected leaves; apply a copper-based fungicide and avoid overhead watering.",
    "Healthy": "No disease detected — keep monitoring weekly during humid weather.",
    "Powdery Mildew": "Improve airflow between plants and apply a sulfur-based fungicide at first sign of spread.",
}


@dataclass
class DiseasePrediction:
    label: str
    confidence: float
    recommendation: str


def classify_leaf_image(image_file: BinaryIO) -> DiseasePrediction:
    """Runs disease classification on an uploaded leaf photo.

    Currently a deterministic placeholder (always flags Leaf Blight at 92%)
    so the rest of the stack — upload endpoint, DiseaseReport model, and
    the frontend's "Upload Leaf Photo" button — can be built and tested
    before a real model is trained.
    """
    label = "Leaf Blight"
    confidence = 0.92
    return DiseasePrediction(
        label=label,
        confidence=confidence,
        recommendation=LABEL_RECOMMENDATIONS.get(label, "Consult an agronomist for a full diagnosis."),
    )
