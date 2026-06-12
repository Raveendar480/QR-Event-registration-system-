# =============================================
# make_admin.py  –  Kisi user ko admin banao
# =============================================
# Usage:ad
#   python make_admin.py
# ya email directly deni ho toh:
#   python make_admin.py admin@example.com
# =============================================ravi

import sys
from app import app
from extensions import db
from models import User

with app.app_context():
    if len(sys.argv) > 1:
        email = sys.argv[1]
    else:
        email = input("Admin banana hai jis user ka email daalein: ").strip()

    user = User.query.filter_by(email=email).first()
    if not user:
        print(f"ERROR: '{email}' email wala user nahi mila.")
        print("Registered users:")
        for u in User.query.all():
            print(f"  - {u.email} (role: {u.role})")
    else:
        user.role = 'admin'
        db.session.commit()
        print(f"✅ '{user.name}' ({email}) ko Admin bana diya gaya!")
