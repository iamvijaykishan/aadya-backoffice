"""Upload files to presigned S3 URLs saved by the AWS connector. Usage: upload.py urls.json key=path[|type|cache] ..."""
import json, subprocess, sys
urls = {u["key"]: u["url"] for u in json.load(open(sys.argv[1]))}
for spec in sys.argv[2:]:
    key, rest = spec.split("=", 1)
    path, *hdr = rest.split("|")
    cmd = ["curl", "-sS", "-o", "/dev/null", "-w", "%{http_code}", "-X", "PUT", "--upload-file", path]
    if len(hdr) > 0 and hdr[0]: cmd += ["-H", f"Content-Type: {hdr[0]}"]
    if len(hdr) > 1 and hdr[1]: cmd += ["-H", f"Cache-Control: {hdr[1]}"]
    print(key, subprocess.run(cmd + [urls[key]], capture_output=True, text=True).stdout)
