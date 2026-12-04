const speakerHues = [210, 32, 275, 351, 184, 55, 235, 14, 314, 194];

export function chatColor(slot: number | undefined) {
  if (slot === undefined || !Number.isInteger(slot) || slot < 0) return {};
  const candidate = (slot * 137 + 211) % 360;
  const hue = speakerHues[slot] ?? (candidate >= 90 && candidate <= 165 ? candidate + 85 : candidate);
  return { "--speaker-hue": String(hue) };
}
