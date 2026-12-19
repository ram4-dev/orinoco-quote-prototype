import argparse
import json
import sys
from decimal import Decimal
from html import escape
from pathlib import Path

from quotes import evaluate


def money(amount):
    return f"{Decimal(amount):,.2f}".translate(str.maketrans(",.", ".,"))


def summary(row):
    fields = {k: f["value"] for k, f in row["fields"].items()}
    price = row["price"]
    power = " ".join(str(fields[k]) for k in ("power", "unit", "rating") if k in fields)
    return [
        row["id"], fields["supplier"], power or "Sin dato",
        f"{price['currency']} {money(price['amount'])}", price["rate"].replace(".", ","),
        money(price["usd"]), f"{fields['days']} días",
        f"{fields['months']} meses" if "months" in fields else "Sin dato",
        row["status"].capitalize(),
    ]


def render(report):
    header = ["ID", "Proveedor", "Potencia", "Original", "Tasa", "USD", "Entrega", "Garantía", "Estado"]
    title = f"Grupo electrógeno · mínimo {report['min_kw_cop']} kW COP"
    order = " → ".join(report["ranking"]) or "Sin ofertas comparables"
    note = "Orden por precio en USD entre ofertas que cumplen la potencia. No implica adjudicación."
    md = [f"# {title}", "", f"**{order}** · {note}", "", " | ".join(header), " | ".join(["---"] * len(header))]
    html = [f"<h1>{title}</h1><strong>{order}</strong><p>{note}</p>"]
    details = []
    for row in report["quotes"]:
        key = row["id"]
        if "duplicate_of" in row:
            details.append(f"{key}: copia exacta de {row['duplicate_of']}. Excluida de la comparación.")
            html.append(f"<p>{escape(details[-1])}</p>")
            continue
        cells = summary(row)
        md.append(" | ".join(cells))
        info = f"{key}: {row['reason']}"
        if row["missing"]:
            info += " Falta confirmar: " + ", ".join(row["missing"]) + "."
        details.append(info)
        html.append(f'<article class="{row["status"]}"><h2>{key} · {escape(cells[1])}</h2><dl>')
        for label, value in zip(header[2:], cells[2:]):
            html.append(f"<div><dt>{label}</dt><dd>{escape(value)}</dd></div>")
        html.append(f"</dl><p>{escape(info)}</p><details><summary>Ver evidencia</summary>")
        for name, field in row["fields"].items():
            html.append(f"<p>{name} · {field['file']}:{field['line']} — {escape(field['fragment'])}</p>")
        html.append("</details>")
        if "draft" in row:
            html.append("<details><summary>Revisar consulta · sin enviar</summary>"
                        f"<pre>{escape(row['draft'])}</pre>Para confirmar localmente: "
                        f"<code>python3 main.py --review {key}</code></details>")
        html.append("</article>")
    details.append("Tasa ficticia por unidad: 1 EUR = 1,10 USD. USD se conserva a 1,00.")
    details.append("Consultas sin enviar. La exportación requiere confirmación humana.")
    md.extend(["", "## Decisiones", "", *("- " + line for line in details), ""])
    html.extend(f"<p>{escape(line)}</p>" for line in details[-2:])
    template = Path(__file__).with_name("review.html").read_text(encoding="utf8")
    return "\n".join(md), template.replace("{{content}}", "\n".join(html))


def generate(source, out):
    report, events = evaluate(source.glob("*.txt"))
    md, html = render(report)
    drafts = out / "drafts"
    drafts.mkdir(parents=True, exist_ok=True)
    for old in drafts.glob("*.txt"):
        old.unlink()
    for row in report["quotes"]:
        if "draft" in row:
            (drafts / f"{row['id']}.txt").write_text(row["draft"] + "\n", encoding="utf8")
    (out / "report.md").write_text(md, encoding="utf8")
    (out / "review.html").write_text(html, encoding="utf8")
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    (out / "decisions.jsonl").write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), encoding="utf8")
    return report


def review(report, key, destination):
    draft = next((r.get("draft") for r in report["quotes"] if r["id"] == key), None)
    if not draft:
        raise ValueError("No existe una consulta pendiente para ese ID")
    print(draft)
    if not sys.stdin.isatty():
        raise ValueError("La confirmación requiere una terminal interactiva")
    if input(f"\nEscribí CONFIRMAR {key} para exportar sin enviar: ") != f"CONFIRMAR {key}":
        print("Cancelado. No se exportó ni envió nada.")
        return
    destination.mkdir(exist_ok=True)
    with (destination / f"{key}.txt").open("x", encoding="utf8") as file:
        file.write(draft + "\n")
    print("Copia confirmada guardada localmente. No se envió nada.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", metavar="ID", help="Revisar y confirmar una copia local")
    args = parser.parse_args()
    try:
        result = generate(Path("data/quotes"), Path("demo"))
        if args.review:
            review(result, args.review, Path("approved"))
        else:
            print("Reporte: demo/report.md · Revisión: demo/review.html")
    except (OSError, ValueError, EOFError) as error:
        parser.exit(1, f"Operación interrumpida: {error}\n")
