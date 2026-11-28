"""
Venture One · Interfaz con roles y colores de marca
- Visitante / usuario: consolidado identificado solo por ID (sin dirección) + estimador.
- Administrador: tabla completa con dirección, gráficas extra y estimación por ID.

Los usuarios y contraseñas NO van en el código. Se configuran en
Streamlit Cloud → Settings → Secrets (ver README.md).

Ejecutar localmente:  streamlit run app.py   (con .streamlit/secrets.toml)
"""
import hmac
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from estimador import (ESTADOS, MIN_COMPARABLES, PARAMS, ZONAS, estado_canonico, estimar,
                       estimar_flexible, preparar_anuncios)

BASE = Path(__file__).parent
ARCHIVO = BASE / "data" / "processed" / "base_inmobiliaria_limpia.xlsx"
ANUNCIOS = BASE / "data" / "raw" / "anuncios_muestra.csv"

# ---------------- Colores de marca ----------------
NARANJA = "#F26B1D"
NARANJA_CLARO = "#F9A66C"
AZUL = "#0B2545"
AZUL_MEDIO = "#13315C"
GRIS_TEXTO = "#5B6B80"

st.set_page_config(page_title="Venture One | Inmuebles", page_icon="🏢", layout="wide")

st.markdown(f"""
<style>
.block-container {{ padding-top: 3.6rem; }}
.vo-banner {{
    background: linear-gradient(120deg, {AZUL} 0%, {AZUL_MEDIO} 100%);
    border-radius: 16px; padding: 22px 28px; color: #fff;
    box-shadow: 0 8px 24px rgba(11, 37, 69, .18); border-bottom: 5px solid {NARANJA};
}}
.vo-banner h1 {{ color: #fff; font-size: 1.9rem; margin: 0; padding: 0; }}
.vo-banner p {{ color: #D6DEEA; margin: 6px 0 0 0; font-size: .95rem; }}
.vo-banner .vo-acento {{ color: {NARANJA}; }}
.vo-rol {{
    display: inline-block; margin-top: 10px; padding: 3px 12px; border-radius: 999px;
    font-size: .8rem; font-weight: 600; background: rgba(242, 107, 29, .18); color: {NARANJA_CLARO};
}}
div[data-testid="stMetric"] {{
    background: #FFFFFF; border-radius: 14px; padding: 16px 18px;
    border-left: 5px solid {NARANJA};
    box-shadow: 0 6px 18px rgba(11, 37, 69, .10);
}}
div[data-testid="stMetric"] label p {{ color: {GRIS_TEXTO}; font-weight: 600; }}
div[data-testid="stMetricValue"] {{ color: {AZUL}; font-weight: 700; }}
div[data-testid="stVegaLiteChart"], div[data-testid="stDeckGlJsonChart"],
div[data-testid="stDataFrame"], div[data-testid="stForm"] {{
    background: #FFFFFF; border-radius: 14px; padding: 12px;
    box-shadow: 0 6px 18px rgba(11, 37, 69, .08);
}}
h2, h3 {{ color: {AZUL}; }}
.stTabs [data-baseweb="tab-list"] {{ gap: 6px; }}
.stTabs [data-baseweb="tab"] {{
    background: #FFFFFF; border-radius: 10px 10px 0 0; padding: 8px 18px; font-weight: 600;
}}
.stTabs [aria-selected="true"] {{ color: {NARANJA}; }}
.vo-nota {{ color: {GRIS_TEXTO}; font-size: .85rem; }}
</style>
""", unsafe_allow_html=True)


# ======================= Datos =======================
@st.cache_data
def cargar_datos(ruta: Path) -> pd.DataFrame:
    df = pd.read_excel(ruta)
    df["precio_m2"] = (df["precio"] / df["area_anuncio"]).round(0)
    for col in ["municipio_ubicacion", "barrio_ubicacion", "estado_inmueble"]:
        df[col] = df[col].astype(str).str.strip().str.title()
    df["estado_canonico"] = df["estado_inmueble"].apply(estado_canonico)
    df["estado_grupo"] = df["estado_canonico"].map(ESTADOS).fillna("Sin clasificar")
    return df


@st.cache_data
def cargar_anuncios(ruta: Path) -> pd.DataFrame:
    return preparar_anuncios(pd.read_csv(ruta))


def pesos(valor) -> str:
    return "—" if valor is None or pd.isna(valor) else f"${valor:,.0f}".replace(",", ".")


# ======================= Gráficas (colores de marca) =======================
def grafico_barras(df, categoria, valor, titulo_valor, color=AZUL):
    df = df.copy()
    df["etiqueta"] = df[valor].apply(pesos)
    maximo = float(df[valor].max()) * 1.32  # espacio para la etiqueta
    base = alt.Chart(df).encode(
        y=alt.Y(f"{categoria}:N", sort="-x", title=None,
                axis=alt.Axis(labelColor=AZUL, labelFontSize=12)),
        x=alt.X(f"{valor}:Q", title=titulo_valor, scale=alt.Scale(domain=[0, maximo]),
                axis=alt.Axis(format="$~s", labelColor=GRIS_TEXTO, gridColor="#E6EAF0")),
        tooltip=[alt.Tooltip(f"{categoria}:N", title="Categoría"),
                 alt.Tooltip("etiqueta:N", title=titulo_valor)],
    )
    barras = base.mark_bar(color=color, cornerRadiusEnd=6, size=22)
    etiquetas = base.mark_text(align="left", dx=6, color=NARANJA, fontWeight="bold").encode(
        text="etiqueta:N")
    return (barras + etiquetas).properties(height=max(180, 46 * df[categoria].nunique()))


def grafico_comparables(comp, promedio):
    comp = comp.copy()
    comp["etiqueta"] = comp["precio_m2"].apply(pesos)
    base = alt.Chart(comp).encode(
        x=alt.X("comparable:N", sort=None, title=None, axis=alt.Axis(labelColor=AZUL)),
        y=alt.Y("precio_m2:Q", title="Precio por m²",
                axis=alt.Axis(format="$~s", labelColor=GRIS_TEXTO, gridColor="#E6EAF0")),
        tooltip=[alt.Tooltip("comparable:N", title="Comparable"),
                 alt.Tooltip("barrio:N", title="Barrio"),
                 alt.Tooltip("area_m2:Q", title="Área (m²)"),
                 alt.Tooltip("etiqueta:N", title="Precio por m²")],
    )
    barras = base.mark_bar(color=AZUL, cornerRadiusTopLeft=6, cornerRadiusTopRight=6)
    linea = alt.Chart(pd.DataFrame({"y": [promedio]})).mark_rule(
        color=NARANJA, strokeWidth=3, strokeDash=[6, 4]).encode(y="y:Q")
    texto = alt.Chart(pd.DataFrame({"y": [promedio], "t": [f"Promedio {pesos(promedio)}"]})).mark_text(
        align="left", dx=4, dy=-8, color=NARANJA, fontWeight="bold").encode(
        y="y:Q", text="t:N", x=alt.value(4))
    return (barras + linea + texto).properties(height=300)


def grafico_dona(df, categoria):
    conteo = df[categoria].value_counts().reset_index()
    conteo.columns = ["categoria", "cantidad"]
    return alt.Chart(conteo).mark_arc(innerRadius=60, stroke="#fff").encode(
        theta="cantidad:Q",
        color=alt.Color("categoria:N", title=None,
                        scale=alt.Scale(range=[AZUL, NARANJA, NARANJA_CLARO, AZUL_MEDIO]),
                        legend=alt.Legend(orient="bottom", labelColor=AZUL)),
        tooltip=[alt.Tooltip("categoria:N", title="Origen"), alt.Tooltip("cantidad:Q", title="Inmuebles")],
    ).properties(height=260)


# ======================= Roles y sesión =======================
def usuarios_configurados() -> dict:
    try:
        return {k: dict(v) for k, v in st.secrets["usuarios"].items()}
    except Exception:
        return {}


def autenticar(usuario: str, contrasena: str):
    """Devuelve el rol ('admin' o 'usuario') si las credenciales son válidas; si no, None."""
    usuarios = usuarios_configurados()
    datos = usuarios.get(usuario.strip())
    if not datos:
        return None
    if hmac.compare_digest(contrasena, str(datos.get("contrasena", ""))):
        rol = str(datos.get("rol", "usuario")).lower()
        return "admin" if rol == "admin" else "usuario"
    return None


def zona_de_sesion():
    rol = st.session_state.get("rol")
    if rol:
        etiqueta = "Administrador" if rol == "admin" else "Usuario"
        st.markdown(f"**{st.session_state.get('nombre', '')}** · {etiqueta}")
        if st.button("Cerrar sesión", width="stretch"):
            for k in ("rol", "nombre"):
                st.session_state.pop(k, None)
            st.rerun()
        return

    with st.popover("🔐 Ingresar", width="stretch"):
        st.markdown("**Iniciar sesión**")
        if not usuarios_configurados():
            st.warning("El acceso aún no está configurado. Agrega los usuarios en "
                       "Settings → Secrets de Streamlit Cloud.")
            return
        with st.form("login"):
            usuario = st.text_input("Usuario")
            contrasena = st.text_input("Contraseña", type="password")
            entrar = st.form_submit_button("Ingresar", type="primary", width="stretch")
        if entrar:
            rol = autenticar(usuario, contrasena)
            if rol:
                st.session_state["rol"] = rol
                st.session_state["nombre"] = usuario.strip()
                st.rerun()
            else:
                st.error("Usuario o contraseña incorrectos.")


# ======================= Vista consolidado =======================
COLUMNAS_USUARIO = {
    "id_inmueble": "ID", "municipio_ubicacion": "Municipio", "barrio_ubicacion": "Barrio",
    "estado_grupo": "Estado", "area_anuncio": "Área (m²)", "precio": "Precio",
    "precio_m2": "Precio por m²", "habitaciones": "Habitaciones", "banos": "Baños",
    "parqueadero": "Parqueaderos", "fuente": "Fuente",
}
COLUMNAS_ADMIN = {
    **COLUMNAS_USUARIO,
    "estado_inmueble": "Estado (texto original)",
    "direccion_referencial": "Dirección",
    "fuente_direccion": "Origen de la dirección",
    "lat": "Latitud", "lon": "Longitud",
}


def vista_consolidado(es_admin: bool):
    if not ARCHIVO.exists():
        st.error(f"No se encontró el archivo de datos: {ARCHIVO.name}.")
        return
    df = cargar_datos(ARCHIVO)

    f1, f2, f3 = st.columns(3)
    municipios = f1.multiselect("Municipio", sorted(df["municipio_ubicacion"].unique()),
                                default=sorted(df["municipio_ubicacion"].unique()))
    datos = df[df["municipio_ubicacion"].isin(municipios)]
    barrios = f2.multiselect("Barrio", sorted(datos["barrio_ubicacion"].unique()),
                             default=sorted(datos["barrio_ubicacion"].unique()))
    datos = datos[datos["barrio_ubicacion"].isin(barrios)]
    estados = f3.multiselect("Estado", sorted(datos["estado_grupo"].unique()),
                             default=sorted(datos["estado_grupo"].unique()))
    datos = datos[datos["estado_grupo"].isin(estados)]

    if datos.empty:
        st.warning("No hay inmuebles con esos filtros.")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Inmuebles", len(datos))
    c2.metric("Precio promedio", pesos(datos["precio"].mean()))
    c3.metric("Precio promedio por m²", pesos(datos["precio_m2"].mean()))
    c4.metric("Sin dirección original", int(datos["direccion"].isna().sum()))

    col_mapa, col_graf = st.columns(2)
    with col_mapa:
        st.subheader("Ubicación")
        puntos = datos[datos["coordenadas_validas"]][["lat", "lon"]]
        st.map(puntos, zoom=12, color=NARANJA, size=60)
    with col_graf:
        st.subheader("Precio por m² por barrio")
        por_barrio = datos.groupby("barrio_ubicacion", as_index=False)["precio_m2"].mean()
        st.altair_chart(grafico_barras(por_barrio, "barrio_ubicacion", "precio_m2",
                                       "Precio promedio por m²"), width="stretch")

    if es_admin:
        g1, g2 = st.columns(2)
        with g1:
            st.subheader("Precio por m² por estado")
            por_estado = datos.groupby("estado_grupo", as_index=False)["precio_m2"].mean()
            st.altair_chart(grafico_barras(por_estado, "estado_grupo", "precio_m2",
                                           "Precio promedio por m²", color=NARANJA), width="stretch")
        with g2:
            st.subheader("Origen de la dirección")
            st.altair_chart(grafico_dona(datos, "fuente_direccion"), width="stretch")

    st.subheader("Detalle por inmueble")
    columnas = COLUMNAS_ADMIN if es_admin else COLUMNAS_USUARIO
    tabla = datos[[c for c in columnas if c in datos.columns]].rename(columns=columnas)
    for col in ["Precio", "Precio por m²"]:
        tabla[col] = tabla[col].apply(pesos)
    st.dataframe(tabla, width="stretch", hide_index=True)
    if not es_admin:
        st.markdown('<p class="vo-nota">🔒 La dirección de cada predio solo es visible para el '
                    'administrador. Cada propiedad se identifica por su ID.</p>', unsafe_allow_html=True)


# ======================= Estimadores =======================
def mostrar_resultado(r):
    colores = {"alta": "🟢", "media": "🟡", "baja": "🔴"}
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Precio estimado", pesos(r["precio_estimado"]),
              help="Precio promedio por m² de los comparables × área del inmueble.")
    m2.metric("Precio promedio por m²", pesos(r["promedio_m2"]))
    m3.metric("Comparables encontrados", r["n"])
    m4.metric("Confianza", f"{colores.get(r['nivel'], '')} {r['nivel'].capitalize()}")

    st.markdown(
        f"**Rango de precio:** {pesos(r['precio_min'])} – {pesos(r['precio_max'])}  \n"
        f"**Con la mediana por m² ({pesos(r['mediana_m2'])}):** {pesos(r['precio_mediana'])}  \n"
        f"**Confianza:** {r['motivo']}"
    )

    comp = r["comparables"].copy()
    comp["comparable"] = [f"C{i}" for i in range(1, len(comp) + 1)]
    st.subheader("Precio por m² de los comparables")
    st.altair_chart(grafico_comparables(comp, r["promedio_m2"]), width="stretch")

    st.subheader("Anuncios comparables")
    cols = {"comparable": "Comparable", "barrio": "Barrio", "area_m2": "Área (m²)",
            "habitaciones": "Habitaciones", "banos": "Baños", "parqueadero": "Parqueaderos",
            "precio": "Precio", "precio_m2": "Precio por m²", "estado": "Estado (texto original)"}
    tabla = comp[list(cols)].rename(columns=cols)
    tabla["Precio"] = tabla["Precio"].apply(pesos)
    tabla["Precio por m²"] = tabla["Precio por m²"].apply(pesos)
    st.dataframe(tabla, width="stretch", hide_index=True)

    with st.expander("¿Cómo se calcula?"):
        lo, hi = PARAMS["rango_precio_m2"]
        st.markdown(f"""
1. Se eliminan los anuncios **duplicados** (mismo id, o misma zona, área y precio).
2. Se descartan anuncios con precio por m² fuera de {pesos(lo)} – {pesos(hi)} o con estado sin clasificar.
3. Son **comparables** los anuncios con área dentro de ±{PARAMS['tolerancia_area']:.0%} del inmueble
   (y de la misma zona y estado, si se eligieron).
4. Si se indican comodidades, se buscan anuncios con las mismas. Si quedan menos de {MIN_COMPARABLES},
   se relajan en este orden: parqueaderos, baños, habitaciones.
5. **Precio estimado** = promedio del precio por m² de los comparables × área del inmueble.
6. **Confianza:** alta con 5 o más comparables y variación ≤ 15 %; media con 3 o más y ≤ 25 %; si no, baja.

Referencia de mercado con precios **pedidos** (no de cierre). No reemplaza un avalúo.
""")


def vista_estimar_caracteristicas():
    if not ANUNCIOS.exists():
        st.error("No se encontró data/raw/anuncios_muestra.csv.")
        return
    anuncios = cargar_anuncios(ANUNCIOS)

    st.subheader("Estima el precio de un inmueble")
    st.write("No necesitas la dirección. Ingresa el área y las comodidades; la zona y el estado "
             "son opcionales, pero hacen la estimación más precisa.")

    NO_IMPORTA = "No importa"
    with st.form("form_caracteristicas"):
        c1, c2 = st.columns(2)
        area = c1.number_input("Área (m²)", min_value=20.0, max_value=400.0, value=70.0, step=1.0)
        zona = c2.selectbox("Zona (opcional)", [NO_IMPORTA] + list(ZONAS),
                            format_func=lambda z: ZONAS.get(z, z))
        c3, c4, c5, c6 = st.columns(4)
        estado = c3.selectbox("Estado (opcional)", [NO_IMPORTA] + list(ESTADOS),
                              format_func=lambda e: ESTADOS.get(e, e))
        hab = c4.selectbox("Habitaciones", [NO_IMPORTA, 1, 2, 3, 4, 5], index=3)
        ban = c5.selectbox("Baños", [NO_IMPORTA, 1, 2, 3, 4], index=2)
        par = c6.selectbox("Parqueaderos", [NO_IMPORTA, 0, 1, 2, 3], index=2)
        calcular = st.form_submit_button("Calcular precio estimado", type="primary")

    if not calcular:
        st.info("Completa los datos y haz clic en **Calcular precio estimado**.")
        return

    opc = lambda v: None if v == NO_IMPORTA else v
    r = estimar_flexible(anuncios, area, zona=opc(zona), estado=opc(estado),
                         habitaciones=opc(hab), banos=opc(ban), parqueaderos=opc(par))
    if r["n"] == 0:
        st.warning("No hay anuncios con esas características. Prueba otra área o deja la zona "
                   "o el estado en *No importa*.")
        return
    if r["criterios_omitidos"]:
        st.info("Había pocos anuncios con todas las comodidades, así que no se tuvieron en cuenta: "
                f"**{', '.join(r['criterios_omitidos'])}**.")
    st.divider()
    mostrar_resultado(r)


def vista_estimar_por_id():
    if not ANUNCIOS.exists() or not ARCHIVO.exists():
        st.error("Faltan archivos de datos para el estimador.")
        return
    anuncios = cargar_anuncios(ANUNCIOS)
    inmuebles = cargar_datos(ARCHIVO)

    st.subheader("Estimar un inmueble registrado")
    id_sel = st.selectbox("ID del inmueble", inmuebles["id_inmueble"].tolist())
    fila = inmuebles.set_index("id_inmueble").loc[id_sel]
    zona, estado, area = fila["zona_ubicacion"], fila["estado_canonico"], float(fila["area_inmueble"])

    d1, d2, d3, d4 = st.columns(4)
    d1.metric("Zona", ZONAS.get(zona, zona).split(" (")[0])
    d2.metric("Estado", ESTADOS.get(estado, "Sin clasificar"))
    d3.metric("Área", f"{area:,.0f} m²")
    d4.metric("Precio publicado", pesos(fila["precio"]))
    st.caption(f"📍 Dirección: {fila['direccion_referencial']}  ·  {fila['fuente_direccion']}")
    if estado == "sin_clasificar":
        st.warning("El estado de este inmueble no se pudo clasificar; no hay comparables.")
        return

    r = estimar(anuncios, zona, estado, area, excluir_id=fila["id_anuncio"])
    if r["n"] == 0:
        st.warning("No hay anuncios comparables para este inmueble.")
        return
    st.divider()
    mostrar_resultado(r)


# ======================= Página =======================
rol = st.session_state.get("rol")
es_admin = rol == "admin"
etiqueta_rol = {"admin": "🔓 Administrador", "usuario": "👤 Usuario"}.get(rol, "👀 Visitante")

encabezado, acceso = st.columns([5, 1], vertical_alignment="center")
with encabezado:
    st.markdown(f"""
    <div class="vo-banner">
      <h1>Venture One <span class="vo-acento">·</span> Inmuebles</h1>
      <p>Consolidado de mercado y estimador de precio · Medellín e Itagüí · Datos de prueba</p>
      <span class="vo-rol">{etiqueta_rol}</span>
    </div>
    """, unsafe_allow_html=True)
with acceso:
    zona_de_sesion()

st.write("")
if es_admin:
    t1, t2, t3 = st.tabs(["📊 Consolidado completo", "🧮 Estimar precio", "🏠 Estimar por ID"])
    with t1:
        vista_consolidado(es_admin=True)
    with t2:
        vista_estimar_caracteristicas()
    with t3:
        vista_estimar_por_id()
else:
    t1, t2 = st.tabs(["📊 Consolidado", "🧮 Estimar precio"])
    with t1:
        vista_consolidado(es_admin=False)
    with t2:
        vista_estimar_caracteristicas()
