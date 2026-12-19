import re
from decimal import Decimal
from hashlib import sha256


MIN_KW = 1200
RATES = {"USD": Decimal("1.00"), "EUR": Decimal("1.10")}
NUMBER = r"(?:[1-9]\d{0,2}(?:\.\d{3})+|[1-9]\d*)"
SCHEMA = {
    "Proveedor": r"(?P<supplier>[\w .-]+)",
    "Potencia": rf"(?P<power>{NUMBER}) (?P<unit>kW|kVA) (?P<rating>COP|PRP|ESP)",
    "Precio": rf"(?P<currency>USD|EUR) (?P<amount>{NUMBER})",
    "Entrega": r"(?P<days>[1-9]\d*) días",
    "Garantía": r"(?P<months>[1-9]\d*) meses",
}


def extract(path, raw):
    fields = {}
    for n, line in enumerate(raw.decode("utf-8-sig").splitlines(), 1):
        label, _, value = line.partition(":")
        if label.strip() not in SCHEMA:
            continue
        match = re.fullmatch(SCHEMA[label.strip()], value.strip())
        if not match or fields.keys() & match.groupdict().keys():
            raise ValueError(f"{path.name}:{n}: {label} inválido o repetido")
        for key, val in match.groupdict().items():
            if key in {"power", "amount", "days", "months"}:
                val = int(val.replace(".", ""))
            fields[key] = dict(value=val, file=path.name, line=n, fragment=line)
    missing = {"supplier", "amount", "days"} - fields.keys()
    if missing:
        raise ValueError(f"{path.name}: faltan campos obligatorios: {sorted(missing)}")
    for field in fields.values():
        field["supplier"] = fields["supplier"]["value"]
    return fields


def evaluate(files):
    rows, events, seen = [], [], {}
    for path in sorted(files):
        if not re.fullmatch(r"[A-Za-z0-9_-]+\.txt", path.name) or path.is_symlink():
            raise ValueError(f"Archivo no admitido: {path.name}")
        raw = path.read_bytes()
        fields = extract(path, raw)
        values = {key: field["value"] for key, field in fields.items()}
        row = dict(id=path.stem, sha256=sha256(raw).hexdigest(), fields=fields)
        rows.append(row)

        def log(rule, reason, result):
            events.append(dict(id=path.stem, rule=rule, reason=reason, result=result))

        log("extract", "Campos validados; evidencia en fields", list(fields))
        if raw in seen:
            row.update(status="duplicada", duplicate_of=seen[raw])
            log("deduplicate", "Contenido idéntico byte por byte", row["duplicate_of"])
            continue
        seen[raw] = path.stem
        log("deduplicate", "Primera aparición del contenido", "activa")
        currency = values["currency"]
        rate = RATES[currency]
        row["price"] = dict(currency=currency, amount=values["amount"], rate=str(rate),
                            usd=str(values["amount"] * rate))
        log("normalize", "USD por unidad original; tasa fija ficticia", row["price"])
        kw = values.get("power") if (values.get("unit"), values.get("rating")) == ("kW", "COP") else None
        missing = []
        if kw is None:
            missing.append("kW COP")
        if "months" not in values:
            missing.append("garantía")
        log("missing", "Verificación de potencia continua y garantía explícitas", missing)
        if kw is None:
            status = "pendiente"
            reason = "No declara kW COP. No se convierten unidades ni regímenes ISO 8528."
        else:
            status = "comparable" if kw >= MIN_KW else "insuficiente"
            reason = f"{kw} kW COP declarados frente al mínimo de {MIN_KW} kW COP."
        row.update(kw_cop=kw, missing=missing, status=status, reason=reason)
        log("eligibility", reason, status)
        questions = []
        if kw is None:
            questions.append("¿Cuál es la potencia continua en kW COP según ISO 8528? Adjuntar ficha técnica.")
        if "months" not in values:
            questions.append("¿Qué plazo de garantía en meses y qué cobertura ofrecen?")
        if questions:
            row["draft"] = "\n".join([
                f"Asunto: Consulta sobre oferta {path.stem} — grupo electrógeno",
                "", f"Estimado equipo de {values['supplier']}:",
                "Para completar la evaluación, agradeceremos confirmar:",
                *("- " + q for q in questions), "", "Gracias,", "Compras · Orinoco Energy Solutions",
            ])
        log("draft", "Consulta solo por faltantes; sin envío", "requiere confirmación" if questions else "no aplica")

    if not rows:
        raise ValueError("No hay cotizaciones .txt")
    eligible = sorted((r for r in rows if r["status"] == "comparable"),
                      key=lambda r: Decimal(r["price"]["usd"]))
    order = [r["id"] for r in eligible]
    events.append(dict(id=None, rule="ranking", reason="Solo comparables por USD ascendente; no adjudica", result=order))
    return dict(min_kw_cop=MIN_KW, ranking=order, quotes=rows), events
