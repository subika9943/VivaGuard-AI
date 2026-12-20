
import base64
import binascii
import logging
import os
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# MODEL PATHS
# ---------------------------------------------------------

VISION_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(VISION_DIR, "models")

YUNET_CANDIDATES = [
    os.path.join(MODEL_DIR, "face_detection_yunet_2023mar.onnx"),
    os.path.join(MODEL_DIR, "face_detection_yunet_2022mar.onnx"),
]

SFACE_CANDIDATES = [
    os.path.join(MODEL_DIR, "face_recognition_sface_2021dec.onnx"),
]

MIN_FACE_CONFIDENCE = 0.70
MIN_FACE_SIZE = 24

SFACE_MATCH_THRESHOLD = 0.363

REFERENCE_QUALITY_MIN = 20.0
SECONDARY_QUALITY_MIN = 12.0

REFERENCE_CACHE: Dict[Tuple[str, str], np.ndarray] = {}
REFERENCE_LOCK = threading.Lock()


# ---------------------------------------------------------
# RESULT DATA STRUCTURES
# ---------------------------------------------------------

@dataclass
class DetectionFinding:
    event_type: str
    description: str
    severity: str = "medium"
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FrameAnalysisResult:
    engine_used: str = "opencv_yunet"
    is_demo: bool = False
    faces_detected: int = 0
    brightness: float = 0.0
    sharpness: float = 0.0
    head_offset_x: Optional[float] = None
    head_offset_y: Optional[float] = None
    findings: List[DetectionFinding] = field(default_factory=list)
    diagnostics: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------
# VISION ENGINE
# ---------------------------------------------------------

class ProctoringVisionEngine:

    def __init__(self):
        self.lock = threading.Lock()

        self.yunet = None
        self.sface = None

        self.yunet_loaded = False
        self.sface_loaded = False

        self.init_error = None

        self._load_yunet()
        self._load_sface()

    # -----------------------------------------------------
    # LOAD YUNET
    # -----------------------------------------------------

    def _load_yunet(self):
        model_path = next(
            (p for p in YUNET_CANDIDATES if os.path.isfile(p)),
            None
        )

        if model_path is None:
            self.init_error = (
                "YuNet model not found in backend/app/vision/models"
            )
            logger.warning(self.init_error)
            return

        try:
            self.yunet = cv2.FaceDetectorYN.create(
                model_path,
                "",
                (320, 320),
                MIN_FACE_CONFIDENCE,
                0.3,
                5000,
            )

            self.yunet_loaded = True
            logger.info("YuNet model loaded: %s", model_path)

        except Exception as exc:
            self.init_error = str(exc)
            logger.exception("YuNet initialization failed")

    # -----------------------------------------------------
    # LOAD SFACE
    # -----------------------------------------------------

    def _load_sface(self):
        model_path = next(
            (p for p in SFACE_CANDIDATES if os.path.isfile(p)),
            None
        )

        if model_path is None:
            logger.warning(
                "SFace model not found. Cross-camera matching disabled."
            )
            return

        try:
            if hasattr(cv2, "FaceRecognizerSF_create"):
                self.sface = cv2.FaceRecognizerSF_create(
                    model_path, ""
                )
            elif hasattr(cv2, "FaceRecognizerSF"):
                self.sface = cv2.FaceRecognizerSF.create(
                    model_path, ""
                )
            else:
                logger.error(
                    "OpenCV does not expose FaceRecognizerSF."
                )
                return

            self.sface_loaded = True
            logger.info("SFace model loaded: %s", model_path)

        except Exception:
            self.sface = None
            self.sface_loaded = False
            logger.exception("SFace initialization failed")

    # -----------------------------------------------------
    # CAPABILITIES
    # -----------------------------------------------------

    def capabilities(self):
        return {
            "opencv_available": True,
            "opencv_version": cv2.__version__,
            "yunet_face_loaded": self.yunet_loaded,
            "haar_face_loaded": False,
            "face_detector_ready": self.yunet_loaded,
            "init_error": self.init_error,

            # Eye and head movement tracking are intentionally disabled.
            "mediapipe_available": False,
            "mediapipe_face_mesh_available": False,
            "face_landmarker_available": False,
            "gaze_tracking_available": False,
            "head_motion_tracking_available": False,

            "sface_available": self.sface_loaded,
            "cross_camera_matching_available": (
                self.yunet_loaded and self.sface_loaded
            ),
        }

    # -----------------------------------------------------
    # DECODE FRAME
    # -----------------------------------------------------

    def _decode_frame(self, frame_base64: str):
        if not frame_base64:
            return None

        try:
            encoded = frame_base64.strip()

            if "," in encoded and encoded.lower().startswith("data:"):
                encoded = encoded.split(",", 1)[1]

            encoded = encoded.replace("\n", "").replace("\r", "")
            raw = base64.b64decode(encoded, validate=False)

            if not raw:
                return None

            image_array = np.frombuffer(raw, dtype=np.uint8)

            return cv2.imdecode(
                image_array,
                cv2.IMREAD_COLOR
            )

        except (ValueError, binascii.Error, cv2.error):
            logger.exception("Frame decoding failed")
            return None

    # -----------------------------------------------------
    # IMAGE QUALITY
    # -----------------------------------------------------

    def _image_metrics(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        brightness = float(np.mean(gray))
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        std_dev = float(np.std(gray))

        return brightness, sharpness, std_dev

    # -----------------------------------------------------
    # FACE DETECTION
    # -----------------------------------------------------

    def _detect_faces(self, frame):
        if not self.yunet_loaded or self.yunet is None:
            return [], [], []

        height, width = frame.shape[:2]

        try:
            with self.lock:
                self.yunet.setInputSize((width, height))
                _, detections = self.yunet.detect(frame)

            if detections is None:
                return [], [], []

            face_rows = []
            boxes = []
            scores = []

            for detection in detections:
                x, y, w, h = detection[:4]
                confidence = float(detection[14])

                if confidence < MIN_FACE_CONFIDENCE:
                    continue

                if w < MIN_FACE_SIZE or h < MIN_FACE_SIZE:
                    continue

                x1 = max(0, int(x))
                y1 = max(0, int(y))
                x2 = min(width, int(x + w))
                y2 = min(height, int(y + h))

                if x2 <= x1 or y2 <= y1:
                    continue

                face_rows.append(detection.copy())
                boxes.append([
                    x1, y1, x2 - x1, y2 - y1
                ])
                scores.append(round(confidence, 3))

            return face_rows, boxes, scores

        except Exception:
            logger.exception("YuNet face detection failed")
            return [], [], []

    # -----------------------------------------------------
    # FACE QUALITY
    # -----------------------------------------------------

    def _face_quality(self, frame, box):
        x, y, w, h = box
        crop = frame[y:y + h, x:x + w]

        if crop.size == 0:
            return 0.0

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)

        return float(cv2.Laplacian(gray, cv2.CV_64F).var())

    # -----------------------------------------------------
    # EXTRACT SFACE FEATURE
    # -----------------------------------------------------

    def _extract_feature(self, frame, face_row):
        if not self.sface_loaded or self.sface is None:
            return None

        try:
            aligned = self.sface.alignCrop(frame, face_row)

            if aligned is None or aligned.size == 0:
                return None

            feature = self.sface.feature(aligned)

            if feature is None:
                return None

            feature = np.asarray(feature, dtype=np.float32)
            norm = np.linalg.norm(feature)

            if norm <= 0:
                return None

            return feature / norm

        except Exception:
            logger.exception("SFace feature extraction failed")
            return None

    # -----------------------------------------------------
    # PRIMARY REFERENCE STORAGE
    # -----------------------------------------------------

    def _store_primary_reference(
        self,
        frame,
        face_row,
        box,
        session_id,
        student_id,
        sharpness,
    ):
        if not session_id or not student_id:
            return False

        if not self.sface_loaded:
            return False

        if sharpness < REFERENCE_QUALITY_MIN:
            return False

        if self._face_quality(frame, box) < REFERENCE_QUALITY_MIN:
            return False

        feature = self._extract_feature(frame, face_row)

        if feature is None:
            return False

        key = (str(session_id), str(student_id))

        with REFERENCE_LOCK:
            if key not in REFERENCE_CACHE:
                REFERENCE_CACHE[key] = feature.copy()

        return True

    # -----------------------------------------------------
    # CROSS-CAMERA MATCH
    # -----------------------------------------------------

    def _compare_secondary_face(
        self,
        frame,
        face_row,
        box,
        session_id,
        student_id,
        sharpness,
    ):
        result = {
            "reference_ready": False,
            "identity_match": None,
            "similarity": None,
            "reason": None,
        }

        if not session_id or not student_id:
            result["reason"] = "Session or student ID missing"
            return result

        if not self.sface_loaded:
            result["reason"] = "SFace model is not loaded"
            return result

        key = (str(session_id), str(student_id))

        with REFERENCE_LOCK:
            reference = REFERENCE_CACHE.get(key)

            if reference is not None:
                reference = reference.copy()

        if reference is None:
            result["reason"] = "Primary camera reference not ready"
            return result

        result["reference_ready"] = True

        if sharpness < SECONDARY_QUALITY_MIN:
            result["reason"] = "Secondary frame quality too low"
            return result

        if self._face_quality(frame, box) < SECONDARY_QUALITY_MIN:
            result["reason"] = "Secondary face quality too low"
            return result

        feature = self._extract_feature(frame, face_row)

        if feature is None:
            result["reason"] = "Could not extract secondary face feature"
            return result

        try:
            similarity = float(
                np.dot(reference.flatten(), feature.flatten())
            )

            result["similarity"] = round(similarity, 4)
            result["identity_match"] = (
                similarity >= SFACE_MATCH_THRESHOLD
            )

            return result

        except Exception:
            logger.exception("Cross-camera face comparison failed")
            result["reason"] = "Face comparison error"
            return result

    # -----------------------------------------------------
    # MAIN ANALYSIS
    # -----------------------------------------------------

    def analyze_frame(
        self,
        frame_base64: str,
        camera_source: str = "primary",
        demo_scenario: Optional[str] = None,
        session_id: Optional[Any] = None,
        student_id: Optional[Any] = None,
    ) -> FrameAnalysisResult:

        result = FrameAnalysisResult()

        camera_source = (camera_source or "primary").lower()

        frame = self._decode_frame(frame_base64)

        if frame is None:
            result.diagnostics = {
                "frame_decoded": False,
                "error": "Invalid or empty frame",
                "camera_source": camera_source,
                "detector_ready": self.yunet_loaded,
                "sface_available": self.sface_loaded,
            }
            return result

        height, width = frame.shape[:2]

        brightness, sharpness, std_dev = self._image_metrics(frame)

        result.brightness = round(brightness, 2)
        result.sharpness = round(sharpness, 2)

        face_rows, boxes, scores = self._detect_faces(frame)
        result.faces_detected = len(face_rows)

        findings: List[DetectionFinding] = []

        # -------------------------------------------------
        # DEMO MODE
        # -------------------------------------------------

        if demo_scenario:
            result.is_demo = True

            demo_events = {
                "face_missing": (
                    "face_missing",
                    "Student face is not visible",
                ),
                "multiple_faces": (
                    "multiple_faces",
                    "Multiple faces detected",
                ),
                "camera_obstructed": (
                    "camera_obstructed",
                    "Camera appears to be obstructed",
                ),
                "suspicious_object": (
                    "suspicious_object",
                    "Suspicious object detected",
                ),
            }

            if demo_scenario in demo_events:
                event_type, description = demo_events[demo_scenario]

                findings.append(
                    DetectionFinding(
                        event_type=event_type,
                        description=description,
                        severity="high",
                        metadata={
                            "demo": True,
                            "camera_source": camera_source,
                        },
                    )
                )

            result.findings = findings

            result.diagnostics = {
                "frame_decoded": True,
                "resolution": f"{width}x{height}",
                "face_boxes": boxes,
                "face_scores": scores,
                "detector_ready": self.yunet_loaded,
                "sface_available": self.sface_loaded,
                "camera_source": camera_source,
                "brightness": result.brightness,
                "sharpness": result.sharpness,
                "demo_scenario": demo_scenario,
                "gaze_tracking_available": False,
                "head_motion_tracking_available": False,
            }

            return result

        # -------------------------------------------------
        # CAMERA OBSTRUCTION
        # -------------------------------------------------

        if brightness < 8 and std_dev < 3:
            findings.append(
                DetectionFinding(
                    event_type="camera_obstructed",
                    description=(
                        "Camera appears to be covered or obstructed"
                    ),
                    severity="high",
                    metadata={
                        "brightness": result.brightness,
                        "std_dev": round(std_dev, 2),
                        "camera_source": camera_source,
                    },
                )
            )

        # -------------------------------------------------
        # PRIMARY CAMERA
        # -------------------------------------------------

        if camera_source == "primary":

            if len(face_rows) == 0 and brightness >= 8:
                findings.append(
                    DetectionFinding(
                        event_type="face_missing",
                        description=(
                            "Student face is not visible "
                            "in the primary camera"
                        ),
                        severity="high",
                        metadata={"camera_source": "primary"},
                    )
                )

            elif len(face_rows) > 1:
                findings.append(
                    DetectionFinding(
                        event_type="multiple_faces",
                        description=(
                            "Multiple faces detected in the primary camera"
                        ),
                        severity="high",
                        metadata={
                            "face_count": len(face_rows),
                            "camera_source": "primary",
                        },
                    )
                )

            elif len(face_rows) == 1:

                box = boxes[0]
                x, y, w, h = box

                center_x = (x + (w / 2)) / width
                center_y = (y + (h / 2)) / height

                result.head_offset_x = round(center_x - 0.5, 3)
                result.head_offset_y = round(center_y - 0.5, 3)

                self._store_primary_reference(
                    frame=frame,
                    face_row=face_rows[0],
                    box=box,
                    session_id=session_id,
                    student_id=student_id,
                    sharpness=sharpness,
                )

        # -------------------------------------------------
        # SECONDARY CAMERA
        # -------------------------------------------------

        elif camera_source == "secondary":

            if len(face_rows) > 1:
                findings.append(
                    DetectionFinding(
                        event_type="multiple_faces",
                        description=(
                            "Multiple Face Unwanted: More than one face "
                            "detected by the secondary camera. "
                            "Examiner review required."
                        ),
                        severity="high",
                        metadata={
                            "face_count": len(face_rows),
                            "camera_source": "secondary",
                            "identity_match": False,
                        },
                    )
                )

            elif len(face_rows) == 1:

                comparison = self._compare_secondary_face(
                    frame=frame,
                    face_row=face_rows[0],
                    box=boxes[0],
                    session_id=session_id,
                    student_id=student_id,
                    sharpness=sharpness,
                )

                if comparison["identity_match"] is False:
                    findings.append(
                        DetectionFinding(
                            event_type="multiple_faces",
                            description=(
                                "Multiple Face Unwanted: Secondary "
                                "camera detected a face that does not "
                                "match the primary-camera student. "
                                "Examiner review required."
                            ),
                            severity="high",
                            metadata={
                                "face_count": 1,
                                "camera_source": "secondary",
                                "identity_match": False,
                                "similarity": comparison["similarity"],
                                "match_threshold": SFACE_MATCH_THRESHOLD,
                            },
                        )
                    )

        # -------------------------------------------------
        # RESULT AND DIAGNOSTICS
        # -------------------------------------------------

        result.findings = findings

        reference_ready = False

        if session_id and student_id:
            key = (str(session_id), str(student_id))

            with REFERENCE_LOCK:
                reference_ready = key in REFERENCE_CACHE

        result.diagnostics = {
            "frame_decoded": True,
            "resolution": f"{width}x{height}",
            "face_boxes": boxes,
            "face_scores": scores,
            "detector_ready": self.yunet_loaded,
            "sface_available": self.sface_loaded,
            "student_reference_ready": reference_ready,
            "camera_source": camera_source,
            "brightness": result.brightness,
            "sharpness": result.sharpness,
            "std_dev": round(std_dev, 2),
            "identity_match_threshold": SFACE_MATCH_THRESHOLD,

            # Movement tracking intentionally disabled.
            "mediapipe_available": False,
            "mediapipe_face_mesh_available": False,
            "face_landmarker_available": False,
            "gaze_tracking_available": False,
            "head_motion_tracking_available": False,

            "error": None,
        }

        return result


# ---------------------------------------------------------
# SHARED ENGINE
# ---------------------------------------------------------

vision_engine = ProctoringVisionEngine()
