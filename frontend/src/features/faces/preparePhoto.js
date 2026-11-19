// 브라우저에서 사진 형식을 확인하고 업로드 한도를 넘으면 크기를 줄인다.
const MAX_UPLOAD_BYTES = 5 * 1024 * 1024;
const MAX_UPLOAD_PIXELS = 12_000_000;
const MAX_RESIZED_EDGE = 1600;

function imageType(header) {
  // 파일 이름이나 운영체제가 알려준 형식 대신 실제 헤더를 검사한다.
  if (header[0] === 0xff && header[1] === 0xd8 && header[2] === 0xff) return 'image/jpeg';
  if ([137, 80, 78, 71, 13, 10, 26, 10].every((byte, i) => header[i] === byte)) return 'image/png';
  if (String.fromCharCode(...header.slice(0, 4)) === 'RIFF' &&
      String.fromCharCode(...header.slice(8, 12)) === 'WEBP') return 'image/webp';
  return null;
}

export async function preparePhoto(file) {
  const header = new Uint8Array(await file.slice(0, 12).arrayBuffer());
  const type = imageType(header);
  if (!type) throw new Error('JPG, PNG 또는 WebP 형식의 사진을 선택해 주세요.');

  const photo = file.type === type ? file : file.slice(0, file.size, type);
  const url = URL.createObjectURL(photo);
  try {
    const image = new Image();
    image.src = url;
    try {
      await image.decode();
    } catch {
      throw new Error('사진을 열 수 없습니다. 원본 사진을 JPG로 다시 저장한 뒤 선택해 주세요.');
    }

    const width = image.naturalWidth;
    const height = image.naturalHeight;
    if (photo.size <= MAX_UPLOAD_BYTES && width * height <= MAX_UPLOAD_PIXELS) return photo;

    const scale = Math.min(1, MAX_RESIZED_EDGE / Math.max(width, height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    const context = canvas.getContext('2d');
    // JPEG에 투명 채널이 없어서 축소 전에 흰 배경을 채운다.
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(image, 0, 0, canvas.width, canvas.height);
    const resized = await new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', 0.92));
    if (!resized || resized.size > MAX_UPLOAD_BYTES) {
      throw new Error('사진 크기를 줄이지 못했습니다. 더 작은 사진을 선택해 주세요.');
    }
    return resized;
  } finally {
    URL.revokeObjectURL(url);
  }
}
