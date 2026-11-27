"""Genera actividad.svg: el último año de contribuciones en GitHub como gráfico de área.

Se ejecuta en GitHub Actions cada día. Lee el calendario de contribuciones con la API
GraphQL (GITHUB_TOKEN) y dibuja un SVG sin dependencias, con tema claro y oscuro.

Uso local con datos de prueba:  python scripts/grafico_actividad.py --demo
"""

import json
import os
import random
import sys
import urllib.request
from datetime import date, timedelta

USUARIO = os.environ.get("USERNAME", "henry94bt")
SALIDA = os.environ.get("SALIDA", "actividad.svg")

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
DIAS = ["domingos", "lunes", "martes", "miércoles", "jueves", "viernes", "sábados"]

CONSULTA = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount weekday } }
      }
    }
  }
}
"""


def leer_calendario():
    token = os.environ["GITHUB_TOKEN"]
    cuerpo = json.dumps({"query": CONSULTA, "variables": {"login": USUARIO}}).encode()
    peticion = urllib.request.Request(
        "https://api.github.com/graphql",
        data=cuerpo,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(peticion) as r:
        datos = json.load(r)
    cal = datos["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    dias = [d for semana in cal["weeks"] for d in semana["contributionDays"]]
    return [(date.fromisoformat(d["date"]), d["contributionCount"], d["weekday"]) for d in dias]


def calendario_demo():
    hoy = date.today()
    inicio = hoy - timedelta(days=364)
    dias = []
    for i in range(365):
        dia = inicio + timedelta(days=i)
        n = 0
        if random.random() < 0.3 + 0.4 * (i / 365):
            n = random.choice([1, 1, 2, 3, 5, 8])
        dias.append((dia, n, (dia.weekday() + 1) % 7))
    return dias


def metricas(dias):
    total = sum(n for _, n, _ in dias)
    activos = sum(1 for _, n, _ in dias if n > 0)

    racha = mejor_racha = 0
    for _, n, _ in dias:
        racha = racha + 1 if n > 0 else 0
        mejor_racha = max(mejor_racha, racha)

    por_dia = [0] * 7
    for _, n, wd in dias:
        por_dia[wd] += n
    dia_top = DIAS[max(range(7), key=lambda i: por_dia[i])] if total else "—"

    por_mes = {}
    for d, n, _ in dias:
        clave = (d.year, d.month)
        por_mes[clave] = por_mes.get(clave, 0) + n
    (anio, mes), _ = max(por_mes.items(), key=lambda kv: kv[1])
    mes_top = f"{MESES[mes - 1]} {anio}" if total else "—"

    return {
        "total": total,
        "activos": activos,
        "racha": mejor_racha,
        "dia_top": dia_top,
        "mes_top": mes_top,
    }


def semanas(dias):
    """Agrupa en bloques de 7 días contados desde hoy hacia atrás, para que la última
    semana esté completa y la curva no caiga al final sin motivo."""
    bloques = []
    fin = len(dias)
    while fin > 0:
        trozo = dias[max(0, fin - 7):fin]
        if len(trozo) == 7:
            bloques.append((trozo[0][0], sum(n for _, n, _ in trozo)))
        fin -= 7
    return bloques[::-1]


def curva_suave(puntos, y_min, y_max):
    """Trayecto con curvas cúbicas (Catmull-Rom) a partir de una lista de (x, y)."""
    if len(puntos) < 2:
        return ""
    d = f"M{puntos[0][0]:.1f},{puntos[0][1]:.1f}"
    for i in range(len(puntos) - 1):
        p0 = puntos[i - 1] if i > 0 else puntos[i]
        p1, p2 = puntos[i], puntos[i + 1]
        p3 = puntos[i + 2] if i + 2 < len(puntos) else p2
        def acotar(y):
            return min(max(y, y_min), y_max)
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, acotar(p1[1] + (p2[1] - p0[1]) / 6))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, acotar(p2[1] - (p3[1] - p1[1]) / 6))
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def dibujar(dias):
    m = metricas(dias)
    bloques = semanas(dias)

    W, H = 880, 316
    x0, x1 = 36, W - 36
    y_top, y_base = 156, 268
    maximo = max((n for _, n in bloques), default=0) or 1

    paso = (x1 - x0) / max(len(bloques) - 1, 1)
    puntos = [(x0 + i * paso, y_base - (n / maximo) * (y_base - y_top)) for i, (_, n) in enumerate(bloques)]
    linea = curva_suave(puntos, y_top, y_base)
    area = f"{linea} L{x1:.1f},{y_base} L{x0},{y_base} Z"

    i_max = max(range(len(bloques)), key=lambda i: bloques[i][1])
    px, py = puntos[i_max]
    pico_txt = f"{bloques[i_max][1]} en una semana"
    ancla = "end" if px > W - 160 else ("start" if px < 160 else "middle")

    etiquetas = []
    mes_visto = None
    for i, (inicio, _) in enumerate(bloques):
        if inicio.month != mes_visto:
            mes_visto = inicio.month
            if i > 0 or inicio.day <= 7:
                x = x0 + i * paso
                etiquetas.append(f'<text x="{x:.1f}" y="{y_base + 22}" class="eje">{MESES[inicio.month - 1]}</text>')

    rejilla = "".join(
        f'<line x1="{x0}" x2="{x1}" y1="{y_base - f * (y_base - y_top):.1f}" y2="{y_base - f * (y_base - y_top):.1f}" class="rejilla"/>'
        for f in (0.5, 1.0)
    )

    desde = dias[0][0]
    hasta = dias[-1][0]
    rango = f"{desde.day} {MESES[desde.month - 1]} {desde.year} – {hasta.day} {MESES[hasta.month - 1]} {hasta.year}"

    kpis = [
        (f"{m['total']}", "contribuciones"),
        (f"{m['activos']}", "días activos"),
        (f"{m['racha']}", "días de racha máx."),
        (m["mes_top"], "mes más activo"),
    ]
    kpi_svg = ""
    kx = 36
    ancho_kpi = (W - 72) / len(kpis)
    for valor, texto in kpis:
        kpi_svg += (
            f'<text x="{kx:.1f}" y="86" class="valor">{valor}</text>'
            f'<text x="{kx:.1f}" y="106" class="etiqueta">{texto}</text>'
        )
        kx += ancho_kpi

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="Actividad en GitHub: {m['total']} contribuciones en el último año">
<style>
  .fondo {{ fill: #ffffff; stroke: #d0d7de; }}
  .titulo {{ font: 600 17px 'Segoe UI', Ubuntu, 'Helvetica Neue', sans-serif; fill: #0b1d2e; }}
  .sub {{ font: 400 12px 'Segoe UI', Ubuntu, sans-serif; fill: #6b7c8a; }}
  .valor {{ font: 700 26px 'Segoe UI', Ubuntu, sans-serif; fill: #12405a; }}
  .etiqueta {{ font: 400 12px 'Segoe UI', Ubuntu, sans-serif; fill: #6b7c8a; }}
  .eje {{ font: 400 11px 'Segoe UI', Ubuntu, sans-serif; fill: #8b98a5; }}
  .rejilla {{ stroke: #e8eef2; stroke-dasharray: 3 4; }}
  .base {{ stroke: #d0d7de; }}
  .linea {{ fill: none; stroke: #1f7a8c; stroke-width: 2.5; stroke-linecap: round;
           stroke-dasharray: 3000; stroke-dashoffset: 3000; animation: trazo 2.2s ease-out forwards; }}
  .area {{ opacity: 0; animation: aparece 1.2s ease-out 0.9s forwards; }}
  .pico {{ fill: #f4a259; stroke: #ffffff; stroke-width: 2; opacity: 0; animation: aparece .4s ease-out 2s forwards; }}
  .pico-txt {{ font: 600 12px 'Segoe UI', Ubuntu, sans-serif; fill: #c4772e; opacity: 0; animation: aparece .4s ease-out 2.1s forwards; }}
  .g1 {{ stop-color: #1f7a8c; stop-opacity: .35; }}
  .g2 {{ stop-color: #1f7a8c; stop-opacity: 0; }}
  @keyframes trazo {{ to {{ stroke-dashoffset: 0; }} }}
  @keyframes aparece {{ to {{ opacity: 1; }} }}
  @media (prefers-color-scheme: dark) {{
    .fondo {{ fill: #0d1117; stroke: #30363d; }}
    .titulo {{ fill: #e6edf3; }}
    .valor {{ fill: #a8dadc; }}
    .sub, .etiqueta {{ fill: #8b98a5; }}
    .rejilla {{ stroke: #21262d; }}
    .base {{ stroke: #30363d; }}
    .linea {{ stroke: #4fa3b5; }}
    .g1 {{ stop-color: #4fa3b5; }}
    .g2 {{ stop-color: #4fa3b5; }}
    .pico {{ fill: #f4d6a0; stroke: #0d1117; }}
    .pico-txt {{ fill: #f4d6a0; }}
  }}
</style>
<defs>
  <linearGradient id="relleno" x1="0" y1="0" x2="0" y2="1">
    <stop offset="0%" class="g1"/><stop offset="100%" class="g2"/>
  </linearGradient>
</defs>
<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="10" class="fondo"/>
<text x="36" y="40" class="titulo">Mi año en GitHub</text>
<text x="{W - 36}" y="40" class="sub" text-anchor="end">{rango} · más activo los {m['dia_top']}</text>
{kpi_svg}
{rejilla}
<line x1="{x0}" x2="{x1}" y1="{y_base}" y2="{y_base}" class="base"/>
<path d="{area}" fill="url(#relleno)" class="area"/>
<path d="{linea}" class="linea"/>
<circle cx="{px:.1f}" cy="{py:.1f}" r="5" class="pico"/>
<text x="{px:.1f}" y="{py - 12:.1f}" class="pico-txt" text-anchor="{ancla}">{pico_txt}</text>
{''.join(etiquetas)}
</svg>
"""


if __name__ == "__main__":
    dias = calendario_demo() if "--demo" in sys.argv else leer_calendario()
    with open(SALIDA, "w", encoding="utf-8") as f:
        f.write(dibujar(dias))
    print(f"{SALIDA} generado con {sum(n for _, n, _ in dias)} contribuciones")
