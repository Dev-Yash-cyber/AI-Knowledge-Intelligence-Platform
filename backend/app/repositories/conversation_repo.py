"""Conversation, message, and citation repository."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.base import utc_now
from app.db.models import Conversation, Message, MessageCitation


class ConversationRepository:
    """Data access for chat conversations, messages, and verified citations."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        workspace_id: str,
        user_id: str,
        title: str,
        selected_document_ids: list[str],
    ) -> Conversation:
        conv = Conversation(
            workspace_id=workspace_id,
            user_id=user_id,
            title=title.strip(),
            selected_document_ids=selected_document_ids,
        )
        self.session.add(conv)
        await self.session.flush()
        return conv

    async def get_for_user(
        self, workspace_id: str, conversation_id: str, user_id: str
    ) -> Conversation | None:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.workspace_id == workspace_id,
            Conversation.user_id == user_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_for_user(
        self, workspace_id: str, user_id: str, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[Conversation], int]:
        count_stmt = (
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.workspace_id == workspace_id, Conversation.user_id == user_id)
        )
        total = int((await self.session.execute(count_stmt)).scalar_one())

        stmt = (
            select(Conversation)
            .where(Conversation.workspace_id == workspace_id, Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, total

    async def list_messages_with_citations(self, conversation_id: str) -> list[Message]:
        stmt = (
            select(Message)
            .options(selectinload(Message.citations))
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def add_message(
        self,
        *,
        conversation: Conversation,
        role: str,
        content: str,
        standalone_query: str | None = None,
        found: bool | None = None,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        model_name: str | None = None,
        citations: list[dict[str, Any]] | None = None,
    ) -> Message:
        msg = Message(
            conversation_id=conversation.id,
            role=role,
            content=content,
            standalone_query=standalone_query,
            found=found,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            model_name=model_name,
        )
        self.session.add(msg)
        await self.session.flush()

        created_citations: list[MessageCitation] = []
        if citations:
            for item in citations:
                cit = MessageCitation(
                    message_id=msg.id,
                    document_id=str(item["document_id"]) if item.get("document_id") else None,
                    chunk_id=str(item["chunk_id"]) if item.get("chunk_id") else None,
                    document_name_snapshot=str(item["document_name"]),
                    page_number=int(item["page_number"]),
                    quote=str(item["quote"]),
                    claim_text=str(item["claim_text"]),
                    citation_index=int(item["citation_index"]),
                )
                self.session.add(cit)
                created_citations.append(cit)
        conversation.updated_at = utc_now()
        await self.session.flush()

        stmt = (
            select(Message)
            .options(selectinload(Message.citations))
            .where(Message.id == msg.id)
        )
        return (await self.session.execute(stmt)).scalar_one()

    async def delete_conversation(self, conversation: Conversation) -> None:
        await self.session.delete(conversation)
        await self.session.flush()
