from db.session import get_session
from db.models import Clause
from sqlalchemy import select, func

s = get_session()

count1 = s.scalar(select(func.count()).select_from(Clause))
print('COUNT(*):', count1)

q = select(Clause.clause_key, Clause.valid_from, func.count().label('cnt')).group_by(Clause.clause_key, Clause.valid_from).having(func.count() > 1)
rows = s.execute(q).all()
print('Duplicate clause_key + valid_from groups:', len(rows))
for r in rows:
    print(r)

s.close()
