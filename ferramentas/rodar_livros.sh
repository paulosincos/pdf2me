#!/bin/bash
# Conversão completa dos 3 livros de Livros/ (em sequência; Ollama com paralelismo 1)
cd /c/dev/py312env
V=/c/Users/paulo/OneDrive/MyKB/Deadlands
for pdf in "Deadlands - Compêndio (SWADE) (+).pdf" "Deadlands - Livro de Regras (SWADE) (+).pdf" "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf"; do
  echo "===== $(date +%T) $pdf"
  ./venv/Scripts/python.exe -u converter_v2.py "$V/$pdf" saida_livros auto > "saida_livros/${pdf%.pdf}.console.txt" 2>&1
  echo "fim $(date +%T) codigo $?"; tail -4 "saida_livros/${pdf%.pdf}.console.txt"
done
