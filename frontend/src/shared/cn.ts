/** Złącz classy Tailwind bez zależności: pominij fałsz, sklej spacją. */
export function cn(...parts: Array<string | false | null | undefined>): string {
  return parts.filter(Boolean).join(" ");
}
