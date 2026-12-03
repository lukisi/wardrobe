import {
  IMMAGINE_ACCEPT,
  IMMAGINE_JPEG_QUALITY,
  IMMAGINE_MAX_BYTES,
  IMMAGINE_MAX_EDGE,
  IMMAGINE_SOURCE_MAX_BYTES,
} from '../constants/immagine';

const ACCEPTED_TYPES = new Set(IMMAGINE_ACCEPT.split(','));

export class CostumeImageError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'CostumeImageError';
  }
}

/**
 * Resize/orient a costume photo for upload: max long edge, EXIF orientation,
 * JPEG ~0.82. Does not upscale. Rejects unsupported types and oversized results.
 */
export async function prepareCostumeImage(file: File): Promise<File> {
  if (!ACCEPTED_TYPES.has(file.type)) {
    throw new CostumeImageError('Formato non ammesso. Usa JPEG, PNG o WebP.');
  }
  if (file.size === 0) {
    throw new CostumeImageError('Il file è vuoto.');
  }
  if (file.size > IMMAGINE_SOURCE_MAX_BYTES) {
    throw new CostumeImageError('Immagine troppo grande da elaborare (max 20 MB).');
  }

  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
  } catch {
    throw new CostumeImageError('Impossibile leggere l’immagine.');
  }

  try {
    const { width, height } = bitmap;
    if (width < 1 || height < 1) {
      throw new CostumeImageError('Immagine non valida.');
    }

    const longEdge = Math.max(width, height);
    const scale = longEdge > IMMAGINE_MAX_EDGE ? IMMAGINE_MAX_EDGE / longEdge : 1;
    const targetW = Math.max(1, Math.round(width * scale));
    const targetH = Math.max(1, Math.round(height * scale));

    const canvas = document.createElement('canvas');
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      throw new CostumeImageError('Canvas non disponibile su questo browser.');
    }
    ctx.drawImage(bitmap, 0, 0, targetW, targetH);

    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob(resolve, 'image/jpeg', IMMAGINE_JPEG_QUALITY);
    });
    if (!blob) {
      throw new CostumeImageError('Conversione immagine fallita.');
    }
    if (blob.size > IMMAGINE_MAX_BYTES) {
      throw new CostumeImageError('Immagine troppo grande (max 2 MB dopo compressione).');
    }

    const baseName = file.name.replace(/\.[^.]+$/, '').trim() || 'costume';
    return new File([blob], `${baseName}.jpg`, {
      type: 'image/jpeg',
      lastModified: Date.now(),
    });
  } finally {
    bitmap.close();
  }
}
