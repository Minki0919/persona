"""공식 buffalo_l 압축 파일의 SHA256을 검증해 필요한 ONNX 모델 두 개를 설치한다."""

import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile


URL = 'https://github.com/deepinsight/insightface/releases/download/model-zoo/buffalo_l.zip'
SHA256 = '80ffe37d8a5940d59a7384c201a2a38d4741f2f3c51eef46ebb28218a7b0ca2f'
FILES = ('det_10g.onnx', 'w600k_r50.onnx')


def model_directory():
    if os.getenv('FACE_MODEL_DIR'):
        return Path(os.environ['FACE_MODEL_DIR']).expanduser()
    return Path(__file__).resolve().parent / 'models' / 'buffalo_l'


def install():
    target = model_directory()
    target.mkdir(parents=True, exist_ok=True)
    marker = target / '.archive-sha256'
    if marker.is_file() and marker.read_text().strip() == SHA256 and all(
            (target / name).is_file() for name in FILES):
        print('Verified buffalo_l installation already exists.')
        return
    print('Downloading official buffalo_l weights (about 275 MiB).', flush=True)
    with tempfile.TemporaryDirectory(prefix='buffalo-download-') as folder:
        archive = Path(folder) / 'buffalo_l.zip'
        request = urllib.request.Request(URL, headers={'User-Agent': 'PERSONA-face-project/1.0'})
        digest = hashlib.sha256()
        # 내려받는 중 파일 해시를 계산하고, 검증을 마친 압축 파일만 연다.
        with urllib.request.urlopen(request, timeout=60) as response, archive.open('wb') as output:
            while chunk := response.read(1024 * 1024):
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != SHA256:
            raise RuntimeError('Model archive SHA256 mismatch; no model was installed.')
        with zipfile.ZipFile(archive) as package:
            # 압축 파일의 내부 경로 대신 지정한 모델 이름으로만 저장한다.
            for name in FILES:
                entries = [item for item in package.infolist() if Path(item.filename).name == name]
                if len(entries) != 1 or not 100_000 <= entries[0].file_size <= 300_000_000:
                    raise RuntimeError('Unexpected buffalo_l archive contents.')
                temporary = target / (name + '.part')
                with package.open(entries[0]) as source, temporary.open('wb') as output:
                    shutil.copyfileobj(source, output)
                temporary.replace(target / name)
        marker.write_text(SHA256, encoding='ascii')
    print('buffalo_l detector and recognition weights installed.')
    print('Weights are for non-commercial research: https://github.com/deepinsight/insightface/tree/master/model_zoo')


if __name__ == '__main__':
    install()
