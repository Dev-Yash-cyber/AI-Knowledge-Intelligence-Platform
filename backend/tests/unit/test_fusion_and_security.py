"""Unit tests for sparse tokenization, RRF fusion, and token security."""

import pytest

from app.core.errors import UnauthorizedError
from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    verify_password,
)
from app.providers.vector.bm25_sparse import reciprocal_rank_fusion, text_to_sparse_vector


def test_sparse_vector_and_rrf() -> None:
    idx1, vals1, toks1 = text_to_sparse_vector("Zero trust policy and rotation policy")
    idx2, vals2, _ = text_to_sparse_vector("Zero trust policy and rotation policy")
    assert idx1 == idx2
    assert vals1 == vals2
    assert idx1 == sorted(idx1)
    assert "policy" in toks1

    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "d", "a"]], top_n=3)
    assert fused[0][0] in {"a", "b"}
    assert len(fused) == 3


def test_argon2_and_jwt_validation() -> None:
    hashed = hash_password("StrongPassword!123")
    assert hashed.startswith("$argon2")
    assert verify_password("StrongPassword!123", hashed) is True
    assert verify_password("WrongPassword", hashed) is False

    token, expires = create_access_token(user_id="user-1", email="a@example.com")
    assert expires > 0
    payload = decode_access_token(token)
    assert payload["sub"] == "user-1"

    with pytest.raises(UnauthorizedError):
        decode_access_token(token + "tampered")

    raw1, h1 = generate_refresh_token()
    raw2, h2 = generate_refresh_token()
    assert raw1 != raw2
    assert h1 != h2
    assert len(h1) == 64
