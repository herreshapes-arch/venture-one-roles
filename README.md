<div align="center">

# 🏢 Venture One · Inmuebles (versión con roles)

**Consolidado de mercado y estimador de precio · Medellín e Itagüí**

Reto empresarial 13 · EstudIA · Análisis de datos (SQL · Python · Power BI)

</div>

---

## 👥 Roles

| Rol | Cómo entra | Qué ve |
|---|---|---|
| 👀 **Visitante** | Abre el enlace, sin iniciar sesión | Consolidado identificado solo por **ID** (sin dirección) y estimador de precio |
| 👤 **Usuario** | Botón **Ingresar** con un usuario de rol `usuario` | Lo mismo que el visitante |
| 🔓 **Administrador** | Botón **Ingresar** con un usuario de rol `admin` | Tabla completa **con dirección** y coordenadas, gráficas extra y estimación por ID |

## 🧮 Estimador de precio

Con el **área**, las **habitaciones**, los **baños** y los **parqueaderos** (zona y estado opcionales), busca anuncios comparables en la base y calcula el **precio estimado** y el **precio promedio por m²**, con rango y nivel de confianza. La regla sigue el archivo de parámetros del reto (área ±30 %, deduplicación, rango válido de precio por m²).

## 🔐 Configurar usuarios (Streamlit Cloud → Settings → Secrets)

```toml
[usuarios.admin]
contrasena = "cambia-esta-clave"
rol = "admin"

[usuarios.daniel]
contrasena = "otra-clave"
rol = "usuario"
```

Las contraseñas **nunca** se suben a GitHub.

## 🎨 Colores de marca

| Uso | Color |
|---|---|
| Naranja (acentos, etiquetas, botones) | `#F26B1D` |
| Azul oscuro (barras, títulos, encabezado) | `#0B2545` |
| Fondo | `#F4F6FA` |

## 🗂️ Estructura

```
├── app.py                  # Interfaz (vistas por rol)
├── estimador.py            # Lógica de comparables y confianza
├── requirements.txt
├── .streamlit/config.toml  # Tema de colores
└── data/
    ├── raw/anuncios_muestra.csv              # 117 anuncios públicos (base del estimador)
    └── processed/base_inmobiliaria_limpia.xlsx  # 11 inmuebles consolidados
```

## ▶️ Ejecutar en local

```
pip install -r requirements.txt
streamlit run app.py
```

Referencia de mercado con precios pedidos (no de cierre). No reemplaza un avalúo.
