from pathlib import Path
import os
import json

from dotenv import load_dotenv


def get_project_root() -> Path:
    """
    Resolve a raiz do projeto.

    Funciona quando o código é executado a partir de:
    - raiz do projeto;
    - notebooks;
    - interfaces;
    - rag_engine.
    """

    current = Path.cwd()

    if current.name in ["notebooks", "interfaces", "rag_engine"]:
        return current.parent

    return current


PROJECT_ROOT = get_project_root()
ENV_PATH = PROJECT_ROOT / ".env"

load_dotenv(ENV_PATH, override=True)


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)

    if value is None:
        return default

    return value.strip().lower() in ["1", "true", "yes", "y"]


def load_api_keys() -> dict[str, str]:
    """
    Carrega o dicionário de API keys dos clientes a partir do .env.

    Formato esperado:

    RAG_API_KEYS_JSON={"cliente_a":"key_cliente_a","cliente_b":"key_cliente_b"}

    Retorna:
        {
            "cliente_a": "key_cliente_a",
            "cliente_b": "key_cliente_b"
        }
    """

    raw_value = os.getenv("RAG_API_KEYS_JSON", "{}").strip()

    if not raw_value:
        return {}

    try:
        keys = json.loads(raw_value)
    except json.JSONDecodeError as error:
        raise ValueError(
            "Invalid RAG_API_KEYS_JSON in .env. "
            "It must be valid JSON, for example: "
            'RAG_API_KEYS_JSON={"cliente_a":"key_a","cliente_b":"key_b"}'
        ) from error

    if not isinstance(keys, dict):
        raise ValueError("RAG_API_KEYS_JSON must be a JSON object.")

    cleaned_keys = {}

    for client_id, api_key in keys.items():
        if not isinstance(client_id, str) or not client_id.strip():
            raise ValueError("All RAG_API_KEYS_JSON client IDs must be non-empty strings.")

        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError(f"API key for client '{client_id}' must be a non-empty string.")

        cleaned_keys[client_id.strip()] = api_key.strip()

    return cleaned_keys


def mask_secret(value: str | None, visible_start: int = 8, visible_end: int = 4) -> str:
    """
    Mascara secrets para output de diagnóstico.
    """

    if not value:
        return "NOT SET"

    if len(value) <= visible_start + visible_end:
        return "***"

    return value[:visible_start] + "..." + value[-visible_end:]


# ---------------------------------------------------------------------
# Base paths
# ---------------------------------------------------------------------

CHROMA_DB_DIR = os.getenv("CHROMA_DB_DIR", "db")
LOGS_DIR = os.getenv("LOGS_DIR", "logs")
EXPORTS_DIR = os.getenv("EXPORTS_DIR", "exports")

DB_PATH = PROJECT_ROOT / CHROMA_DB_DIR
LOGS_PATH = PROJECT_ROOT / LOGS_DIR
EXPORTS_PATH = PROJECT_ROOT / EXPORTS_DIR


# ---------------------------------------------------------------------
# Provider selection
# ---------------------------------------------------------------------

USE_OLLAMA = env_bool("USE_OLLAMA", default=True)


# ---------------------------------------------------------------------
# Ollama
# ---------------------------------------------------------------------

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL")
OLLAMA_CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL")


# ---------------------------------------------------------------------
# OpenAI
# ---------------------------------------------------------------------

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL")


# ---------------------------------------------------------------------
# Embeddings
# ---------------------------------------------------------------------

EMBED_MODEL = os.getenv("EMBED_MODEL")
USE_TAILSCALE_EMBEDDING = env_bool("USE_TAILSCALE_EMBEDDING", default=False)
TAILSCALE_OLLAMA_URL = os.getenv("TAILSCALE_OLLAMA_URL", "http://100.73.152.100:11434")

# Override OLLAMA_BASE_URL for the entire project if Tailscale is enabled
if USE_TAILSCALE_EMBEDDING:
    OLLAMA_BASE_URL = TAILSCALE_OLLAMA_URL

EMBEDDING_BASE_URL = OLLAMA_BASE_URL



# ---------------------------------------------------------------------
# Chroma collection
# ---------------------------------------------------------------------

COLLECTION_NAME = os.getenv("COLLECTION_NAME")


# ---------------------------------------------------------------------
# Reranker configurations
# ---------------------------------------------------------------------

RERANK_PROVIDER = os.getenv("RERANK_PROVIDER", "none").strip().lower()
RERANK_MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-base").strip()
RERANK_TOP_K = int(os.getenv("RERANK_TOP_K", "6"))
RERANK_CANDIDATES = int(os.getenv("RERANK_CANDIDATES", "20"))
USE_RERANKER = env_bool("USE_RERANKER", default=True)
USE_JUDGE = env_bool("USE_JUDGE", default=True)
TAILSCALE_RERANKER_URL = os.getenv("TAILSCALE_RERANKER_URL", "http://100.73.152.100:3001/rerank")
USE_TRANSLATION = env_bool("USE_TRANSLATION", default=True)


# ---------------------------------------------------------------------
# REST API client keys
# ---------------------------------------------------------------------

RAG_API_KEYS = load_api_keys()


# ---------------------------------------------------------------------
# Derived values
# ---------------------------------------------------------------------

CHAT_MODEL = OLLAMA_CHAT_MODEL if USE_OLLAMA else OPENAI_CHAT_MODEL
ACTIVE_PROVIDER = "ollama" if USE_OLLAMA else "openai"


def validate_config(require_api_keys: bool = False) -> None:
    """
    Valida a configuração mínima.

    Args:
        require_api_keys:
            Se True, exige que RAG_API_KEYS_JSON tenha pelo menos uma key.
            Útil para produção/API REST.
            Pode ficar False em desenvolvimento local.
    """

    assert ENV_PATH.exists(), f".env file not found: {ENV_PATH}"

    assert EMBED_MODEL, "EMBED_MODEL is missing in .env"
    assert COLLECTION_NAME, "COLLECTION_NAME is missing in .env"
    assert CHROMA_DB_DIR, "CHROMA_DB_DIR is missing in .env"
    assert EMBEDDING_BASE_URL, "EMBEDDING_BASE_URL could not be determined. Check OLLAMA_BASE_URL or TAILSCALE_OLLAMA_URL."

    if USE_OLLAMA:
        assert OLLAMA_BASE_URL, "OLLAMA_BASE_URL is missing in .env"
        assert OLLAMA_CHAT_MODEL, "OLLAMA_CHAT_MODEL is missing in .env"
    else:
        assert OPENAI_API_KEY, "OPENAI_API_KEY is missing in .env"
        assert OPENAI_CHAT_MODEL, "OPENAI_CHAT_MODEL is missing in .env"

    if require_api_keys:
        assert RAG_API_KEYS, "RAG_API_KEYS_JSON is missing or empty in .env"


def get_client_id_from_api_key(api_key: str | None) -> str | None:
    """
    Resolve o client_id associado a uma API key.

    Retorna:
        client_id se a key existir;
        None se a key não existir ou não for válida.
    """

    if not api_key:
        return None

    for client_id, configured_key in RAG_API_KEYS.items():
        if api_key == configured_key:
            return client_id

    return None


def get_config_summary(include_secrets: bool = False) -> dict:
    """
    Devolve um resumo seguro da configuração.

    Por defeito não expõe secrets.
    """

    summary = {
        "project_root": str(PROJECT_ROOT),
        "env_path": str(ENV_PATH),
        "db_path": str(DB_PATH),
        "logs_path": str(LOGS_PATH),
        "exports_path": str(EXPORTS_PATH),
        "collection_name": COLLECTION_NAME,
        "use_ollama": USE_OLLAMA,
        "active_provider": ACTIVE_PROVIDER,
        "chat_model": CHAT_MODEL,
        "embedding_provider": "ollama",
        "embedding_model": EMBED_MODEL,
        "ollama_base_url": OLLAMA_BASE_URL,
        "use_tailscale_embedding": USE_TAILSCALE_EMBEDDING,
        "tailscale_ollama_url": TAILSCALE_OLLAMA_URL,
        "embedding_base_url": EMBEDDING_BASE_URL,
        "rerank_provider": RERANK_PROVIDER,
        "rerank_model": RERANK_MODEL,
        "rerank_top_k": RERANK_TOP_K,
        "rerank_candidates": RERANK_CANDIDATES,
        "use_reranker": USE_RERANKER,
        "use_judge": USE_JUDGE,
        "tailscale_reranker_url": TAILSCALE_RERANKER_URL,
        "use_translation": USE_TRANSLATION,
        "api_clients": list(RAG_API_KEYS.keys()),
        "api_clients_count": len(RAG_API_KEYS),
    }

    if include_secrets:
        summary["openai_api_key"] = mask_secret(OPENAI_API_KEY)
        summary["rag_api_keys"] = {
            client_id: mask_secret(api_key)
            for client_id, api_key in RAG_API_KEYS.items()
        }
    else:
        summary["openai_api_key"] = "SET" if OPENAI_API_KEY else "NOT SET"
        summary["rag_api_keys"] = "SET" if RAG_API_KEYS else "NOT SET"

    return summary


def print_config_summary(include_secrets: bool = False) -> None:
    """
    Imprime um resumo legível da configuração.
    """

    summary = get_config_summary(include_secrets=include_secrets)

    print("=" * 80)
    print("RAG configuration")
    print("=" * 80)

    for key, value in summary.items():
        print(f"{key}: {value}")

    print("=" * 80)