"""One-off: server-side copy of S3 prefixes. Skips files already copied (same size)."""
import boto3
from concurrent.futures import ThreadPoolExecutor

s3 = boto3.client("s3")


def handler(event, context):
    report = []
    for sb, sp, db, dp in event["pairs"]:
        keys, token = [], None
        while True:
            p = {"Bucket": sb, "Prefix": sp}
            if token:
                p["ContinuationToken"] = token
            r = s3.list_objects_v2(**p)
            keys += [(o["Key"], o["Size"]) for o in r.get("Contents", []) if not o["Key"].endswith("/")]
            if not r.get("IsTruncated"):
                break
            token = r["NextContinuationToken"]

        def one(item):
            key, size = item
            dest = dp + key[len(sp):]
            try:
                if s3.head_object(Bucket=db, Key=dest)["ContentLength"] == size:
                    return "skip"
            except Exception:
                pass
            if size > 5 * 1024**3:
                boto3.resource("s3").meta.client.copy({"Bucket": sb, "Key": key}, db, dest)
            else:
                s3.copy_object(Bucket=db, Key=dest, CopySource={"Bucket": sb, "Key": key}, MetadataDirective="COPY")
            return "copied"

        with ThreadPoolExecutor(32) as ex:
            res = list(ex.map(lambda i: _safe(one, i), keys))
        report.append({"from": f"{sb}/{sp}", "to": f"{db}/{dp}", "files": len(keys),
                       "copied": res.count("copied"), "skipped": res.count("skip"),
                       "errors": [r for r in res if r not in ("copied", "skip")][:5],
                       "GB": round(sum(s for _, s in keys) / 1e9, 2)})
    return report


def _safe(fn, item):
    try:
        return fn(item)
    except Exception as e:
        return f"{item[0]}: {e}"[:200]
