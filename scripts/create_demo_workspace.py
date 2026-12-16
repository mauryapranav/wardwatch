"""Explicit local-only demo membership provisioning; no HTTP role-grant endpoint."""

import argparse
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from api.settings import Settings

DEMO_ID = uuid5(NAMESPACE_URL, 'wardwatch:local-synthetic-demo')


def provision(connection, user_id, role):
    connection.execute(text("""INSERT INTO wardwatch.workspaces(id,name,is_demo)
        VALUES (:w,'Personal synthetic demo',true) ON CONFLICT(id) DO NOTHING"""), {'w': DEMO_ID})
    if connection.scalar(text('SELECT is_demo FROM wardwatch.workspaces WHERE id=:w'), {'w': DEMO_ID}) is not True:
        raise ValueError('Refusing to modify a non-demo workspace')
    connection.execute(text("""INSERT INTO wardwatch.profiles(user_id,display_name)
        VALUES (:u,'Demo member') ON CONFLICT(user_id) DO NOTHING"""), {'u': user_id})
    connection.execute(text('''INSERT INTO wardwatch.workspace_roles(workspace_id,user_id,role)
        VALUES (:w,:u,:r) ON CONFLICT(workspace_id,user_id) DO UPDATE SET role=EXCLUDED.role'''),
        {'w': DEMO_ID, 'u': user_id, 'r': role})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user', type=UUID, required=True, help='Actual Supabase Auth user UUID')
    parser.add_argument('--role', choices=['citizen', 'reviewer', 'admin'], default='citizen')
    args = parser.parse_args()
    settings = Settings()
    if settings.database_url is None or settings.environment == 'production':
        parser.error('Use the local development test database only')
    url = settings.database_url.get_secret_value()
    parsed = make_url(url)
    if parsed.host not in {'127.0.0.1', 'localhost'} or parsed.database != 'wardwatch_test':
        parser.error('Refusing writes outside a local wardwatch_test database')
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.begin() as connection:
            provision(connection, args.user, args.role)
    finally:
        engine.dispose()
    print(f'Local demo workspace: {DEMO_ID}; role: {args.role}')


if __name__ == '__main__':
    main()
