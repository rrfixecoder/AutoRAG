# 🧠 AutoRAG - Python RAG Engine (Microservice)

Microsserviço FastAPI responsável pelo processamento de ficheiros, embeddings, base de dados vetorial ChromaDB, pesquisa híbrida e geração com LLM.

## Requisitos
- Python 3.10+
- Pip

## Como executar localmente
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
