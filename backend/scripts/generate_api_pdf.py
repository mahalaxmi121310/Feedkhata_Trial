"""Generate a detailed Feedkhata API PDF for frontend developers from OpenAPI."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import httpx
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

API_URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("/tmp/Feedkhata_API_Documentation.pdf")


def esc(text: Any) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def resolve_ref(openapi: dict, node: Any) -> Any:
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            return node
        cur: Any = openapi
        for part in ref[2:].split("/"):
            cur = cur[part]
        return resolve_ref(openapi, cur)
    return node


def merge_all_of(openapi: dict, schema: dict) -> dict:
    schema = resolve_ref(openapi, schema)
    if not isinstance(schema, dict):
        return {}
    if "allOf" in schema:
        merged: dict[str, Any] = {"properties": {}, "required": []}
        for part in schema["allOf"]:
            part = merge_all_of(openapi, part)
            merged["properties"].update(part.get("properties") or {})
            merged["required"] = list(dict.fromkeys(merged["required"] + (part.get("required") or [])))
            for key in ("type", "title", "description", "enum"):
                if key in part and key not in merged:
                    merged[key] = part[key]
        for key, value in schema.items():
            if key != "allOf":
                if key == "properties":
                    merged["properties"].update(value or {})
                elif key == "required":
                    merged["required"] = list(dict.fromkeys(merged["required"] + (value or [])))
                else:
                    merged[key] = value
        return merged
    return schema


def type_of(openapi: dict, schema: dict | None) -> str:
    if not schema:
        return "-"
    schema = merge_all_of(openapi, schema)
    if "anyOf" in schema or "oneOf" in schema:
        opts = schema.get("anyOf") or schema.get("oneOf") or []
        return " | ".join(type_of(openapi, o) for o in opts)
    if "enum" in schema:
        return f"enum({', '.join(esc(x) for x in schema['enum'])})"
    t = schema.get("type", "object")
    if t == "array":
        return f"array[{type_of(openapi, schema.get('items'))}]"
    fmt = schema.get("format")
    if fmt:
        return f"{t}({fmt})"
    return str(t)


def schema_rows(openapi: dict, schema: dict | None, prefix: str = "") -> list[list[str]]:
    rows: list[list[str]] = []
    if not schema:
        return rows
    schema = merge_all_of(openapi, schema)
    if schema.get("type") == "array":
        rows.append([prefix or "(root)", type_of(openapi, schema), "no", esc(schema.get("description") or "Array")])
        item = resolve_ref(openapi, schema.get("items") or {})
        rows.extend(schema_rows(openapi, item, f"{prefix}[]" if prefix else "[]"))
        return rows
    props = schema.get("properties") or {}
    required = set(schema.get("required") or [])
    if not props and schema.get("type") in (None, "object") and "additionalProperties" in schema:
        rows.append([prefix or "(root)", "object", "no", "Map / additional properties"])
        return rows
    for name, prop in props.items():
        prop = merge_all_of(openapi, prop)
        path = f"{prefix}.{name}" if prefix else name
        req = "yes" if name in required else "no"
        desc = prop.get("description") or prop.get("title") or ""
        extras = []
        if "default" in prop:
            extras.append(f"default={prop['default']}")
        if "minimum" in prop:
            extras.append(f"min={prop['minimum']}")
        if "maximum" in prop:
            extras.append(f"max={prop['maximum']}")
        if "minLength" in prop:
            extras.append(f"minLen={prop['minLength']}")
        if "maxLength" in prop:
            extras.append(f"maxLen={prop['maxLength']}")
        if "pattern" in prop:
            extras.append(f"pattern={prop['pattern']}")
        if extras:
            desc = (desc + " | " if desc else "") + ", ".join(str(x) for x in extras)
        rows.append([path, type_of(openapi, prop), req, esc(desc) or "-"])
        if prop.get("type") == "object" or prop.get("properties") or prop.get("allOf"):
            rows.extend(schema_rows(openapi, prop, path))
        elif prop.get("type") == "array":
            item = resolve_ref(openapi, prop.get("items") or {})
            if isinstance(item, dict) and (item.get("properties") or item.get("allOf") or item.get("$ref")):
                rows.extend(schema_rows(openapi, item, f"{path}[]"))
    return rows


def example_from_schema(openapi: dict, schema: dict | None) -> Any:
    if not schema:
        return None
    schema = merge_all_of(openapi, schema)
    if "example" in schema:
        return schema["example"]
    if "enum" in schema:
        return schema["enum"][0]
    if "anyOf" in schema or "oneOf" in schema:
        for opt in schema.get("anyOf") or schema.get("oneOf") or []:
            val = example_from_schema(openapi, opt)
            if val is not None:
                return val
        return None
    t = schema.get("type")
    if t == "object" or schema.get("properties"):
        out = {}
        for k, v in (schema.get("properties") or {}).items():
            out[k] = example_from_schema(openapi, v)
        return out
    if t == "array":
        item = example_from_schema(openapi, schema.get("items"))
        return [item] if item is not None else []
    if t == "integer":
        return schema.get("default", 1)
    if t == "number":
        return schema.get("default", 0)
    if t == "boolean":
        return schema.get("default", True)
    if schema.get("format") == "uuid":
        return "00000000-0000-0000-0000-000000000001"
    if schema.get("format") == "date":
        return "2026-12-03"
    if schema.get("format") == "email":
        return "owner@example.com"
    if t == "string":
        return schema.get("default", "string")
    if t == "null":
        return None
    return None


def pretty(data: Any) -> str:
    return esc(json.dumps(data, indent=2, ensure_ascii=False))


def param_table(styles, rows: list[list[str]], col_widths):
    data = [["Name", "In/Type", "Required", "Details"]] + [
        [Paragraph(esc(a), styles["tiny"]), Paragraph(esc(b), styles["tiny"]), esc(c), Paragraph(d, styles["tiny"])]
        for a, b, c, d in rows
    ]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1d5db")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table


def field_table(styles, openapi: dict, schema: dict | None, col_widths):
    rows = schema_rows(openapi, schema)
    if not rows:
        return Paragraph("<i>No fields / free-form JSON</i>", styles["body"])
    data = [["Field", "Type", "Required", "Notes"]] + [
        [
            Paragraph(esc(r[0]), styles["tiny"]),
            Paragraph(esc(r[1]), styles["tiny"]),
            r[2],
            Paragraph(r[3], styles["tiny"]),
        ]
        for r in rows
    ]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return table


def main() -> None:
    openapi = httpx.get(f"{API_URL}/openapi.json", timeout=30).json()
    styles_base = getSampleStyleSheet()
    styles = {
        "title": ParagraphStyle("T", parent=styles_base["Title"], fontSize=18, spaceAfter=6, textColor=colors.HexColor("#0f172a")),
        "h1": ParagraphStyle("H1", parent=styles_base["Heading1"], fontSize=13, spaceBefore=10, spaceAfter=5, textColor=colors.HexColor("#0f172a")),
        "h2": ParagraphStyle("H2", parent=styles_base["Heading2"], fontSize=11, spaceBefore=8, spaceAfter=3, textColor=colors.HexColor("#1e293b")),
        "h3": ParagraphStyle("H3", parent=styles_base["Heading3"], fontSize=9.5, spaceBefore=5, spaceAfter=2, textColor=colors.HexColor("#334155")),
        "body": ParagraphStyle("B", parent=styles_base["BodyText"], fontSize=8.5, leading=11, alignment=TA_LEFT),
        "tiny": ParagraphStyle("Tiny", parent=styles_base["BodyText"], fontSize=7.5, leading=9.5),
        "code": ParagraphStyle("C", parent=styles_base["Code"], fontSize=7, leading=9, backColor=colors.HexColor("#f8fafc")),
        "method": ParagraphStyle("M", parent=styles_base["BodyText"], fontSize=9, leading=11, textColor=colors.HexColor("#0f766e")),
    }

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title="Feedkhata API Documentation for Frontend",
        author="Feedkhata Backend",
    )
    story: list[Any] = []
    w = doc.width
    col4 = [w * 0.28, w * 0.27, w * 0.12, w * 0.33]

    # Cover / conventions
    story.append(Paragraph("Feedkhata API Documentation", styles["title"]))
    story.append(Paragraph("Frontend integration guide (Spec v1.0)", styles["body"]))
    story.append(Paragraph(f"API version: {esc(openapi.get('info', {}).get('version', '1.0.0'))}", styles["body"]))
    story.append(Spacer(1, 6))
    story.append(Paragraph("1. Conventions", styles["h1"]))
    story.append(
        Paragraph(
            "<b>Base URL:</b> <font face='Courier'>http://&lt;host&gt;:8000/api/v1</font><br/>"
            "<b>Auth:</b> <font face='Courier'>Authorization: Bearer &lt;access_token&gt;</font><br/>"
            "<b>Content-Type:</b> <font face='Courier'>application/json</font> (except login form)<br/>"
            "<b>Dates:</b> <font face='Courier'>YYYY-MM-DD</font> &nbsp; <b>Timestamps:</b> UTC ISO-8601<br/>"
            "<b>IDs:</b> UUID strings &nbsp; <b>Money:</b> number, 2 decimals &nbsp; <b>Qty:</b> number, up to 3 decimals<br/>"
            "<b>Pagination:</b> <font face='Courier'>?page=1&amp;limit=20</font> with <font face='Courier'>meta.total</font><br/>"
            "<b>Idempotency:</b> header <font face='Courier'>Idempotency-Key</font> on sales, purchases, payments",
            styles["body"],
        )
    )
    story.append(Paragraph("Response envelopes", styles["h2"]))
    story.append(
        Paragraph(
            "<b>Success</b><br/><font face='Courier'>{ \"success\": true, \"data\": { ... }, \"meta\": { \"page\": 1, \"limit\": 20, \"total\": 135 } }</font>",
            styles["body"],
        )
    )
    story.append(
        Paragraph(
            "<b>Error</b><br/><font face='Courier'>{ \"success\": false, \"error\": { \"code\": \"INSUFFICIENT_STOCK\", \"message\": \"...\", \"details\": [ { \"field\": \"items[0].qty\", \"available\": 50 } ] } }</font>",
            styles["body"],
        )
    )
    story.append(Paragraph("Auth flow for Flutter / web", styles["h2"]))
    story.append(
        Paragraph(
            "1. <font face='Courier'>POST /auth/login</font> with form fields <b>username</b>=email, <b>password</b>=password<br/>"
            "2. Store <b>access_token</b> + <b>refresh_token</b><br/>"
            "3. Send Bearer access token on every protected call<br/>"
            "4. On 401: <font face='Courier'>POST /auth/refresh</font> with JSON <font face='Courier'>{ \"refresh_token\": \"...\" }</font>, retry once<br/>"
            "5. Logout: <font face='Courier'>POST /auth/logout</font> with refresh token body (Bearer required)<br/>"
            "<b>Demo credentials:</b> owner@example.com / Feedkhata@123",
            styles["body"],
        )
    )
    story.append(Paragraph("Error codes", styles["h2"]))
    story.append(
        Paragraph(
            "VALIDATION_ERROR, UNAUTHORIZED, FORBIDDEN, NOT_FOUND, INSUFFICIENT_STOCK, BATCH_ALREADY_SOLD, "
            "CREDIT_REQUIRES_CUSTOMER, PAYMENT_EXCEEDS_DUE, CANNOT_DELETE_NONZERO_BALANCE, DUPLICATE_REQUEST, INTERNAL_ERROR",
            styles["body"],
        )
    )

    # Endpoint index
    story.append(Paragraph("2. Endpoint index", styles["h1"]))
    paths = openapi.get("paths", {})
    tagged: dict[str, list[tuple[str, str, dict]]] = {}
    for path, methods in sorted(paths.items()):
        for method, meta in methods.items():
            if method.startswith("x-") or not isinstance(meta, dict):
                continue
            tag = (meta.get("tags") or ["Other"])[0]
            tagged.setdefault(tag, []).append((method.upper(), path, meta))
    index_rows = [["Tag", "Method", "Path", "Summary"]]
    for tag, ops in tagged.items():
        for method, path, meta in ops:
            index_rows.append(
                [
                    Paragraph(esc(tag), styles["tiny"]),
                    method,
                    Paragraph(esc(path), styles["tiny"]),
                    Paragraph(esc(meta.get("summary") or meta.get("operationId") or ""), styles["tiny"]),
                ]
            )
    index = Table(index_rows, colWidths=[w * 0.18, w * 0.12, w * 0.40, w * 0.30], repeatRows=1)
    index.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 7),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ]
        )
    )
    story.append(index)
    story.append(PageBreak())

    # Detailed endpoints
    story.append(Paragraph("3. Detailed endpoints", styles["h1"]))
    security_schemes = openapi.get("components", {}).get("securitySchemes", {})

    for tag, ops in tagged.items():
        story.append(Paragraph(esc(tag), styles["h2"]))
        for method, path, meta in ops:
            block: list[Any] = []
            block.append(Paragraph(f"<b>{esc(method)}</b>  <font face='Courier'>{esc(path)}</font>", styles["method"]))
            if meta.get("summary") or meta.get("description"):
                block.append(Paragraph(esc(meta.get("summary") or meta.get("description")), styles["body"]))
            if meta.get("operationId"):
                block.append(Paragraph(f"operationId: <font face='Courier'>{esc(meta['operationId'])}</font>", styles["tiny"]))

            # Auth
            sec = meta.get("security", openapi.get("security"))
            if sec == []:
                block.append(Paragraph("<b>Auth:</b> not required", styles["body"]))
            else:
                block.append(Paragraph("<b>Auth:</b> Bearer access token required (OAuth2PasswordBearer)", styles["body"]))

            # Parameters
            params = meta.get("parameters") or []
            if params:
                block.append(Paragraph("Parameters", styles["h3"]))
                prow = []
                for p in params:
                    p = resolve_ref(openapi, p)
                    schema = resolve_ref(openapi, p.get("schema") or {})
                    details = type_of(openapi, schema)
                    if p.get("description"):
                        details += f" — {p['description']}"
                    if "default" in schema:
                        details += f" (default={schema['default']})"
                    prow.append(
                        [
                            p.get("name", ""),
                            f"{p.get('in', '')} / {type_of(openapi, schema)}",
                            "yes" if p.get("required") else "no",
                            esc(details),
                        ]
                    )
                block.append(param_table(styles, prow, col4))

            # Request body
            body = meta.get("requestBody")
            if body:
                body = resolve_ref(openapi, body)
                block.append(Paragraph("Request body", styles["h3"]))
                content = body.get("content") or {}
                for ctype, cmeta in content.items():
                    block.append(Paragraph(f"Content-Type: <font face='Courier'>{esc(ctype)}</font>", styles["tiny"]))
                    schema = resolve_ref(openapi, cmeta.get("schema") or {})
                    block.append(field_table(styles, openapi, schema, col4))
                    example = cmeta.get("example")
                    if example is None:
                        example = example_from_schema(openapi, schema)
                    if example is not None:
                        block.append(Paragraph("Example request", styles["h3"]))
                        block.append(Paragraph(f"<font face='Courier'>{pretty(example)}</font>", styles["code"]))

            # Responses
            responses = meta.get("responses") or {}
            if responses:
                block.append(Paragraph("Responses", styles["h3"]))
                for code, rmeta in responses.items():
                    rmeta = resolve_ref(openapi, rmeta)
                    block.append(
                        Paragraph(
                            f"<b>{esc(code)}</b> — {esc(rmeta.get('description') or '')}",
                            styles["body"],
                        )
                    )
                    rcontent = rmeta.get("content") or {}
                    for ctype, cmeta in rcontent.items():
                        schema = resolve_ref(openapi, cmeta.get("schema") or {})
                        # Many endpoints return JSONResponse without schema; still document envelope.
                        if schema:
                            block.append(field_table(styles, openapi, schema, col4))
                            example = example_from_schema(openapi, schema)
                            if example is not None:
                                block.append(Paragraph("Example response shape", styles["tiny"]))
                                block.append(Paragraph(f"<font face='Courier'>{pretty(example)}</font>", styles["code"]))
                        else:
                            block.append(
                                Paragraph(
                                    "Body uses standard envelope <font face='Courier'>{success, data, meta?}</font> "
                                    "or OAuth token fields for login.",
                                    styles["tiny"],
                                )
                            )
            block.append(Spacer(1, 6))
            story.append(KeepTogether(block))

    # Manual payload appendix for frontend (from Spec key payloads)
    story.append(PageBreak())
    story.append(Paragraph("4. Frontend reference payloads", styles["h1"]))
    story.append(Paragraph("These match Spec v1.0 and the running backend.", styles["body"]))

    samples = [
        (
            "POST /sales (and /sales/preview)",
            {
                "customer_id": "uuid-or-null",
                "sale_date": "2026-12-03",
                "items": [{"product_id": "uuid", "qty": 120, "override_rate": None}],
                "discount": 0,
                "payment_mode": "cash",
                "paid_amount": 10000,
                "note": "",
            },
            {
                "success": True,
                "data": {
                    "id": "uuid",
                    "invoice_no": "S-000001",
                    "customer": {"id": "uuid", "name": "Ramesh Patil"},
                    "items": [
                        {
                            "product_id": "uuid",
                            "product_name": "Cattle Feed 50kg",
                            "qty": 120,
                            "line_total": 12400,
                            "allocations": [
                                {"batch_id": "b1", "qty": 100, "rate": 100, "purchase_price_at_sale": 80},
                                {"batch_id": "b2", "qty": 20, "rate": 120, "purchase_price_at_sale": 100},
                            ],
                        }
                    ],
                    "subtotal": 12400,
                    "discount": 0,
                    "total_amount": 12400,
                    "payment_mode": "cash",
                    "paid_amount": 10000,
                    "due_amount": 2400,
                    "profit": 2400,
                },
            },
        ),
        (
            "POST /purchases",
            {
                "supplier_id": "uuid",
                "purchase_date": "2026-12-03",
                "items": [
                    {"product_id": "uuid", "qty": 80, "purchase_price": 100, "selling_price": 120}
                ],
                "payment_mode": "credit",
                "paid_amount": 0,
            },
            {"success": True, "data": {"id": "uuid", "batches": ["... created batches[] ..."]}},
        ),
        (
            "POST /customers/{id}/payments",
            {"amount": 2400, "mode": "upi", "payment_date": "2026-12-03", "note": ""},
            {"success": True, "data": {"id": "uuid", "amount": 2400, "mode": "upi", "customer_due": 0}},
        ),
        (
            "GET /products item",
            None,
            {
                "id": "uuid",
                "name": "Cattle Feed 50kg",
                "brand": "X",
                "unit": "bag",
                "total_stock": 180,
                "low_stock_limit": 20,
                "is_low_stock": False,
                "current_selling_price": 100,
                "next_price": 120,
                "next_price_after_qty": 100,
            },
        ),
        (
            "GET /dashboard",
            None,
            {
                "today_sales": 0,
                "total_dues": 0,
                "low_stock_count": 0,
                "cash_balance": 0,
                "upi_balance": 0,
                "month_profit": 0,
                "stock_value": 0,
                "recent_transactions": [],
                "low_stock_products": [],
            },
        ),
    ]
    for title, req, resp in samples:
        story.append(Paragraph(esc(title), styles["h2"]))
        if req is not None:
            story.append(Paragraph("Request", styles["h3"]))
            story.append(Paragraph(f"<font face='Courier'>{pretty(req)}</font>", styles["code"]))
        story.append(Paragraph("Response data", styles["h3"]))
        story.append(Paragraph(f"<font face='Courier'>{pretty(resp)}</font>", styles["code"]))

    # Components / schemas catalog
    story.append(PageBreak())
    story.append(Paragraph("5. Schema catalog (OpenAPI components)", styles["h1"]))
    schemas = openapi.get("components", {}).get("schemas") or {}
    for name in sorted(schemas):
        schema = resolve_ref(openapi, schemas[name])
        story.append(Paragraph(esc(name), styles["h2"]))
        story.append(field_table(styles, openapi, schema, col4))
        example = example_from_schema(openapi, schema)
        if example is not None:
            story.append(Paragraph(f"<font face='Courier'>{pretty(example)}</font>", styles["code"]))

    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            "Generated from live OpenAPI (<font face='Courier'>/openapi.json</font>). "
            "Also available interactively at <font face='Courier'>/docs</font>.",
            styles["body"],
        )
    )

    doc.build(story)
    print(f"Wrote {OUT}")
    print(json.dumps({"paths": len(paths), "schemas": len(schemas), "tags": list(tagged)}, indent=2))


if __name__ == "__main__":
    main()
