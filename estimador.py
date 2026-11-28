"""
Estimación de precio por comparables (regla de config/parametros.yaml del reto).
Comparable = misma zona + mismo estado canónico + área dentro de ±30 % + precio/m² válido.
"""
import statistics
import unicodedata

import pandas as pd

PARAMS = {
    "tolerancia_area": 0.30,
    "rango_precio_m2": (1_000_000, 20_000_000),
    "tipos_precio": {"pedido", "cierre"},
    "claves_sin_id": ["zona", "area_m2", "precio"],
    "estados": {
        "remodelado": ["remodelado", "remodelada"],
        "habitable": ["habitable por remodelar", "vivir", "ok"],
        "por_remodelar": ["sin remodelar", "sin remodelar (obra negra)", "remodelar", "reformar"],
    },
    "confianza": {"alta": (5, 0.15), "media": (3, 0.25)},
}

ZONAS = {
    "buenos_aires_el_salvador": "Buenos Aires – El Salvador (Medellín)",
    "castellana_laureles": "La Castellana – Laureles (Medellín)",
    "ditaires_itagui": "Ditaires (Itagüí)",
}
ESTADOS = {"remodelado": "Remodelado", "habitable": "Habitable", "por_remodelar": "Por remodelar"}


def _norm(texto):
    if texto is None or (isinstance(texto, float) and pd.isna(texto)):
        return ""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return " ".join(t.replace("?", " ").lower().split())


def estado_canonico(texto):
    limpio = _norm(texto)
    for canon, variantes in PARAMS["estados"].items():
        if limpio in (_norm(v) for v in variantes):
            return canon
    return "sin_clasificar"


def _num(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def preparar_anuncios(df: pd.DataFrame) -> pd.DataFrame:
    """Deduplica, calcula precio/m², normaliza estado y marca el motivo de invalidez."""
    filas, por_id, por_clave = [], {}, {}
    for r in df.to_dict("records"):
        r["area_m2"], r["precio"] = _num(r.get("area_m2")), _num(r.get("precio"))
        idv = r.get("id_anuncio")
        idv = None if idv is None or (isinstance(idv, float) and pd.isna(idv)) or str(idv).strip() == "" else str(idv)
        clave = tuple(r.get(c) for c in PARAMS["claves_sin_id"])
        clave = None if any(v is None or (isinstance(v, float) and pd.isna(v)) for v in clave) else clave
        destino = por_id.get(idv) if idv else None
        if destino is None and clave is not None:
            destino = por_clave.get(clave)
        if destino is None:
            destino = {**r, "id_anuncio": idv, "origenes": [], "ids": []}
            filas.append(destino)
        destino["origenes"].append(r.get("origen"))
        if idv and idv not in destino["ids"]:
            destino["ids"].append(idv)
        if idv:
            por_id.setdefault(idv, destino)
        if clave is not None:
            por_clave.setdefault(clave, destino)

    out = pd.DataFrame(filas)
    out["precio_m2"] = out["precio"] / out["area_m2"]
    out["estado_canonico"] = out["estado"].apply(estado_canonico)
    lo, hi = PARAMS["rango_precio_m2"]

    def motivo(r):
        if pd.isna(r["area_m2"]):
            return "sin_area"
        if pd.isna(r["precio"]):
            return "sin_precio"
        if not lo <= r["precio_m2"] <= hi:
            return "precio_m2_fuera_de_rango"
        if r["estado_canonico"] == "sin_clasificar":
            return "estado_sin_clasificar"
        tp = r.get("tipo_precio", "pedido")
        if _norm(tp) not in PARAMS["tipos_precio"]:
            return "tipo_precio_no_aceptado"
        return None

    out["motivo_invalido"] = out.apply(motivo, axis=1)
    return out


def comparables(anuncios, zona, estado, area, excluir_origen=None, excluir_id=None):
    tol = PARAMS["tolerancia_area"]
    m = (
        anuncios["motivo_invalido"].isna()
        & (anuncios["zona"] == zona)
        & (anuncios["estado_canonico"] == estado)
        & ((anuncios["area_m2"] - area).abs() <= tol * area)
    )
    if excluir_origen or excluir_id:
        m &= ~anuncios.apply(lambda r: (excluir_origen in r["origenes"]) or (excluir_id in r["ids"]), axis=1)
    return anuncios[m].sort_values("precio_m2")


def estimar(anuncios, zona, estado, area, **excl):
    comp = comparables(anuncios, zona, estado, area, **excl)
    v = comp["precio_m2"].tolist()
    n = len(v)
    res = {"n": n, "comparables": comp}
    if n == 0:
        res.update(nivel="sin datos", motivo="No hay anuncios comparables con esos datos.")
        return res
    prom = statistics.mean(v)
    desv = statistics.stdev(v) if n >= 2 else None
    cv = desv / prom if desv is not None else None
    res.update(
        promedio_m2=round(prom), mediana_m2=round(statistics.median(v)),
        minimo_m2=round(min(v)), maximo_m2=round(max(v)),
        desviacion_m2=round(desv) if desv is not None else None,
        coef_variacion=round(cv, 4) if cv is not None else None,
        precio_estimado=round(prom * area), precio_mediana=round(statistics.median(v) * area),
        precio_min=round(min(v) * area), precio_max=round(max(v) * area),
    )
    nivel = "baja"
    for nombre, (nmin, cvmax) in PARAMS["confianza"].items():
        if n >= nmin and cv is not None and cv <= cvmax:
            nivel = nombre
            break
    res["nivel"] = nivel
    cv_txt = f"{cv:.1%}" if cv is not None else "sin dato"
    res["motivo"] = f"{n} comparables con coeficiente de variación de {cv_txt}."
    return res


# ---------------------------------------------------------------------------
# Estimación flexible: para cualquier usuario, sin dirección.
# Base: área ±30 % (+ zona y estado si se eligen). Luego se aplican las
# comodidades; si quedan menos de MIN_COMPARABLES se relajan en este orden:
# parqueaderos → baños → habitaciones.
# ---------------------------------------------------------------------------
MIN_COMPARABLES = 3


def _entero(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def estimar_flexible(anuncios, area, zona=None, estado=None,
                     habitaciones=None, banos=None, parqueaderos=None):
    tol = PARAMS["tolerancia_area"]
    a = anuncios[anuncios["motivo_invalido"].isna()].copy()
    a = a[(a["area_m2"] - area).abs() <= tol * area]
    if zona:
        a = a[a["zona"] == zona]
    if estado:
        a = a[a["estado_canonico"] == estado]
    for col in ["habitaciones", "banos", "parqueadero"]:
        a[col + "_n"] = a[col].apply(_entero)

    filtros = [("habitaciones", "habitaciones_n", habitaciones),
               ("baños", "banos_n", banos),
               ("parqueaderos", "parqueadero_n", parqueaderos)]
    filtros = [f for f in filtros if f[2] is not None]

    aplicados, omitidos = list(filtros), []
    while True:
        sel = a
        for _, col, val in aplicados:
            sel = sel[sel[col] == val]
        if len(sel) >= MIN_COMPARABLES or not aplicados:
            break
        omitidos.insert(0, aplicados.pop()[0])

    v = sel["precio_m2"].tolist()
    n = len(v)
    res = {"n": n, "comparables": sel.sort_values("precio_m2"),
           "criterios_aplicados": [f[0] for f in aplicados], "criterios_omitidos": omitidos}
    if n == 0:
        res.update(nivel="sin datos", motivo="No hay anuncios con esas características.")
        return res
    prom = statistics.mean(v)
    desv = statistics.stdev(v) if n >= 2 else None
    cv = desv / prom if desv is not None else None
    res.update(
        promedio_m2=round(prom), mediana_m2=round(statistics.median(v)),
        precio_estimado=round(prom * area), precio_mediana=round(statistics.median(v) * area),
        precio_min=round(min(v) * area), precio_max=round(max(v) * area),
        coef_variacion=round(cv, 4) if cv is not None else None,
    )
    nivel = "baja"
    for nombre, (nmin, cvmax) in PARAMS["confianza"].items():
        if n >= nmin and cv is not None and cv <= cvmax:
            nivel = nombre
            break
    res["nivel"] = nivel
    res["motivo"] = f"{n} comparables con coeficiente de variación de " + (f"{cv:.1%}." if cv is not None else "sin dato.")
    return res
