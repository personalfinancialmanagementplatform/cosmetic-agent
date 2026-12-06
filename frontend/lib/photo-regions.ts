/** Controlled finer locations; labels/keys match the existing diary picker. */
export const PHOTO_SUBREGIONS: Record<string, {region: string; label: string; location: string; basis: string}> = {
  forehead: {region: "forehead", label: "額頭", location: "t_zone::額頭", basis: "between_eyebrow_and_hairline"},
  glabella: {region: "forehead", label: "眉心", location: "t_zone::眉心", basis: "between_visible_eyebrows"},
  nose_bridge: {region: "nose", label: "鼻樑", location: "t_zone::鼻樑", basis: "on_visible_nasal_bridge"},
  nasal_ala: {region: "nose", label: "鼻翼", location: "t_zone::鼻翼", basis: "on_visible_nasal_ala"},
  nose_tip: {region: "nose", label: "鼻頭", location: "t_zone::鼻頭", basis: "on_visible_nose_tip"},
  left_cheek: {region: "cheek", label: "左臉頰", location: "left_cheek::左臉頰", basis: "on_subject_left_cheek"},
  right_cheek: {region: "cheek", label: "右臉頰", location: "right_cheek::右臉頰", basis: "on_subject_right_cheek"},
  left_cheekbone: {region: "cheek", label: "左顴骨", location: "left_cheek::左顴骨", basis: "on_subject_left_cheekbone"},
  right_cheekbone: {region: "cheek", label: "右顴骨", location: "right_cheek::右顴骨", basis: "on_subject_right_cheekbone"},
  left_eye_area: {region: "eye_area", label: "左眼周", location: "left_cheek::左眼周", basis: "around_subject_left_eye"},
  right_eye_area: {region: "eye_area", label: "右眼周", location: "right_cheek::右眼周", basis: "around_subject_right_eye"},
  philtrum: {region: "chin", label: "人中", location: "chin::人中", basis: "between_nose_and_upper_lip"},
  mouth_corner: {region: "chin", label: "嘴角", location: "chin::嘴角", basis: "at_visible_mouth_corner"},
  lower_lip_area: {region: "chin", label: "下唇周圍", location: "chin::下唇周圍", basis: "around_visible_lower_lip"},
  chin: {region: "chin", label: "下巴", location: "chin::下巴", basis: "below_lower_lip_above_jaw"},
};
export function photoSubregion(region: string, subregion: unknown) {
  if (typeof subregion !== "string" || !Object.hasOwn(PHOTO_SUBREGIONS, subregion)) return undefined;
  const detail = PHOTO_SUBREGIONS[subregion];
  return detail.region === region ? detail : undefined;
}
