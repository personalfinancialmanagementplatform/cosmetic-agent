/** Orient only a locally prepared photo; toggles always start from the same original. */
export async function orientPreparedPhoto(source: string, flipped = false): Promise<{ image: string; preview: string }> {
  let preview = source;
  if (flipped) {
    const image = new Image(); image.src = source;
    await image.decode();
    if (!image.naturalWidth || !image.naturalHeight) throw new Error("無法讀取照片方向。");
    const canvas = document.createElement("canvas");
    canvas.width = image.naturalWidth; canvas.height = image.naturalHeight;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("目前瀏覽器無法調整照片方向。");
    context.translate(canvas.width, 0); context.scale(-1, 1);
    context.drawImage(image, 0, 0);
    preview = canvas.toDataURL("image/jpeg", .9);
  }
  const encoded = preview.split(",")[1];
  if (!encoded || encoded.length > 4 * 1024 * 1024) throw new Error("照片無法處理，請改用較小的照片。");
  return { image: encoded, preview };
}
