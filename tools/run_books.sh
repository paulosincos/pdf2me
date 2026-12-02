#!/bin/bash
# Full conversion of the Deadlands/SWADE books (one after the other; Ollama has parallelism 1)
# Usage: tools/run_books.sh [output folder]   (default: book_outputs)
cd "$(dirname "$0")/.."
PDF_DIR=sample_pdfs
OUT="${1:-book_outputs}"
mkdir -p "$OUT"
for pdf in "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf" "Deadlands - Livro de Regras (SWADE) (+).pdf" "Deadlands - Compêndio (SWADE) (+).pdf" "Deadlands - Hell on the High Plains.pdf" "Deadlands - The Abominable - Northwest.pdf"; do
  echo "===== $(date +%T) $pdf"
  ./venv/Scripts/python.exe -u -m pdf2md convert "$PDF_DIR/$pdf" -o "$OUT" --offset auto > "$OUT/${pdf%.pdf}.console.txt" 2>&1
  echo "done $(date +%T) exit code $?"; tail -4 "$OUT/${pdf%.pdf}.console.txt"
done
