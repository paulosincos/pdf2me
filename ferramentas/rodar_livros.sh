#!/bin/bash
# Conversão completa dos 3 livros de Deadlands/SWADE (em sequência; Ollama com paralelismo 1)
cd "$(dirname "$0")/.."
V=exemplos_pdfs
mkdir -p saida_livros
for pdf in "Deadlands - Compêndio (SWADE) (+).pdf" "Deadlands - Livro de Regras (SWADE) (+).pdf" "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf"; do
  echo "===== $(date +%T) $pdf"
  ./venv/Scripts/python.exe -u -m pdf2md convert "$V/$pdf" -o saida_livros --offset auto > "saida_livros/${pdf%.pdf}.console.txt" 2>&1
  echo "fim $(date +%T) codigo $?"; tail -4 "saida_livros/${pdf%.pdf}.console.txt"
done
