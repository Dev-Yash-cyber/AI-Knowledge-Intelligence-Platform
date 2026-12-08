# Extending the Platform

## 1. Adding a New File Format Extractor

1. Add the extension and MIME type to `ALLOWED_EXTENSIONS` and `EXTENSION_MIME_MAP` in [extraction_service.py](file:///d:/Project%20Anti/AI%20Knowledge%20Intelligence%20Platform/backend/app/services/extraction_service.py).
2. Add signature/structure validation in `validate_upload_bytes()`.
3. Implement `extract_<ext>_pages(data: bytes) -> list[ExtractedPage]` returning 1-based `page_number` segments, and dispatch it inside `extract_pages()`.
4. Add unit tests in `backend/tests/unit/test_extraction.py`.

## 2. Adding an Embedding Provider

1. Implement the `Embedder` protocol (`model_name`, `dimension`, `max_tokens`, `embed_documents`, `embed_query`) from [base.py](file:///d:/Project%20Anti/AI%20Knowledge%20Intelligence%20Platform/backend/app/providers/embeddings/base.py).
2. Register the provider in `Settings.embedder_provider` ([config.py](file:///d:/Project%20Anti/AI%20Knowledge%20Intelligence%20Platform/backend/app/core/config.py)) and `get_embedder()` ([factory.py](file:///d:/Project%20Anti/AI%20Knowledge%20Intelligence%20Platform/backend/app/providers/embeddings/factory.py)).

## 3. Adding an LLM Provider

1. Extend `LangChainLLMClient._build_model()` in [langchain_llm.py](file:///d:/Project%20Anti/AI%20Knowledge%20Intelligence%20Platform/backend/app/providers/llm/langchain_llm.py) using any LangChain `BaseChatModel` supporting `.with_structured_output(GroundedAnswerSchema)`.
2. Add the provider option to `Settings.llm_provider`.

## 4. Swapping Vector Stores or Rerankers

- Vector stores implement `VectorStore` ([vector/base.py](file:///d:/Project%20Anti/AI%20Knowledge%20Intelligence Platform/backend/app/providers/vector/base.py)). Every `search()` method MUST accept `AccessScope` and apply `workspace_id` and `allowed_document_ids` inside the backend query.
- Rerankers implement `Reranker` ([reranker/base.py](file:///d:/Project%20Anti/AI%20Knowledge%20Intelligence%20Platform/backend/app/providers/reranker/base.py)) and are registered in `reranker/factory.py`.
