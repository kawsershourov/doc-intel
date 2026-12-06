export interface SheetView {
  sheet: string;
  columns: string[];
  rows: Record<string, string>[];
}

/** Inverse of the backend's spreadsheet `_render_text`: "Sheet: X", "a | b", "Row n: a: 1; b: 2". */
export function parseSheetText(text: string): SheetView | null {
  const lines = text.split("\n");
  if (lines.length < 2 || !lines[0].startsWith("Sheet: ")) return null;
  const columns = lines[1].split(" | ");
  const rows: Record<string, string>[] = [];
  for (const line of lines.slice(2)) {
    const m = /^Row \d+: (.*)$/.exec(line);
    if (!m) continue;
    const row: Record<string, string> = {};
    let current: string | null = null;
    for (const part of m[1].split("; ")) {
      const key = columns.find((c) => part.startsWith(`${c}: `));
      if (key !== undefined) {
        current = key;
        row[key] = part.slice(key.length + 2);
      } else if (current !== null) {
        row[current] += `; ${part}`;
      }
    }
    rows.push(row);
  }
  return { sheet: lines[0].slice("Sheet: ".length), columns, rows };
}
