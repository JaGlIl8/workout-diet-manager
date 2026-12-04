import os

from mssql_python import connect


def get_conn():
    return connect(os.environ["SQL_CONNECTION_STRING"])
