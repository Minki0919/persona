"""buffalo_l의 SCRFD로 얼굴을 검출하고 ArcFace로 비교용 특징값을 추출한다."""

from io import BytesIO
import threading
import warnings

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from setup_face_models import FILES, model_directory


MODEL_ID = 'buffalo_l-w600k-r50-v1'
DIMENSIONS = 512
MAX_IMAGE_BYTES = 5 * 1024 * 1024


class FaceError(Exception):
    def __init__(self, message, code='invalid_face', status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def decode_image(content):
    """지원 형식과 용량을 검사하고, 회전 정보를 적용한 OpenCV 이미지로 변환한다."""
    if not content or len(content) > MAX_IMAGE_BYTES:
        raise FaceError('얼굴 사진은 5MB 이하로 선택하세요.')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as source:
                if source.format not in ('JPEG', 'PNG', 'WEBP'):
                    raise FaceError('JPG, PNG, WebP 사진을 선택하세요.')
                width, height = source.size
                if width * height > 12_000_000 or min(width, height) < 80:
                    raise FaceError('사진은 가로·세로 80픽셀 이상, 전체 1,200만 픽셀 이하로 선택하세요.')
                image = ImageOps.exif_transpose(source).convert('RGB')
                image.thumbnail((1600, 1600))
                return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)
    except FaceError:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as error:
        raise FaceError('사진을 읽을 수 없습니다. 정상적인 이미지 파일을 선택하세요.') from error


def normalize(vector):
    """512차원 특징을 단위 벡터로 바꿔 내적으로 코사인 유사도를 구한다."""
    vector = np.asarray(vector, dtype=np.float32).reshape(-1)
    norm = float(np.linalg.norm(vector))
    if vector.size != DIMENSIONS or not np.isfinite(vector).all() or not np.isfinite(norm) or norm < 1e-8:
        raise FaceError('올바른 얼굴 특징을 추출하지 못했습니다.')
    return vector / norm


class FaceEngine:
    """두 ONNX 모델을 첫 요청에서 불러와 이후 요청에서 재사용한다."""

    def __init__(self):
        self._lock = threading.Lock()
        self._detector = None
        self._recognizer = None

    def ready(self):
        return all((model_directory() / name).is_file() for name in FILES)

    def _load(self):
        if self._detector is not None:
            return
        if not self.ready():
            raise FaceError('얼굴 모델이 준비되지 않았습니다. setup_face_models.py를 실행하세요.', 'model_unavailable', 503)
        try:
            import onnxruntime as ort
            from insightface.model_zoo import get_model

            options = ort.SessionOptions()
            options.intra_op_num_threads = 4
            options.inter_op_num_threads = 1
            options.log_severity_level = 3
            kwargs = dict(providers=['CPUExecutionProvider'], sess_options=options)
            detector = get_model(str(model_directory() / FILES[0]), **kwargs)
            recognizer = get_model(str(model_directory() / FILES[1]), **kwargs)
            detector.prepare(ctx_id=-1, input_size=(640, 640), det_thresh=0.6)
            recognizer.prepare(ctx_id=-1)
            self._detector, self._recognizer = detector, recognizer
        except Exception as error:
            raise FaceError('얼굴 인식 모델을 불러오지 못했습니다. 설치 상태를 확인하세요.', 'model_unavailable', 503) from error

    def extract_with_landmarks(self, content):
        image = decode_image(content)
        # 검출기 내부 캐시를 공유하므로 모델 추론은 한 요청씩 실행한다.
        with self._lock:
            self._load()
            boxes, landmarks = self._detector.detect(image, max_num=0)
            if len(boxes) == 0:
                raise FaceError('얼굴을 찾지 못했습니다. 정면에서 밝게 촬영해 주세요.', 'no_face')
            if len(boxes) != 1:
                raise FaceError('사진에 얼굴이 여러 개 있습니다. 한 명만 나오게 촬영하세요.', 'multiple_faces')
            box = boxes[0]
            if min(box[2] - box[0], box[3] - box[1]) < 80:
                raise FaceError('얼굴이 너무 작습니다. 카메라에 조금 더 가까이 와 주세요.', 'small_face')
            points = landmarks[0] if landmarks is not None else None
            if points is None or points.shape != (5, 2) or not np.isfinite(points).all():
                raise FaceError('얼굴의 눈·코·입 위치를 확인하지 못했습니다. 정면 사진을 사용하세요.')
            from insightface.utils.face_align import norm_crop

            # 눈·코·입의 다섯 점을 기준으로 112×112 얼굴 이미지를 정렬한다.
            aligned = norm_crop(image, landmark=points, image_size=112)
            vector = normalize(self._recognizer.get_feat(aligned))
            height, width = image.shape[:2]
            geometry = {
                'width': width,
                'height': height,
                'box': np.clip(box[:4], 0, (width, height, width, height)).tolist(),
                # 사진 왼쪽 눈, 오른쪽 눈, 코끝, 왼쪽 입꼬리, 오른쪽 입꼬리 순서.
                'points': points.tolist(),
            }
        return vector, geometry


def choose_match(query, candidates, threshold, margin):
    """최소 유사도와 두 후보 간 점수 차이를 모두 만족한 인물만 반환한다."""
    scores = sorted(
        ((float(np.clip(np.dot(query, normalize(vector)), -1, 1)), person_id)
         for person_id, vector in candidates), reverse=True,
    )
    if not scores:
        return None, None, 'empty_gallery'
    best, person_id = scores[0]
    if best < threshold:
        return None, best, 'unknown'
    if len(scores) > 1 and best - scores[1][0] < margin:
        return None, best, 'ambiguous'
    return person_id, best, 'matched'
