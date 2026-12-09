export async function pictureUpload(file: File, width: number, height: number): Promise<Blob> {
  if (file.size > 12 * 1024 * 1024) throw new Error('请选择不超过 12 MB 的图片');
  if (file.size <= 1024 * 1024) return file;
  const bitmap = await createImageBitmap(file).catch(() => {
    throw new Error('请选择可读取的 JPG、PNG 或 WebP 图片');
  });
  try {
    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    if (!context) throw new Error('暂时无法缩小图片');
    const scale = Math.max(width / bitmap.width, height / bitmap.height);
    const sourceWidth = width / scale, sourceHeight = height / scale;
    context.drawImage(bitmap, (bitmap.width - sourceWidth) / 2, (bitmap.height - sourceHeight) / 2, sourceWidth, sourceHeight, 0, 0, width, height);
    const image = await new Promise<Blob | null>(resolve => canvas.toBlob(resolve, 'image/webp', .85));
    if (!image || image.size > 1024 * 1024) throw new Error('图片缩小失败，请换一张');
    return image;
  } finally {
    bitmap.close();
  }
}
