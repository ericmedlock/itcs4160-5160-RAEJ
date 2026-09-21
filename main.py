"""

Sample entrypoint for the python-app service.

 

Demonstrates connectivity to all three backing services defined in

docker-compose.yml: PostgreSQL, MongoDB, and Ollama. Replace the body of

each check with your actual application logic.

"""


import os

import time



import psycopg2

import requests

from pymongo import MongoClient



def wait_for_postgres():

    conn = psycopg2.connect(

        host=os.environ["POSTGRES_HOST"],

        port=os.environ["POSTGRES_PORT"],

        user=os.environ["POSTGRES_USER"],

        password=os.environ["POSTGRES_PASSWORD"],

        dbname=os.environ["POSTGRES_DB"],

    )

    with conn.cursor() as cur:

        cur.execute("SELECT version();")

        print(f"[postgres] connected -> {cur.fetchone()[0]}")

    conn.close()


def wait_for_mongo():

    uri = (

        f"mongodb://{os.environ['MONGO_USER']}:{os.environ['MONGO_PASSWORD']}"

        f"@{os.environ['MONGO_HOST']}:{os.environ['MONGO_PORT']}/"

        f"?authSource=admin"

    )

    client = MongoClient(uri, serverSelectionTimeoutMS=5000)

    info = client.server_info()

    print(f"[mongodb] connected -> version {info['version']}")



def wait_for_ollama():

    host = os.environ["OLLAMA_HOST"]

    resp = requests.get(f"{host}/api/tags", timeout=5)

    resp.raise_for_status()

    models = [m["name"] for m in resp.json().get("models", [])]

    print(f"[ollama] connected -> models available: {models or 'none pulled yet'}")




def main():

    # Simple retry loop since container startup order/timing can still race

    # even with depends_on + healthchecks in some environments.

    checks = [wait_for_postgres, wait_for_mongo, wait_for_ollama]

    for check in checks:

        for attempt in range(10):

            try:

                check()

                break

            except Exception as exc:  # noqa: BLE001

                print(f"[retry] {check.__name__} failed ({exc}); retrying in 3s...")

                time.sleep(3)

        else:

            raise RuntimeError(f"{check.__name__} never succeeded")




    print("All services reachable. Add your application logic here.")




if __name__ == "__main__":

    main()



