#!/bin/bash
# Conversão completa dos livros de Deadlands/SWADE (em sequência; Ollama com paralelismo 1)
# Uso: ferramentas/rodar_livros.sh [pasta de saída]   (padrão: saida_livros)
cd "$(dirname "$0")/.."
V=exemplos_pdfs
OUT="${1:-saida_livros}"
mkdir -p "$OUT"
for pdf in "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf" "Deadlands - Livro de Regras (SWADE) (+).pdf" "Deadlands - Compêndio (SWADE) (+).pdf" "Deadlands - Hell on the High Plains.pdf" "Deadlands - The Abominable - Northwest.pdf"; do
  echo "===== $(date +%T) $pdf"
  ./venv/Scripts/python.exe -u -m pdf2md convert "$V/$pdf" -o "$OUT" --offset auto > "$OUT/${pdf%.pdf}.console.txt" 2>&1
  echo "fim $(date +%T) codigo $?"; tail -4 "$OUT/${pdf%.pdf}.console.txt"
done
