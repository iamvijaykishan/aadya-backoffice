"""DynamoDB single-table access. Every item has pk (entity type) and sk (id)."""
import os

import boto3
from boto3.dynamodb.conditions import Key

from .util import to_dynamo, to_plain

_table = None


def table():
    global _table
    if _table is None:
        _table = boto3.resource("dynamodb").Table(os.environ["TABLE"])
    return _table


def get(pk, sk):
    r = table().get_item(Key={"pk": pk, "sk": sk})
    item = r.get("Item")
    return to_plain(item) if item else None


def put(pk, sk, data):
    item = dict(data)
    item.update({"pk": pk, "sk": sk})
    table().put_item(Item=to_dynamo(item))
    return to_plain(item)


def delete(pk, sk):
    table().delete_item(Key={"pk": pk, "sk": sk})


def query(pk, begins=None, between=None):
    cond = Key("pk").eq(pk)
    if begins:
        cond = cond & Key("sk").begins_with(begins)
    if between:
        cond = cond & Key("sk").between(*between)
    items, kwargs = [], {"KeyConditionExpression": cond}
    while True:
        r = table().query(**kwargs)
        items.extend(r.get("Items", []))
        if "LastEvaluatedKey" not in r:
            return [to_plain(i) for i in items]
        kwargs["ExclusiveStartKey"] = r["LastEvaluatedKey"]


def strip(item):
    if not item:
        return item
    return {k: v for k, v in item.items() if k not in ("pk",)}


def acquire_lock(name, seconds):
    """Best-effort mutex so overlapping scheduler runs don't publish twice."""
    import time
    from botocore.exceptions import ClientError
    now = int(time.time())
    try:
        table().put_item(
            Item={"pk": "LOCK", "sk": name, "until": now + seconds},
            ConditionExpression="attribute_not_exists(pk) OR #u < :now",
            ExpressionAttributeNames={"#u": "until"}, ExpressionAttributeValues={":now": now})
        return True
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def release_lock(name):
    table().delete_item(Key={"pk": "LOCK", "sk": name})
