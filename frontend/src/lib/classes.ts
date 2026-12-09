/** Object types offered in the dashboard (a road-focused subset of COCO). */
export interface CountableClass {
  id: string;
  label: string;
}

export const COUNTABLE_CLASSES: readonly CountableClass[] = [
  { id: "person", label: "People" },
  { id: "car", label: "Cars" },
  { id: "bicycle", label: "Bicycles" },
  { id: "motorcycle", label: "Motorcycles" },
  { id: "bus", label: "Buses" },
  { id: "truck", label: "Trucks" },
];

export const DEFAULT_CLASSES: readonly string[] = ["person", "car"];
export const DEFAULT_CONFIDENCE = 0.35;
