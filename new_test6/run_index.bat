@echo off
cd /d E:\graphrag\graphrag_0209\graphrag-2.7.0\new_test6
echo Starting GraphRAG index at %date% %time% > index_log.txt
uv run graphrag index --root . >> index_log.txt 2>&1
echo GraphRAG index completed at %date% %time% >> index_log.txt