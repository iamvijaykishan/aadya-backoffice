"""Shopify Admin GraphQL for applying approved fixes. Needs aadya/shopify: {"shop": "xxx.myshopify.com", "token": "shpat_..."}.

Only three kinds of change are made, each undoable:
  - create a page (always hidden until the owner publishes it in Shopify)
  - update a product description
  - update image alt text
"""
from . import secretstore
from .http import ApiError, request

API_VERSION = "2026-10"


def configured():
    return secretstore.configured("shopify", "shop", "token")


def gql(query, variables=None):
    if not configured():
        raise ApiError(400, "Shopify isn't connected yet. Add the shop and token to aadya/shopify in AWS Secrets Manager.")
    shop = secretstore.get("shopify", "shop").strip().replace("https://", "").rstrip("/")
    r = request("POST", f"https://{shop}/admin/api/{API_VERSION}/graphql.json",
                json_body={"query": query, "variables": variables or {}},
                headers={"X-Shopify-Access-Token": secretstore.get("shopify", "token").strip()}, timeout=25)
    if r.get("errors"):
        raise ApiError(502, "Shopify: " + str(r["errors"])[:300])
    return r.get("data") or {}


def _user_errors(block):
    errs = (block or {}).get("userErrors") or []
    if errs:
        raise ApiError(400, "Shopify: " + "; ".join(e.get("message", "") for e in errs)[:300])
    return block


def create_page(title, handle, body_html):
    d = gql("""mutation($page: PageCreateInput!) { pageCreate(page: $page) { page { id handle } userErrors { field message } } }""",
            {"page": {"title": title, "handle": handle, "body": body_html, "isPublished": False}})
    return _user_errors(d.get("pageCreate"))["page"]


def delete_page(page_id):
    d = gql("""mutation($id: ID!) { pageDelete(id: $id) { deletedPageId userErrors { field message } } }""", {"id": page_id})
    _user_errors(d.get("pageDelete"))


def product_description(product_id):
    d = gql("""query($id: ID!) { product(id: $id) { id title descriptionHtml } }""", {"id": product_id})
    return (d.get("product") or {}).get("descriptionHtml") or ""


def set_product_description(product_id, html):
    d = gql("""mutation($product: ProductUpdateInput!) { productUpdate(product: $product) { product { id } userErrors { field message } } }""",
            {"product": {"id": product_id, "descriptionHtml": html}})
    _user_errors(d.get("productUpdate"))


def product_images(product_id):
    d = gql("""query($id: ID!) { product(id: $id) { media(first: 30) { nodes { ... on MediaImage { id alt } } } } }""",
            {"id": product_id})
    return [n for n in ((d.get("product") or {}).get("media") or {}).get("nodes") or [] if n.get("id")]


def set_alts(items):
    """items: [{"id": MediaImage gid, "alt": "..."}], at most 25 per call."""
    for i in range(0, len(items), 25):
        d = gql("""mutation($files: [FileUpdateInput!]!) { fileUpdate(files: $files) { files { id } userErrors { field message } } }""",
                {"files": [{"id": x["id"], "alt": x["alt"]} for x in items[i:i + 25]]})
        _user_errors(d.get("fileUpdate"))


def gid(kind, num):
    return f"gid://shopify/{kind}/{num}"


def missing_alt_text(max_pages=20):
    """Facts from Shopify itself: active products whose images lack alt text.
    Returns {"checked": n, "missing": [{"title", "stock", "images", "noAlt"}]}."""
    q = """query($after: String) { products(first: 100, after: $after, query: "status:active") {
      nodes { title totalInventory media(first: 30) { nodes { ... on MediaImage { alt } } } }
      pageInfo { hasNextPage endCursor } } }"""
    after, checked, missing = None, 0, []
    for _ in range(max_pages):
        d = gql(q, {"after": after})["products"]
        for n in d["nodes"]:
            checked += 1
            alts = [m.get("alt") for m in n["media"]["nodes"] if m and "alt" in m]
            bad = [a for a in alts if not (a or "").strip()]
            if bad:
                missing.append({"title": n["title"], "stock": n.get("totalInventory") or 0,
                                "images": len(alts), "noAlt": len(bad)})
        if not d["pageInfo"]["hasNextPage"]:
            break
        after = d["pageInfo"]["endCursor"]
    return {"checked": checked, "missing": missing}
