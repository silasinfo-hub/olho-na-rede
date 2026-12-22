import sys
from pathlib import Path

# Garante que "app" seja importável rodando pytest da raiz do projeto
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
