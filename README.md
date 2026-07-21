- Use python3.11 version
- make install-venv
- make run

**Dev**
- make pre-commit-check
- add changed files and commit your code
- push it!

**Migrations**
- alembic revision --autogenerate -m "Create User table"
- alembic upgrade head


**celery on windows**
- window 1: celery -A celery_app worker -l info -P solo
- window 2: celery -A celery_app beat -l info
- window 3: celery -A celery_app flower
- -Ofair --without-gossip --without-mingle --without-heartbeat



**locale**
- pybabel init -i messages.pot -d translations -l uk(if not exists)
collect new or updates
- pybabel extract --input-dirs=. --ignore=venv -o locales/messages.pot -F babel.cfg
update
- pybabel update -i locales/messages.pot -d translations
- pybabel compile -d translations
-
