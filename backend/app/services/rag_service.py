"""End-to-end RAG question-answering service with history-leakage protection."""

import time
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.db.models import Conversation, Message
from app.providers.llm.base import ChatTurn, LLMClient, PromptChunk
from app.repositories.conversation_repo import ConversationRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.usage_repo import UsageRepository
from app.schemas.chat import (
    AskQuestionResponse,
    CitationResponse,
    ConversationResponse,
    MessageResponseModel,
)
from app.services.access_service import AccessService
from app.services.citation_verifier import NOT_FOUND_MESSAGE, verify_claims
from app.services.retrieval_service import RetrievalService

ProgressCallback = Callable[[str], Awaitable[None]]


def _to_conv_response(conv: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=conv.id,
        workspace_id=conv.workspace_id,
        user_id=conv.user_id,
        title=conv.title,
        selected_document_ids=list(conv.selected_document_ids or []),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


class RAGService:
    """Orchestrates conversations, follow-up rewriting, retrieval, generation, and verification."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        retrieval_service: RetrievalService,
        llm_client: LLMClient,
    ) -> None:
        self.session = session
        self.retrieval = retrieval_service
        self.llm = llm_client
        self.access = AccessService(session)
        self.conv_repo = ConversationRepository(session)
        self.doc_repo = DocumentRepository(session)
        self.usage_repo = UsageRepository(session)

    async def create_conversation(
        self,
        *,
        workspace_id: str,
        user_id: str,
        title: str,
        selected_document_ids: list[str],
    ) -> ConversationResponse:
        await self.access.require_member(workspace_id, user_id)
        if selected_document_ids:
            permitted = await self.doc_repo.get_all_accessible_document_ids(
                workspace_id, user_id, selected_document_ids
            )
            scoped_ids = [doc_id for doc_id in selected_document_ids if doc_id in permitted]
        else:
            scoped_ids = []

        conv = await self.conv_repo.create(
            workspace_id=workspace_id,
            user_id=user_id,
            title=title,
            selected_document_ids=scoped_ids,
        )
        await self.session.commit()
        return _to_conv_response(conv)

    async def list_conversations(
        self, *, workspace_id: str, user_id: str, limit: int = 50, offset: int = 0
    ) -> tuple[list[ConversationResponse], int]:
        await self.access.require_member(workspace_id, user_id)
        items, total = await self.conv_repo.list_for_user(
            workspace_id, user_id, limit=limit, offset=offset
        )
        return [_to_conv_response(c) for c in items], total

    async def get_conversation(
        self, *, workspace_id: str, conversation_id: str, user_id: str
    ) -> ConversationResponse:
        await self.access.require_member(workspace_id, user_id)
        conv = await self.conv_repo.get_for_user(workspace_id, conversation_id, user_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        return _to_conv_response(conv)

    async def update_conversation(
        self,
        *,
        workspace_id: str,
        conversation_id: str,
        user_id: str,
        title: str | None,
        selected_document_ids: list[str] | None,
    ) -> ConversationResponse:
        await self.access.require_member(workspace_id, user_id)
        conv = await self.conv_repo.get_for_user(workspace_id, conversation_id, user_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        if title is not None:
            conv.title = title.strip()
        if selected_document_ids is not None:
            permitted = await self.doc_repo.get_all_accessible_document_ids(
                workspace_id, user_id, selected_document_ids
            )
            conv.selected_document_ids = [d for d in selected_document_ids if d in permitted]
        await self.session.commit()
        return _to_conv_response(conv)

    async def delete_conversation(
        self, *, workspace_id: str, conversation_id: str, user_id: str
    ) -> None:
        await self.access.require_member(workspace_id, user_id)
        conv = await self.conv_repo.get_for_user(workspace_id, conversation_id, user_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        await self.conv_repo.delete_conversation(conv)
        await self.session.commit()

    async def _build_authorized_messages(
        self, *, workspace_id: str, user_id: str, messages: list[Message]
    ) -> tuple[list[MessageResponseModel], list[ChatTurn]]:
        """Serialize messages, redacting any assistant message citing revoked/deleted documents."""
        cited_doc_ids = [
            cit.document_id
            for msg in messages
            for cit in msg.citations
            if cit.document_id is not None
        ]
        accessible_doc_ids = await self.doc_repo.get_all_accessible_document_ids(
            workspace_id, user_id, cited_doc_ids
        )

        serialized: list[MessageResponseModel] = []
        safe_history: list[ChatTurn] = []

        for msg in messages:
            if msg.role == "assistant" and msg.citations:
                has_revoked_or_deleted = any(
                    cit.document_id is None or cit.document_id not in accessible_doc_ids
                    for cit in msg.citations
                )
                if has_revoked_or_deleted:
                    serialized.append(
                        MessageResponseModel(
                            id=msg.id,
                            conversation_id=msg.conversation_id,
                            role="assistant",
                            content=(
                                "[Redacted: this response referenced a document "
                                "you can no longer access.]"
                            ),
                            standalone_query=msg.standalone_query,
                            found=False,
                            redacted=True,
                            citations=[],
                            prompt_tokens=msg.prompt_tokens,
                            completion_tokens=msg.completion_tokens,
                            model_name=msg.model_name,
                            created_at=msg.created_at,
                        )
                    )
                    # Drop the preceding user turn so revoked context cannot bias query rewrite
                    if safe_history and safe_history[-1].role == "user":
                        safe_history.pop()
                    continue

            cits = [
                CitationResponse(
                    citation_index=c.citation_index,
                    document_id=c.document_id,
                    document_name=c.document_name_snapshot,
                    page_number=c.page_number,
                    chunk_id=c.chunk_id,
                    quote=c.quote,
                    claim_text=c.claim_text,
                )
                for c in msg.citations
            ]
            serialized.append(
                MessageResponseModel(
                    id=msg.id,
                    conversation_id=msg.conversation_id,
                    role=msg.role,  # type: ignore[arg-type]
                    content=msg.content,
                    standalone_query=msg.standalone_query,
                    found=msg.found,
                    redacted=False,
                    citations=cits,
                    prompt_tokens=msg.prompt_tokens,
                    completion_tokens=msg.completion_tokens,
                    model_name=msg.model_name,
                    created_at=msg.created_at,
                )
            )
            safe_history.append(ChatTurn(role=msg.role, content=msg.content))

        return serialized, safe_history

    async def list_messages(
        self, *, workspace_id: str, conversation_id: str, user_id: str
    ) -> list[MessageResponseModel]:
        await self.access.require_member(workspace_id, user_id)
        conv = await self.conv_repo.get_for_user(workspace_id, conversation_id, user_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")
        raw_messages = await self.conv_repo.list_messages_with_citations(conv.id)
        serialized, _ = await self._build_authorized_messages(
            workspace_id=workspace_id, user_id=user_id, messages=raw_messages
        )
        return serialized

    async def ask_question(
        self,
        *,
        workspace_id: str,
        conversation_id: str,
        user_id: str,
        question: str,
        selected_document_ids: list[str] | None = None,
        on_progress: ProgressCallback | None = None,
    ) -> AskQuestionResponse:
        start_time = time.monotonic()
        await self.access.require_member(workspace_id, user_id)
        conv = await self.conv_repo.get_for_user(workspace_id, conversation_id, user_id)
        if conv is None:
            raise NotFoundError("Conversation not found.")

        # Determine effective document scope
        if selected_document_ids is not None:
            effective_selected: list[str] | None = selected_document_ids
            permitted = await self.doc_repo.get_all_accessible_document_ids(
                workspace_id, user_id, selected_document_ids
            )
            conv.selected_document_ids = [d for d in selected_document_ids if d in permitted]
        elif conv.selected_document_ids:
            effective_selected = list(conv.selected_document_ids)
        else:
            effective_selected = None

        prior_messages = await self.conv_repo.list_messages_with_citations(conv.id)
        _, safe_history = await self._build_authorized_messages(
            workspace_id=workspace_id, user_id=user_id, messages=prior_messages
        )

        # Auto-title first turn
        if not prior_messages and conv.title == "New Conversation":
            conv.title = question.strip()[:80]

        user_msg = await self.conv_repo.add_message(
            conversation=conv,
            role="user",
            content=question.strip(),
        )

        # Step 2: Follow-up rewriting (skip on first turn)
        standalone_query = question.strip()
        if safe_history:
            if on_progress:
                await on_progress("rewriting")
            standalone_query = await self.llm.rewrite_query(standalone_query, safe_history)

        # Step 3-5: Permission-filtered retrieval -> PG recheck -> Rerank
        if on_progress:
            await on_progress("retrieving")
        retrieved = await self.retrieval.retrieve(
            workspace_id=workspace_id,
            user_id=user_id,
            query=standalone_query,
            selected_document_ids=effective_selected,
        )

        if not retrieved:
            assistant_msg = await self.conv_repo.add_message(
                conversation=conv,
                role="assistant",
                content=NOT_FOUND_MESSAGE,
                standalone_query=standalone_query,
                found=False,
                prompt_tokens=0,
                completion_tokens=0,
                model_name=None,
                citations=[],
            )
            latency_ms = int((time.monotonic() - start_time) * 1000)
            await self.usage_repo.record_event(
                workspace_id=workspace_id,
                user_id=user_id,
                event_type="query",
                conversation_id=conv.id,
                latency_ms=latency_ms,
                metadata={"found": False, "retrieved_chunks": 0},
            )
            await self.session.commit()
            return self._build_ask_response(conv.id, user_msg, assistant_msg)

        if on_progress:
            await on_progress("generating")
        prompt_chunks = [
            PromptChunk(
                label=f"C{idx}",
                chunk_id=rc.chunk_id,
                document_id=rc.document_id,
                document_name=rc.document_name,
                page_number=rc.page_number,
                content=rc.content,
            )
            for idx, rc in enumerate(retrieved, start=1)
        ]
        gen = await self.llm.generate_grounded_answer(standalone_query, prompt_chunks)

        if on_progress:
            await on_progress("verifying")
        verified = verify_claims(
            found=gen.found,
            claims=gen.claims,
            prompt_chunks=prompt_chunks,
        )

        citation_dicts: list[dict[str, object]] = [
            {
                "citation_index": c.citation_index,
                "document_id": c.document_id,
                "document_name": c.document_name,
                "page_number": c.page_number,
                "chunk_id": c.chunk_id,
                "quote": c.quote,
                "claim_text": c.claim_text,
            }
            for c in verified.citations
        ]
        assistant_msg = await self.conv_repo.add_message(
            conversation=conv,
            role="assistant",
            content=verified.content,
            standalone_query=standalone_query,
            found=verified.found,
            prompt_tokens=gen.prompt_tokens,
            completion_tokens=gen.completion_tokens,
            model_name=gen.model_name,
            citations=citation_dicts,
        )
        latency_ms = int((time.monotonic() - start_time) * 1000)
        await self.usage_repo.record_event(
            workspace_id=workspace_id,
            user_id=user_id,
            event_type="query",
            conversation_id=conv.id,
            prompt_tokens=gen.prompt_tokens,
            completion_tokens=gen.completion_tokens,
            model_name=gen.model_name,
            latency_ms=latency_ms,
            metadata={"found": verified.found, "citations": len(verified.citations)},
        )
        await self.session.commit()
        return self._build_ask_response(conv.id, user_msg, assistant_msg)

    @staticmethod
    def _build_ask_response(
        conv_id: str, user_msg: Message, assistant_msg: Message
    ) -> AskQuestionResponse:
        return AskQuestionResponse(
            conversation_id=conv_id,
            user_message=MessageResponseModel(
                id=user_msg.id,
                conversation_id=conv_id,
                role="user",
                content=user_msg.content,
                created_at=user_msg.created_at,
            ),
            assistant_message=MessageResponseModel(
                id=assistant_msg.id,
                conversation_id=conv_id,
                role="assistant",
                content=assistant_msg.content,
                standalone_query=assistant_msg.standalone_query,
                found=assistant_msg.found,
                redacted=False,
                citations=[
                    CitationResponse(
                        citation_index=c.citation_index,
                        document_id=c.document_id,
                        document_name=c.document_name_snapshot,
                        page_number=c.page_number,
                        chunk_id=c.chunk_id,
                        quote=c.quote,
                        claim_text=c.claim_text,
                    )
                    for c in assistant_msg.citations
                ],
                prompt_tokens=assistant_msg.prompt_tokens,
                completion_tokens=assistant_msg.completion_tokens,
                model_name=assistant_msg.model_name,
                created_at=assistant_msg.created_at,
            ),
        )
