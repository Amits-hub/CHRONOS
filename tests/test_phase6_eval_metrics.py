from __future__ import annotations

import pytest
from sqlalchemy import select, func
from db.models import Clause
from db.session import get_session

def test_no_temporal_overlap():
    """Verify that for any given clause_key, no two versions overlap in valid time."""
    session = get_session()
    try:
        keys = session.scalars(select(Clause.clause_key).distinct()).all()
        
        for key in keys:
            versions = session.scalars(
                select(Clause)
                .where(Clause.clause_key == key)
                .order_by(Clause.valid_from)
            ).all()
            
            for i in range(len(versions) - 1):
                cur = versions[i]
                nxt = versions[i+1]
                
                assert cur.valid_to is not None, f"Non-last version {cur.id} has NULL valid_to"
                assert cur.valid_to == nxt.valid_from, f"Overlap or gap detected for {key}: {cur.valid_to} != {nxt.valid_from}"
                
        for key in keys:
            active_count = session.scalar(
                select(func.count()).select_from(Clause)
                .where(Clause.clause_key == key, Clause.is_active == True)
            )
            assert active_count <= 1, f"Multiple active versions for {key}"
            
    finally:
        session.close()
