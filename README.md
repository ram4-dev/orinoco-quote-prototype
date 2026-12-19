# Orinoco Energy Solutions · Comparador de cotizaciones

Ejercicio con datos ficticios. Para una solicitud de **al menos 1.200 kW COP**, A es la oferta comparable de menor precio. Cuesta USD 2.000 menos que C, llega 14 días antes y declara 12 meses de garantía. No hay adjudicación automática.

| Oferta | Potencia declarada | USD | Decisión |
| --- | --- | ---: | --- |
| A | 1.200 kW COP | 185.000 | Cumple el mínimo exacto |
| B | 1.500 kVA PRP | 160.000 | Fuera del ranking hasta confirmar kW COP; también falta garantía |
| C | 1.250 kW COP | 187.000 | Comparable; falta garantía. EUR 170.000 × 1,10 |
| A2 | Igual a A | — | Copia exacta, trazada y excluida |

## Ejecución

1. Desde la raíz del repositorio, verificá `python3 --version` (Python 3.10 o superior). Solo usa la biblioteca estándar. Con el código descargado no hace falta conexión, instalación ni claves.
2. Ejecutá `python3 main.py`. Procesa [las cuatro ofertas](data/quotes/) y regenera `demo/`. No guardes documentos propios en `demo/drafts/`: se reemplazan los `.txt` en cada ejecución.
3. Abrí [el reporte](demo/report.md) o el archivo local `demo/review.html` en un navegador. Desplegá **Ver evidencia** para cotejar los campos y **Revisar consulta** para leer cada borrador.
4. Ejecutá `python3 -m unittest -v`. Las pruebas usan directorios temporales y verifican también la reproducción byte a byte de la demo versionada.
5. Opcional: `python3 main.py --review B` (o `C`). Regenera los resultados desde los originales y muestra la vista previa. Solo `CONFIRMAR B` (o `CONFIRMAR C`) en una terminal interactiva crea una copia en `approved/`. Otra respuesta cancela. No sobrescribe una aprobación previa. **No existe transporte de correo**: incluso después de confirmar, cualquier envío sería externo y manual.

## Cómo auditar una decisión

- [report.json](demo/report.json): `quotes[].fields` guarda por campo el valor, proveedor, archivo relativo a `data/quotes/`, línea desde 1 y fragmento literal. `sha256` identifica el contenido. El ID proviene del nombre del archivo. `price`, `kw_cop`, `missing`, `status` y `ranking` son resultados derivados, no citas.
- [decisions.jsonl](demo/decisions.jsonl): cada línea contiene `id`, `rule`, `reason` y `result`. El ID enlaza con la evidencia del JSON; `null` corresponde al ranking global. Por ejemplo, en B se puede seguir `power`, `unit` y `rating` hasta la misma línea y comprobar que `eligibility` devuelve `pendiente`.
- [Consulta B](demo/drafts/B.txt) y [consulta C](demo/drafts/C.txt): vistas previas, no aprobaciones. Los textos también se incluyen en el JSON.

## Diseño y límites

`quotes.py` extrae y evalúa; `main.py` serializa, presenta y controla la confirmación; `review.html` es la plantilla sin dependencias externas. Las reglas son explícitas para no introducir supuestos probabilísticos.

1. Se leen `.txt` UTF-8 por nombre en orden lexicográfico. El primero de cada grupo de bytes idénticos es el original operativo. Una diferencia de espacios o saltos de línea impide deduplicar. A2 conserva evidencia propia, pero no se normaliza, ordena ni consulta de nuevo.
2. Solo se acepta el par **kW + COP** explícito. kVA mide potencia aparente; kW, activa. PRP y COP son regímenes distintos de ISO 8528. Ni un factor de potencia supuesto ni una cifra mayor resuelven ambas diferencias. Una declaración en kW COP inferior al mínimo queda como `insuficiente`. La garantía no es un filtro técnico: su ausencia genera consulta, no se interpreta como cero.
3. Los importes se calculan con `Decimal`. Tasa y USD se serializan como cadenas decimales exactas. La tasa es ficticia y fija; no se consultan mercados. Se ordena por USD, con desempate por orden de archivo. No se equiparan fletes, impuestos ni otras condiciones comerciales.

### Formato y errores

Se admite una oferta por archivo con nombre alfanumérico, guion o guion bajo. Se reconocen etiquetas exactas como `Proveedor: Delta Sur Equipos`, `Precio: USD 185.000`, `Entrega: 21 días`, `Potencia: 1.200 kW COP` y `Garantía: 12 meses`. Números enteros positivos, punto opcional de miles, USD/EUR, kW/kVA, COP/PRP/ESP. El resto de las líneas es contexto, no se interpreta. No es un lector de PDF, OCR ni texto libre.

Sin potencia o garantía se solicita aclaración. Sin proveedor, precio o entrega, ante campos reconocidos repetidos o inválidos, entradas vacías, errores de lectura o escritura, el proceso termina con código no cero. La validación precede a la generación. Si falla la escritura puede haber salidas parciales; corregí el error y regenerá antes de usarlas.

### Seguridad y costos

Solo para archivos locales pequeños y carpetas de confianza. Se rechazan enlaces simbólicos de entrada y se escapa el contenido HTML. No hay credenciales, servicios remotos, telemetría ni ejecución de texto recibido. `approved/` queda fuera de Git. Los reportes contienen fragmentos literales: no incorporar datos reales al repositorio. El log se regenera sin reloj ni identificadores aleatorios; no es un historial inmutable ni una firma. Para producción harían falta permisos, retención, auditoría de aprobaciones y almacenamiento transaccional.

Costo de API por corrida: **USD 0**. Consumo local de CPU, memoria y disco; la deduplicación conserva en memoria los contenidos únicos y el ordenamiento crece como O(n log n) en cantidad de ofertas.
